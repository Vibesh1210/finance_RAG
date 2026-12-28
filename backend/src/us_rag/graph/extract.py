"""Fill graph_nodes and graph_links from filing passages (R1_lld.md §15).

    likely passages -> LLM: "who is named, and as what?" -> our checks -> two tables

The LLM only proposes. A link is stored only if its quote is in the passage word for word and
names the other company. Each passage read is noted in a log file (TRACE_DIR by default), with
every rejected link and the reason, so a later run continues where this one stopped.

    uv run --no-sync python -m us_rag.graph.extract --tickers NVDA CAT DE --max-calls 12
    add --list to see the passages it would read, without calling the LLM
    add --chunks 5524 899 to read only these of them, in this order
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import chain, zip_longest
from pathlib import Path

import psycopg

from us_rag.db import connect
from us_rag.graph.names import (
    find_name,
    node_key,
    normalize,
    only_as_owner,
    our_companies,
    spellings,
    tokens,
)
from us_rag.models.base import LLM, ModelError
from us_rag.models.factory import build_llm
from us_rag.prompts import load_prompt, run_prompt
from us_rag.settings import load_settings
from us_rag.trace import Trace

RELATIONS = ("supplier_of", "customer_of", "competitor_of")
SECTIONS = ("Item 1", "Item 1A", "Part II Item 1A (Risk Factors)")
MAX_CALLS = 12
MAX_OUTPUT_TOKENS = 8192  # long lists of names; some models also count hidden thinking

_CUE = re.compile(
    r"\bcompet(?:e|es|ing) (?:\w+ )?(?:with|against)\b|\bcompetitors?\b|\bfoundr(?:y|ies)\b"
    r"|\b(?:suppliers?|vendors?|manufacturers?|customers?),? (?:such as|includ\w+)\b"
    r"|\bpurchase \w+ from\b", re.I)
_CUE_REACH = 300  # characters after a cue in which a name counts
_LISTED = re.compile(r"(?:such as|includ(?:e|es|ing)|with|from|which is|and|or|[,;:•])\s+"
                     r"((?:[A-Z][\w.&'’-]*)(?:\s+[A-Z&][\w.&'’-]*)*)")
_FIGURE = re.compile(r"[$€£¥]\s?\d|\d\s?%|\d\s+percent\b|\d\s+(?:million|billion|trillion)\b", re.I)
_UNNAMED = re.compile(r"(?:(?:in)?direct )?(?:customer|supplier|vendor|competitor) \w", re.I)
_SAME_SHAPE = str.maketrans("‘’“”–—", "''\"\"--")  # one character for one: positions stay valid


@dataclass(frozen=True)
class SourcePassage:
    chunk_id: int
    company_id: int
    accession: str
    section: str
    knowledge_time: datetime
    text: str
    names: frozenset[str]  # what looks like a company name near a relationship word


@dataclass
class ExtractionReport:
    calls: int = 0
    stored: int = 0
    repeated: int = 0            # accepted, but this filing's section had stated it already
    unreadable: int = 0
    rejected: Counter = field(default_factory=Counter)  # reason -> count
    remaining: int = 0           # likely passages not read yet
    stopped: str | None = None   # the model error that ended the run


def extract_links(conn: psycopg.Connection, llm: LLM, tickers: Sequence[str], *,
                  max_calls: int = MAX_CALLS, log: Path | None = None) -> int:
    """Read likely passages of these companies and return how many links were stored."""
    return run_extraction(conn, llm, tickers, max_calls=max_calls, log=log).stored


def run_extraction(conn: psycopg.Connection, llm: LLM, tickers: Sequence[str], *,
                   max_calls: int = MAX_CALLS, log: Path | None = None,
                   chunk_ids: Sequence[int] = ()) -> ExtractionReport:
    """At most `max_calls` LLM calls, on `chunk_ids` if given, else on all likely passages. Any model error ends the run; nothing is retried. Safe to
    run again. Each passage is one transaction, so use an autocommit connection to keep the
    links of a run that is interrupted."""
    log = log or _default_log()
    extracted_by = f"{llm.name}/{load_prompt('extract_links').version}"
    companies = our_companies(conn)
    trace = Trace("extract_links", datetime.now(timezone.utc))
    done = _already_read(log, extracted_by)
    likely = {p.chunk_id: p for p in candidate_passages(conn, tickers)}
    waiting = [likely[c] for c in chunk_ids or likely if c in likely and c not in done]
    report = ExtractionReport(remaining=len(waiting))
    for passage in waiting[:max_calls]:
        report.calls += 1
        try:
            reply = run_prompt(llm, trace, "extract_links", json_mode=True,
                               max_tokens=MAX_OUTPUT_TOKENS, passage=passage.text,
                               company=companies[passage.company_id][0])
        except ModelError as error:
            report.stopped = str(error)
            break
        record = {"chunk_id": passage.chunk_id, "accession": passage.accession,
                  "section": passage.section, "extracted_by": extracted_by}
        links = _read_reply(reply.text)
        if links is None:  # not marked as read: the next run asks again
            report.unreadable += 1
            _append(log, record | {"status": "unreadable", "finish": reply.finish_reason})
            continue
        accepted, rejected = _check(links, passage, companies)
        with conn.transaction():
            stored = sum(_store(conn, passage, link, companies, extracted_by) for link in accepted)
        report.stored += stored
        report.repeated += len(accepted) - stored
        report.rejected.update(r["reason"] for r in rejected)
        report.remaining -= 1
        _append(log, record | {"status": "read", "accepted": accepted, "rejected": rejected})
    return report


# ---- which passages ----


def candidate_passages(conn: psycopg.Connection, tickers: Sequence[str]) -> list[SourcePassage]:
    """Business and risk passages that seem to name companies next to a relationship word: the
    newest filing first, most names first, taking the companies in turn. Within one filing, a
    passage whose names were all seen in an earlier one (overlapping chunks) is left out.

    No as-of filter: this fills the store, like ingestion. Links keep the filing's own time."""
    companies = our_companies(conn)
    rows = conn.execute(
        "SELECT t.ticker, c.chunk_id, c.company_id, c.accession, c.section, c.knowledge_time, c.text"
        " FROM chunks c JOIN tickers t USING (company_id)"
        " WHERE t.ticker = ANY(%s) AND c.section = ANY(%s) ORDER BY c.chunk_id",
        (list(tickers), list(SECTIONS))).fetchall()
    per_company: dict[str, list[SourcePassage]] = {ticker: [] for ticker in tickers}
    for ticker, *row, text in rows:
        if names := _likely_names(text, row[1], companies):
            per_company[ticker].append(SourcePassage(*row, text, names))
    queues = []
    for passages in per_company.values():
        passages.sort(key=lambda p: (-p.knowledge_time.timestamp(), p.accession, -len(p.names)))
        seen: dict[str, set[str]] = {}
        queue = []
        for passage in passages:
            known = seen.setdefault(passage.accession, set())
            if not passage.names <= known:
                queue.append(passage)
                known |= passage.names
        queues.append(queue)
    return [p for p in chain.from_iterable(zip_longest(*queues)) if p]


def _likely_names(text: str, filer: int, companies: dict) -> frozenset[str]:
    """At least two listed names, or one of our other companies. Only a filter: it decides what
    is worth an LLM call, never what is stored."""
    near = " ".join(text[m.start():m.end() + _CUE_REACH] for m in _CUE.finditer(text))
    listed = {normalize(name) for name in _LISTED.findall(near)}
    listed -= {normalize(alias) for alias in companies[filer][1]}
    near_tokens = tokens(near)
    ours = {normalize(aliases[0]) for company_id, (_, aliases) in companies.items()
            if company_id != filer and any(find_name(a, near_tokens) for a in aliases)}
    return frozenset(listed | ours) if ours or len(listed) >= 2 else frozenset()


# ---- what the LLM said, and whether to believe it ----


def _read_reply(text: str) -> list | None:
    """The list under "links"; None if the reply is not the JSON we asked for."""
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start:end + 1])
    except (ValueError, RecursionError):  # RecursionError: nested too deeply
        return None
    links = data.get("links") if isinstance(data, dict) else None
    return links if isinstance(links, list) else None


def _check(links: list, passage: SourcePassage, companies: dict) -> tuple[list[dict], list[dict]]:
    accepted, rejected = [], []
    for link in links:
        fields = link if isinstance(link, dict) else {}
        relation, quote, names = (fields.get(k) for k in ("relation", "quote", "names"))
        if not (isinstance(relation, str) and isinstance(quote, str) and isinstance(names, list)):
            rejected.append({"reason": "bad_form", "link": link})
            continue
        found = _find_quote(quote, passage.text)
        for name in names:
            reason = _problem(relation, found, name, passage.company_id, companies)
            item = {"relation": relation, "name": name, "quote": found or quote}
            if reason:
                rejected.append(item | {"reason": reason})
            else:
                accepted.append(item)
    return accepted, rejected


def _problem(relation: str, quote: str | None, name, filer: int, companies: dict) -> str | None:
    if not isinstance(name, str):
        return "bad_form"
    if relation not in RELATIONS:
        return "unknown_relation"
    if quote is None:
        return "quote_not_in_passage"
    if _FIGURE.search(quote):  # the graph stores no financial figures
        return "quote_has_figures"
    if len(normalize(name)) < 2 or name == name.lower() or _UNNAMED.fullmatch(name.strip()):
        return "not_a_name"
    if find_name(name, tokens(quote)) is None:
        return "name_not_in_quote"
    ours = _our_company(name, companies)
    if ours == filer:
        return "names_the_filer"
    if only_as_owner(companies[ours][1] if ours is not None else spellings(name), quote):
        return "only_an_owner"  # "CASE (part of CNH Industrial N.V.)" is about CASE
    return None


def _find_quote(quote: str, passage: str) -> str | None:
    """The passage's own words for this quote, or None. Only layout (line breaks, list bullets)
    and the shape of quotation marks and dashes may differ; every word must match, from its
    first letter."""
    quote, passage = (" ".join(text.replace("•", " ").split()) for text in (quote, passage))
    if not quote:
        return None
    match = re.search(rf"(?<!\w){re.escape(quote.translate(_SAME_SHAPE))}(?!\w)",
                      passage.translate(_SAME_SHAPE))
    return passage[match.start():match.end()] if match else None


def _short_form(name: str, quote: str) -> str:
    """"Taiwan Semiconductor Manufacturing Company Limited" -> "TSMC" if the quote itself says
    "..., or TSMC". Only initials or the name's own beginning count: "Baidu or Tencent" names two."""
    match = re.search(re.escape(name) + r",? or ([A-Z][\w&-]*)", quote)
    if match is None:
        return name
    words, short = [t.word for t in tokens(name)], match[1].lower()
    initials = "".join(word[0] for word in words)
    is_short = short == words[0] or (len(short) > 1 and initials.startswith(short))
    return match[1] if is_short else name


# ---- storing ----


def _our_company(name: str, companies: dict) -> int | None:
    key = normalize(name)
    return next((company_id for company_id, (_, aliases) in companies.items()
                 if key in {normalize(alias) for alias in aliases}), None)


def _node(conn: psycopg.Connection, name: str, company_id: int | None, companies: dict) -> int:
    """One node per company (names.node_key); one of ours is one node under all its aliases."""
    if company_id is not None:
        name = companies[company_id][0]
    conn.execute("INSERT INTO graph_nodes (name, normalized_name, company_id) VALUES (%s, %s, %s)"
                 " ON CONFLICT (normalized_name) DO NOTHING", (name, node_key(name), company_id))
    return conn.execute("SELECT node_id FROM graph_nodes WHERE normalized_name = %s",
                        (node_key(name),)).fetchone()[0]


def _store(conn: psycopg.Connection, passage: SourcePassage, link: dict, companies: dict,
           extracted_by: str) -> int:
    """The filer is always the target: "Komatsu is competitor_of Caterpillar" is what
    Caterpillar's filing says about Komatsu."""
    name = _short_form(" ".join(link["name"].split()), link["quote"])
    source = _node(conn, name, _our_company(name, companies), companies)
    target = _node(conn, "", passage.company_id, companies)
    return conn.execute(
        "INSERT INTO graph_links (source_node, relation, target_node, quote, accession, section,"
        " knowledge_time, extracted_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (source_node, relation, target_node, accession, section) DO NOTHING",
        (source, link["relation"], target, link["quote"], passage.accession, passage.section,
         passage.knowledge_time, extracted_by)).rowcount


# ---- the log ----


def _default_log() -> Path:
    return Path(load_settings().trace_dir) / "graph_extraction.jsonl"


def _already_read(log: Path, extracted_by: str) -> set[int]:
    if not log.exists():
        return set()
    records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    return {r["chunk_id"] for r in records
            if r["status"] == "read" and r["extracted_by"] == extracted_by}


def _append(log: Path, record: dict) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as out:
        out.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract supplier, customer and competitor links.")
    parser.add_argument("--tickers", nargs="+", required=True)
    parser.add_argument("--max-calls", type=int, default=MAX_CALLS)
    parser.add_argument("--chunks", nargs="+", type=int, default=[], help="only these passages")
    parser.add_argument("--list", action="store_true", help="show the passages; call no model")
    args = parser.parse_args()
    with connect(autocommit=True) as conn:
        if args.list:
            for p in candidate_passages(conn, args.tickers):
                print(p.chunk_id, p.accession, p.section, p.knowledge_time.date(), len(p.names),
                      ", ".join(sorted(p.names))[:150])
            return
        llm = build_llm(load_settings())
        if llm is None:
            raise SystemExit("no LLM configured: set LLM_PROVIDER (and LLM_URL or GEMINI_API_KEY)")
        print(run_extraction(conn, llm, args.tickers, max_calls=args.max_calls,
                             chunk_ids=args.chunks))
        print(f"log: {_default_log()}")


if __name__ == "__main__":
    main()
