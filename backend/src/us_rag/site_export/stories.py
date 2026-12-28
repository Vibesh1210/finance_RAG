"""stories/<flow>.json: the real values that each animated flow shows.

Where a run is recorded, its trace is read. What no trace holds (dates, tags, distances, links) is
read from the database or from the stored filing. A value that does not exist is left out and named
under `missing`. Every number is also there as text, because the site calculates nothing.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Sequence
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import psycopg

from us_rag.agent.actions import _TOOL_HELP
from us_rag.env import repo_root
from us_rag.eval import check_records
from us_rag.eval.key_state import read_states
from us_rag.eval.question_sets import golden_folder, load_question_set
from us_rag.eval.results import ResultRow, provisional, read_rows
from us_rag.eval.scoring import contains_quote
from us_rag.graph.names import our_companies
from us_rag.ingest import chunksets, edgar, narrative
from us_rag.models.base import ModelSet
from us_rag.query.ask import ask
from us_rag.query.metrics import resolve_mapping
from us_rag.query.numbers import read_question
from us_rag.query.numbers_in_text import extract_numbers, text_mismatch
from us_rag.query.retrieve import RRF_K
from us_rag.query.router import RouteDecision, classify, scan_entities
from us_rag.site_export import results
from us_rag.site_export.common import (
    DATA,
    RECORDINGS,
    Exported,
    ExportError,
    chunks,
    database_source,
    existing,
    file_source,
    filings,
    millions,
    read,
    section_source,
    utc,
)
from us_rag.site_export.corpus import chunk_sets
from us_rag.site_export.recordings import (
    BY_ID,
    FOLDER,
    GROWTH,
    NAMED,
    RISKS,
    RUNS,
    VECTOR_FILE,
    read_trace,
)
from us_rag.site_export.results import TEXTS
from us_rag.settings import Settings
from us_rag.site_export.secret_scan import EMAIL_LEFT_OUT, without_emails
from us_rag.store.asof import AsOfContext
from us_rag.store.chunksets import vector_literal
from us_rag.trace import NullTraceWriter

REPORT = "0000320193-25-000079"  # Apple's annual report for fiscal 2025
REPORT_FILE = f"blobs/AAPL/{REPORT}/aapl-20250927.htm"
REVENUE = "RevenueFromContractWithCustomerExcludingAssessedTax"
AS_OF = "2026-03-01"
NUMBERS_RUN = "20261223T222928Z_today_golden_numbers"
TODAY_RUN = "20261223T222647Z_today_golden_text"
ANY_WORDS_RUN = "20261223T222647Z_keyword_any_words_golden_text"
RERANK_RUN = "20261223T204340Z_with_rerank_golden_text"
AGENT_RUN = "20261224T112755Z_with_agent_multi_step"
FIRST_AGENT_RUN = "20261223T223202Z_with_agent_multi_step"
GRAPH_RUN = "20261224T124423.099401Z-4b82_with_graph_relationships"
TEXT_GRAPH_RUN = "20261223T223029Z_today_relationships"
MARGIN = "How did Apple's gross margin in fiscal 2025 compare with fiscal 2024?"


def _trace_path(run: str) -> str:
    return f"{RUNS}/{run}/traces.jsonl"


def day(value: date | str) -> str:
    """2025-10-31 -> "31 Oct 2025"."""
    moment = date.fromisoformat(value[:10]) if isinstance(value, str) else value
    return f"{moment.day} {moment:%b %Y}"


def missing(what: str, why: str) -> dict:
    return {"what": what, "why": why}


def _midnight(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def _story(conn: psycopg.Connection, flow: str, *, items: dict, values: dict, used: Iterable[str],
           sources: Sequence[dict], run: str | None = None, trace: dict | None = None,
           question: str | None = None, as_of: str | None = AS_OF, label: str | None = None,
           gaps: Sequence[dict] = ()) -> Exported:
    trace = trace or {}
    shown = without_emails(items)
    if shown != items:
        gaps = [*gaps, missing("E-mail addresses of press contacts in the passages",
                               f"They are public, and are shown as '{EMAIL_LEFT_OUT}'")]
    return Exported(DATA / "stories" / f"{flow}.json", "story", {
        "id": flow, "question": trace.get("question", question),
        "as_of": trace.get("as_of", as_of), "run_id": run, "trace_id": trace.get("trace_id"),
        "recorded_at": trace.get("started_at"), "code_version": trace.get("code_version"),
        "label": label, "items": shown, "values": values, "missing": list(gaps),
        "filings": filings(conn, used)}, sources)


# ---- 3.1 ingestion, 3.2 chunking ----

_TITLES = {"1": "Business", "1A": "Risk Factors", "7": "Management's Discussion and Analysis",
           "7A": "Market Risk", "8": "Financial Statements"}


def _stored_text(paragraphs: Iterable[str]) -> str:
    """A section as the chunks hold it: its paragraphs with a line break between two of them.
    Every length of a section is measured here, so that two flows cannot give two lengths."""
    return "\n".join(paragraphs)


def ingestion(conn: psycopg.Connection) -> Exported:
    facts_file = "blobs/companyfacts/CIK0000320193.json"
    tagged = json.loads(read(facts_file))["facts"]["us-gaap"][REVENUE]["units"]["USD"]
    rows = sorted((r for r in tagged if r["accn"] == REPORT), key=lambda r: r["end"])
    newest = rows[-1]
    blocks = narrative.blocks_from_html((repo_root() / REPORT_FILE).read_bytes())
    kept = narrative.extract_10k_sections(blocks)
    heads = narrative.find_headings(blocks)
    sections = []
    for head, following in zip(heads, [*heads[1:], None]):
        end = following.index if following else len(blocks)
        name = f"Item {head.item}"
        found = len(_stored_text(b.text for b in blocks[head.index + 1:end]))
        sections.append({"section": name, "part": head.part, "title": _TITLES.get(head.item),
                         "characters": found, "kept": name in kept})
    count = conn.execute("SELECT count(*) FROM facts WHERE accession = %s", (REPORT,)).fetchone()[0]
    cut = dict(conn.execute("SELECT section, count(*) FROM chunks WHERE accession = %s"
                            " GROUP BY section", (REPORT,)).fetchall())
    filing = filings(conn, [REPORT])[REPORT]
    statements = next(s for s in sections if s["section"] == "Item 8")
    return _story(
        conn, "ingestion", as_of=None, used=[REPORT],
        items={
            "filing": {"accession": REPORT, **filing, "file": Path(REPORT_FILE).name},
            "facts": [{"tag": REVENUE, "value": r["val"], "display": f"{r['val']:,}",
                       "start": r["start"], "end": r["end"], "label_fy": str(r["fy"]),
                       "label_fp": r["fp"], "newest_year": r is newest} for r in rows],
            "sections": sections,
            "chunks_per_section": [{"section": s, "chunks": cut[s]} for s in kept]},
        values={
            "accession": REPORT, "file": Path(REPORT_FILE).name,
            "requests_per_second": f"{1 / edgar._SEND_INTERVAL:g}",
            "requests_allowed": str(edgar.SEC_MAX_REQUESTS_PER_SECOND),
            "public_day": day(filing["public_at"]), "public_at": filing["public_at"],
            "tag": REVENUE, "value_exact": f"{newest['val']:,}",
            "period_start": day(newest["start"]), "period_end": day(newest["end"]),
            "label_fy": str(newest["fy"]), "label_fp": newest["fp"],
            "sections_kept": str(len(kept)), "sections_all": str(len(sections)),
            "statements_characters": f"{statements['characters']:,}",
            "facts_from_filing": f"{count:,}", "chunks_from_filing": str(sum(cut.values()))},
        sources=[file_source(facts_file), file_source(REPORT_FILE),
                 database_source("documents, facts, chunks")],
        gaps=[missing("The contact name and address that the program gives to the SEC",
                      "It is private and stays out of the site")])


def chunking(conn: psycopg.Connection) -> Exported:
    paragraphs = narrative.extract_10k_sections(
        narrative.blocks_from_html((repo_root() / REPORT_FILE).read_bytes()))
    # a paragraph above the limit is cut at its sentences, which turns a space into a line break
    risks = _stored_text(paragraphs["Item 1A"]).replace("\n", " ")
    rows = conn.execute(
        "SELECT chunk_id, section, text, token_count FROM chunks WHERE accession = %s"
        " ORDER BY chunk_id", (REPORT,)).fetchall()
    shown, pair = [], (268, 269)
    for chunk_id, section, text, tokens in rows:
        if section != "Item 1A":
            continue
        start = risks.find(text.replace("\n", " "))
        if start < 0:
            raise ExportError(f"chunk {chunk_id} is not in the stored filing word for word")
        shown.append({"chunk_id": chunk_id, "start": start, "end": start + len(text),
                      "characters": len(text), "tokens": tokens,
                      "text": text if chunk_id in pair else None})
    first, second = (next(c for c in shown if c["chunk_id"] == i) for i in pair)
    shared = risks[second["start"]:first["end"]]
    sentence = ("Additionally, the Company’s new products often utilize custom components available"
                " from only one source.")
    if not (sentence in shared and sentence in first["text"] and sentence in second["text"]):
        raise ExportError("the shared sentence of storyboard 3.2 is not in both chunks")
    last = shown[-1]["chunk_id"]
    after = next(row for row in rows if row[0] > last)
    vector = json.loads(conn.execute("SELECT embedding::text FROM chunks WHERE chunk_id = %s",
                                     (pair[0],)).fetchone()[0])
    sets = {s["name"]: s for s in chunk_sets(conn)}
    small, parents = sets["small"], sets["parent_child"]
    return _story(
        conn, "chunking", as_of=None, used=[REPORT],
        items={
            "section": {"accession": REPORT, "section": "Item 1A", "title": _TITLES["1A"],
                        "characters": len(risks)},
            "chunks": shown,
            "overlap": {"chunks": list(pair), "start": second["start"], "end": first["end"],
                        "characters": len(shared), "text": shared, "sentence": sentence,
                        "estimated_tokens": narrative.approx_tokens(shared)},
            "border": {"last_chunk": last, "section": "Item 1A", "next_chunk": after[0],
                       "next_section": after[1]},
            "chunk_sets": list(sets.values()),
            "vector": {"chunk_id": pair[0], "values": [round(v, 4) for v in vector]}},
        values={
            "section_characters": f"{len(risks):,}", "section_chunks": str(len(shown)),
            "target_tokens": str(narrative.TARGET_TOKENS),
            "overlap_tokens": str(narrative.OVERLAP_TOKENS),
            "first_chunk": str(pair[0]), "second_chunk": str(pair[1]),
            "first_tokens": str(first["tokens"]), "second_tokens": str(second["tokens"]),
            "shared_sentence": sentence, "shared_characters": f"{len(shared):,}",
            "standard_chunks": f"{sets['standard']['chunks']:,}",
            "small_chunks": f"{small['chunks']:,}", "small_target": str(small["target_tokens"]),
            "child_chunks": f"{parents['chunks']:,}", "child_target": str(parents["target_tokens"]),
            "parents": f"{parents['parents']:,}",
            "parent_target": f"{parents['parent_target_tokens']:,}",
            "vector_length": f"{len(vector):,}", "batch": str(chunksets.BATCH)},
        sources=[file_source(REPORT_FILE), database_source("chunks, chunk_sets, parent_passages")])


# ---- 3.3 router ----

# The eight tests of the drawing in HLD 8.2, in its order: title as drawn, where `yes` leads.
_TESTS = (("Out of scope?", "refuse"), ("A company we do not cover?", "ask_back"),
          ("Several steps?", "agent"), ("About what a filing says?", "text"),
          ("About suppliers or competitors?", "graph"), ("Can it be read in two ways?", "ask_back"),
          ("Not the company's reported total?", "text"), ("A metric and a company?", "numbers"))
_LANES = {"unanswerable": "refuse", "clarify": "ask_back", "narrative": "text", "hybrid": "text",
          "metric": "numbers", "agent": "agent", "graph": "graph"}
_ROUTER_QUESTIONS = (  # the question, its recording, and the test the storyboard names
    ("What is Apple's CUSIP number?", "aapl-cusip", 1),
    (BY_ID["xom-cvx"].question, "xom-cvx", 2),
    (GROWTH, "nvda-growth", 3),
    (RISKS, "aapl-risks", 4),
    ("What was Apple's Q3 2024 revenue?", "aapl-q3", 6),
    ("What was Apple's iPhone revenue in fiscal 2025?", "aapl-iphone", 7),
    ("What was Apple's total net sales for fiscal year 2025?", "aapl-net-sales-fy2025", 8),
)


def test_number(decision: RouteDecision) -> int:
    """Which box of the drawing made this decision. The router names its reason, not a box."""
    reason, route = decision.reason, decision.route
    if "not one of the" in reason and "cover" in reason:
        return 2
    if route == "narrative":
        return 4 if reason.startswith("qualitative") else 7
    known = {"unanswerable": 1, "agent": 3, "graph": 5, "clarify": 6, "metric": 8}
    if route not in known:
        raise ExportError(f"no box of the drawing stands for {route}: {reason}")
    return known[route]


def router(conn: psycopg.Connection) -> Exported:
    drawing = read("docs/hld.md")
    if gone := [title for title, _ in _TESTS if title not in drawing]:
        raise ExportError(f"HLD 8.2 no longer draws {gone}")
    asked = []
    for question, recording, expected in _ROUTER_QUESTIONS:
        tickers = scan_entities(conn, question)
        off, on = (_decided(classify(question, tickers, multi_step=agent)) for agent in (False, True))
        if on["test"] != expected:
            raise ExportError(f"{question!r} now stops at test {on['test']}, not {expected}")
        asked.append({"question": question, "recording": recording, "tickers": tickers,
                      "agent_off": off, "agent_on": on})
    without_period = "What was Apple's iPhone revenue?"
    other = _decided(classify(without_period, scan_entities(conn, without_period)))
    return _story(
        conn, "router", used=[],
        items={"tests": [{"number": i, "title": title, "leads_to": lane}
                         for i, (title, lane) in enumerate(_TESTS, start=1)],
               "questions": asked},
        values={"tests": str(len(_TESTS)), "questions": str(len(asked))},
        sources=[section_source("docs/hld.md", "8.2 Router"),
                 file_source("backend/src/us_rag/query/router.py"),
                 database_source("name_aliases, tickers")],
        gaps=[missing(f'"{without_period}" at test 7',
                      f"Today's router stops it at test {other['test']}: {other['reason']}. With"
                      " \"in fiscal 2025\" it reaches test 7, so that wording is used"),
              missing("run_id and trace_id", "The router's own code decided when this file was"
                      " written; the recordings hold the traces")])


def _decided(decision: RouteDecision) -> dict:
    return {"test": test_number(decision), "route": decision.route,
            "lane": _LANES[decision.route], "reason": decision.reason}


# ---- 3.4 numbers ----

_WORDS = (("What was", "harmless"), ("Apple's", "company"), ("total net sales", "metric"),
          ("for", "harmless"), ("fiscal year 2025", "period"))


def numbers(conn: psycopg.Connection) -> Exported:
    path = _trace_path(NUMBERS_RUN)
    question = BY_ID["aapl-net-sales-fy2025"].question
    trace, second = read_trace(path, question), read_trace(path, BY_ID["cat-q4-2024"].question)
    if " ".join(text for text, _ in _WORDS) + "?" != question or read_question(question).other:
        raise ExportError("the words of storyboard 3.4 do not make up its question")
    result = trace["numbers"][0]["result"]
    fact = _figure(conn, "aapl-fy2025", result)
    mapping = resolve_mapping(conn, "net_sales", _company(conn, "AAPL"), date.fromisoformat(AS_OF))
    q4 = second["numbers"][0]["result"]
    year, *quarters = (_figure(conn, f"cat-{r['citation']['period'].split()[0].lower()}", r)
                       for r in q4["inputs"])
    key = next(q for q in load_question_set("golden_numbers") if q.id == "Q19")
    expected = key.numbers[0].value
    if Decimal(q4["value"]) != year["value"] - sum(q["value"] for q in quarters):
        raise ExportError("the recorded fourth quarter is not the year less three quarters")
    text = trace["outcome"]["text"]
    amount, rest = millions(result["value"]), millions(q4["value"])
    return _story(
        conn, "numbers", run=NUMBERS_RUN, trace=trace,
        used=[fact["accession"], year["accession"], *(q["accession"] for q in quarters)],
        items={
            "words": [{"id": f"word-{i}", "text": word, "kind": kind}
                      for i, (word, kind) in enumerate(_WORDS, start=1)],
            "calendar": {"ticker": "AAPL", "period": "FY2025", "start": fact["start"],
                         "end": fact["end"]},
            "registry": {"ticker": "AAPL", "metric": "net sales", "tag": mapping.us_gaap_tag},
            "fact": fact,
            "fourth_quarter": {
                "question": second["question"], "trace_id": second["trace_id"], "year": year,
                "quarters": quarters,
                "result": {"value": int(q4["value"]), "display": _in_millions(q4["value"])}}},
        values={
            "question": question, "question_period": "fiscal year 2025", "as_of": day(AS_OF),
            "period_start": day(fact["start"]), "period_end": day(fact["end"]),
            "tag_first": REVENUE.removesuffix("ExcludingAssessedTax"),
            "tag_second": "ExcludingAssessedTax", "value_exact": fact["display"],
            "answer_start": text.partition(f" {amount}")[0], "answer_value": amount,
            "answer_text": text, "accession": fact["accession"],
            "total_ms": f"{trace['total_ms']} ms",
            "q4_question": second["question"], "q4_year": "FY2024",
            "q4_year_value": _in_millions(year["value"]), "q4_first": "Q1", "q4_second": "Q2",
            "q4_third": "Q3", "q4_fourth": "Q4",
            "q4_first_value": _in_millions(quarters[0]["value"]),
            "q4_second_value": _in_millions(quarters[1]["value"]),
            "q4_third_value": _in_millions(quarters[2]["value"]),
            "q4_rest": _in_millions(q4["value"]),
            "q4_answer_start": second["outcome"]["text"].partition(f" {rest}")[0],
            "q4_answer_value": rest, "miss_key": millions(expected)},
        sources=[file_source(path), file_source("golden/quant_v0.yaml"),
                 database_source("facts, fiscal_calendars, metric_mappings, documents")])


def _in_millions(value: int | str) -> str:
    return millions(value).removeprefix("$").removesuffix(" million")


def _company(conn: psycopg.Connection, ticker: str) -> int:
    return conn.execute("SELECT company_id FROM tickers WHERE ticker = %s", (ticker,)).fetchone()[0]


def _figure(conn: psycopg.Connection, key: str, result: dict) -> dict:
    """A figure of a trace, with the exact days of its period from the facts table."""
    accession, value = result["citation"]["accession"], Decimal(result["value"])
    dates = conn.execute(
        "SELECT DISTINCT period_start, period_end FROM facts WHERE accession = %s AND value = %s"
        " AND period_end = %s AND unit = 'USD'",
        (accession, value, result["period_end"])).fetchall()
    if len(dates) != 1:
        raise ExportError(f"{key}: {len(dates)} periods in the database for one figure")
    return {"id": key, "ticker": result["ticker"], "metric": result["metric_key"],
            "period": result["citation"]["period"], "value": int(value), "display": f"{value:,.0f}",
            "start": dates[0][0].isoformat(), "end": dates[0][1].isoformat(),
            "accession": accession}


# ---- 3.5 text ----


def text(conn: psycopg.Connection) -> Exported:
    paths = {name: _trace_path(run) for name, run in (
        ("default", TODAY_RUN), ("any_words", ANY_WORDS_RUN), ("rerank", RERANK_RUN))}
    traces = {name: read_trace(path, RISKS) for name, path in paths.items()}
    found = {name: {c["chunk_id"]: c for c in _stage(t, "rerank")["candidates"]}
             for name, t in traces.items()}
    slots = {i: p["passage_id"] for p in _stage(traces["any_words"], "context")["passages"]
             for i in p["chunk_ids"]}
    ids = list(dict.fromkeys(i for name in ("any_words", "default") for i in found[name]))
    stored = chunks(conn, ids)
    distances, gaps = _distances(conn, found["default"])
    entries = []
    for i in ids:
        any_words, default, rerank = (found[n].get(i, {}) for n in ("any_words", "default", "rerank"))
        dense = any_words.get("dense_rank") or default.get("dense_rank")
        entries.append({
            "chunk_id": i, **{k: stored[i][k] for k in ("accession", "section", "form", "public_at",
                                                        "text", "tokens")},
            "dense_rank": dense, "cosine_distance": distances.get(i),
            "keyword_rank": any_words.get("keyword_rank"),
            "fused_rank": any_words.get("fused_rank"), "fused_score": any_words.get("fused_score"),
            "fusion": _fusion(any_words) if any_words else None,
            "default_rank": default.get("fused_rank"),
            "rerank_rank": rerank.get("rerank_rank"),
            "rerank_score": round(rerank["rerank_score"], 4) if rerank else None,
            "passage_id": slots.get(i)})
    main = traces["any_words"]
    context = _stage(main, "context")["passages"]
    budget = next(s for s in main["stages"] if s["stage"] == "context")["input"]["token_budget"]
    filled, passages = 0, []
    for p in context:
        filled += p["tokens"]
        passages.append({"passage_id": p["passage_id"], "chunk_id": p["chunk_ids"][0],
                         "tokens": p["tokens"], "tokens_so_far": filled})
    key, right = _answer_key(entries, passages)
    written, written_source, written_gap = _written(conn)
    other, other_source = _second_question()
    used = {c["accession"] for c in entries}
    sources = [*(file_source(p) for p in paths.values()), other_source, *written_source,
               file_source("golden/factual_v0.yaml"), file_source("golden/quotes_v0.yaml"),
               database_source("chunks, documents")]
    if (repo_root() / VECTOR_FILE).exists():
        sources.append(file_source(VECTOR_FILE))
    winner = entries[0]
    return _story(
        conn, "text", run=ANY_WORDS_RUN, trace=main, used=used, sources=sources,
        label=_runs_label(written),
        gaps=[*gaps, *written_gap],
        items={
            "chunks": entries,
            "closest": [{"rank": rank, "chunk_id": i, "cosine_distance": d}
                        for rank, (i, d) in enumerate(distances.items(), start=1)],
            "passages": passages,
            "runs": [{"part": part, "run_id": run, "trace_id": traces[part]["trace_id"],
                      "code_version": traces[part]["code_version"],
                      "recorded_at": traces[part]["started_at"],
                      "configuration": traces[part]["configuration"]["name"],
                      "words_found": sum(c["keyword_rank"] is not None for c in found[part].values()),
                      "passages": len(_stage(traces[part], "context")["passages"]),
                      "passage_tokens": sum(p["tokens"] for p in
                                            _stage(traces[part], "context")["passages"])}
                     for part, run in (("default", TODAY_RUN), ("any_words", ANY_WORDS_RUN),
                                       ("rerank", RERANK_RUN))],
            "answer_key": key, "written": written, "second_question": other},
        values={
            "as_of": day(AS_OF), "company": "Apple", "leg_k": str(main["configuration"]["leg_k"]),
            "rrf_k": str(RRF_K), "winner": str(winner["chunk_id"]), "winner_fusion": winner["fusion"],
            "budget": f"{budget:,}", "budget_used": f"{filled:,}", "passages": str(len(passages)),
            "right_section_rank": str(right)})


def _runs_label(written: dict | None) -> str:
    count, last = ("Four", ", and the written answer from a run with an LLM that started from the"
                   " default search") if written else ("Three", "")
    return (f"{count} runs of the same question. The fused list and the passages come from the run"
            " with any_words, the reranked order from a run that started from the list by meaning"
            f"{last}.")


def _stage(trace: dict, name: str) -> dict:
    return next(s for s in trace["stages"] if s["stage"] == name)["output"]


def _fusion(candidate: dict) -> str:
    """The sum as it is worked out, checked against the score in the trace."""
    ranks = [r for r in (candidate["dense_rank"], candidate["keyword_rank"]) if r]
    total = sum(1 / (RRF_K + r) for r in ranks)
    if abs(total - candidate["fused_score"]) > 1e-6:
        raise ExportError(f"chunk {candidate['chunk_id']}: the fused score is not the sum of its ranks")
    return " + ".join(f"1/{RRF_K + r}" for r in ranks) + f" = {total:.4f}"


def _distances(conn: psycopg.Connection, recorded: dict[int, dict]) -> tuple[dict[int, float], list]:
    """The 50 closest chunks with their cosine distance, closest first. Computed from the saved
    vector of the question, and used only if the order is the recorded one."""
    path = repo_root() / VECTOR_FILE
    if not path.exists():
        return {}, [missing("Cosine distances", "No trace holds them, and the vector of the question"
                            " has not been saved: make site-record IDS=aapl-risks")]
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved["question"] != RISKS:
        raise ExportError(f"{VECTOR_FILE} holds the vector of another question")
    rows = conn.execute(
        "SELECT chunk_id, embedding <=> %(vector)s::vector FROM chunks"
        " WHERE knowledge_time <= %(as_of)s AND company_id = %(company)s"
        " ORDER BY 2, 1 LIMIT 50",
        {"vector": vector_literal(saved["vector"]), "as_of": _midnight(AS_OF),
         "company": _company(conn, "AAPL")}).fetchall()
    order = {i: rank for rank, (i, _) in enumerate(rows, start=1)}
    if any(order.get(i) != c["dense_rank"] for i, c in recorded.items()):
        raise ExportError("the distances give another order than the recorded search by meaning")
    return {i: round(d, 4) for i, d in rows}, []


def _answer_key(entries: list[dict], passages: list[dict]) -> tuple[dict, int]:
    question = next(q for q in load_question_set("golden_text") if q.id == "F23")
    texts = {c["chunk_id"]: c["text"] for c in entries}
    right = next(c["fused_rank"] for c in entries if (c["accession"], c["section"]) in question.sections)
    return {"question_id": question.id, "confirmed": question.confirmed,
            "sections": [{"accession": a, "section": s} for a, s in question.sections],
            "right_section_rank": right,
            "sentences": [{"text": q.quote, "in_passages": any(
                contains_quote(texts[p["chunk_id"]], q.quote) for p in passages)}
                for q in question.quotes]}, right


def _written(conn: psycopg.Connection) -> tuple[dict | None, list, list]:
    """Steps 12 and 13 for this very question, if an LLM has answered it."""
    path = f"{FOLDER}/aapl-risks-written.jsonl"
    if (repo_root() / path).exists():
        trace = read_trace(path, RISKS)
        if trace["llm_calls"] and trace["outcome"]["status"] == "answered":
            return _draft(trace, None) | {"recording": "aapl-risks-written"}, [file_source(path)], []
    return None, [], [missing("A written answer to this question (steps 12 and 13)",
                              "No LLM has answered it; `second_question` stands in")]


def _second_question() -> tuple[dict, dict]:
    path = _trace_path(FIRST_AGENT_RUN)
    trace = read_trace(path, MARGIN)
    return _draft(trace, f"A second question, recorded on {day(trace['started_at'])} with code version"
                  f" {trace['code_version']}. Today's router sends it to the agent, or to the numbers"
                  " lane when the agent is off."), file_source(path)


def _draft(trace: dict, label: str | None) -> dict:
    """The accepted draft with labels, and the answer with filings in their place."""
    written, check = _stage(trace, "generate"), trace["checks"][-1]
    if not check["ok"]:
        raise ExportError(f"trace {trace['trace_id']}: the draft was refused")
    draft = [c for c in trace["llm_calls"] if c["purpose"] == "generate"][-1]
    return {"question": trace["question"], "trace_id": trace["trace_id"],
            "code_version": trace["code_version"], "recorded_at": trace["started_at"],
            "llm": draft["model"], "draft": draft["reply"], "answer": trace["outcome"]["text"],
            "cited": written["cited"], "figures_checked": check["numbers_checked"],
            "attempts": check["attempt"], "label": label}


# ---- 3.6 agent ----


def agent(conn: psycopg.Connection) -> Exported:
    path = _trace_path(AGENT_RUN)
    trace = read_trace(path, GROWTH)
    shelf = [_result(r) for step in trace["agent_steps"] for r in step["results"]]
    check, limit = trace["checks"][-1], 6
    if Settings.__dataclass_fields__["agent_max_steps"].default != limit:
        raise ExportError("the agent's limit is no longer six steps")
    by_id = {r["id"]: r for r in shelf}
    return _story(
        conn, "agent", run=AGENT_RUN, trace=trace,
        used={c[1:21] for r in shelf for c in r["citations"]}, sources=[
            file_source(path), database_source("documents")],
        label="One question answered with a real LLM. This lane has no results row and is off by"
              " default. The rules have become stricter since this run.",
        items={
            "steps": [{"step": s["step"], "action": s["action"], "arguments": s["arguments"],
                       "reply": c["reply"], "result_ids": s["result_ids"], "ms": s["ms"],
                       "llm_ms": c["ms"]}
                      for s, c in zip(trace["agent_steps"], trace["llm_calls"], strict=True)],
            "results": shelf, "answer": trace["outcome"]["text"],
            "tools": list(_TOOL_HELP)},
        values={
            "question": GROWTH, "as_of": day(AS_OF), "max_steps": str(limit),
            "steps_used": str(len(trace["agent_steps"])), "llm": trace["llm_calls"][0]["model"],
            "llm_replies": str(len(trace["llm_calls"])),
            "total_seconds": f"{trace['total_ms'] / 1000:.2f} s",
            "r1": by_id["r1"]["display"], "r2": by_id["r2"]["display"], "r3": by_id["r3"]["display"],
            "figures_checked": str(check["numbers_checked"])})


def _result(r: dict) -> dict:
    value = Decimal(r["value"])
    display = millions(value) if r["unit"] == "USD" else f"{value * 100:.1f}%"
    return {"id": r["id"], "label": r["label"], "value": r["value"], "unit": r["unit"],
            "display": display, "computation": r["computation"], "citations": r["citations"]}


# ---- 3.7 graph ----

_GATE = ("The sentence stands in the passage word for word", "The sentence names the company",
         "The sentence holds no figure", "The company is not the filer itself")


def graph(conn: psycopg.Connection) -> Exported:
    path, text_path, log = (_trace_path(GRAPH_RUN), _trace_path(TEXT_GRAPH_RUN),
                            "traces/graph_extraction.jsonl")
    who, named = (read_trace(path, q) for q in (BY_ID["nvda-suppliers"].question, NAMED))
    turned = read_trace(text_path, NAMED)
    ours = {name for name, _ in our_companies(conn).values()}
    nodes = [{"node_id": i, "name": name, "one_of_ours": company is not None}
             for i, name, company in conn.execute(
                 "SELECT node_id, name, company_id FROM graph_nodes ORDER BY node_id").fetchall()]
    # `named_by` is the company whose filing says it: the picture's arrow starts there
    links = [{"link_id": i, "source": s, "relation": r, "target": t, "named_by": by, "quote": q,
              "accession": a, "section": sec, "public_at": utc(public)}
             for i, s, r, t, by, q, a, sec, public in conn.execute(
                 "SELECT l.link_id, l.source_node, l.relation, l.target_node, n.node_id, l.quote,"
                 " l.accession, l.section, l.knowledge_time FROM graph_links l"
                 " JOIN documents d USING (accession) JOIN graph_nodes n USING (company_id)"
                 " ORDER BY l.link_id").fetchall()]
    lit = {trace["question"]: _stage(trace, "graph")["links"] for trace in (who, named)}
    record = next(json.loads(line) for line in read(log).splitlines()
                  if json.loads(line)["chunk_id"] == 5524)
    refused = sum(len(json.loads(line).get("rejected", [])) for line in read(log).splitlines())
    if refused:
        raise ExportError("the extraction log now holds a refused link: step 3 can show it")
    passage = chunks(conn, [5524])[5524]
    names = {n["node_id"]: n["name"] for n in nodes}
    by_id = {link["link_id"]: link for link in links}
    suppliers = sorted({names[by_id[i]["source"]] for i in lit[who["question"]]}, key=str.lower)
    walmart = by_id[lit[NAMED][0]]
    used = {link["accession"] for link in links} | {c[1:21] for c in turned["outcome"]["citations"]}
    no_link = _recorded("cost-suppliers")
    return _story(
        conn, "graph", run=GRAPH_RUN, trace=who, used=used,
        sources=[file_source(path), file_source(text_path), file_source(log),
                 database_source("graph_nodes, graph_links, chunks, documents")],
        label="Four questions, chosen to fit the stored links. This shows that the lane works, not"
              " that a graph is better.",
        gaps=[missing("A refused link for step 3", "The log of the extraction holds none")],
        items={
            "nodes": nodes, "links": links,
            "passage": {"chunk_id": 5524, **{k: passage[k] for k in ("accession", "section", "text")}},
            "proposed": [{k: link[k] for k in ("relation", "name", "quote")}
                         for link in record["accepted"]],
            "gate": list(_GATE),
            "without_embedder": _without_models(conn),
            **({"no_link": no_link} if no_link else {}),
            "questions": [
                {"question": who["question"], "recording": "nvda-suppliers",
                 "trace_id": who["trace_id"], "links": lit[who["question"]],
                 "answer": who["outcome"]["text"]},
                {"question": NAMED, "recording": "cost-named", "trace_id": named["trace_id"],
                 "links": lit[NAMED], "answer": named["outcome"]["text"]}],
            "text_lane": {"question": NAMED, "recording": "cost-named-text",
                          "run_id": TEXT_GRAPH_RUN, "trace_id": turned["trace_id"],
                          "code_version": turned["code_version"],
                          "llm": turned["llm_calls"][0]["model"],
                          "answer": turned["outcome"]["text"]}},
        values={
            "links": str(len(links)), "companies": str(len(nodes)),
            "filings": str(len({link["accession"] for link in links})),
            "our_companies": str(len(ours)), "suppliers": ", ".join(suppliers),
            "supplier_count": str(len(suppliers)), "names_costco": names[walmart["named_by"]],
            "names_costco_day": day(walmart["public_at"]), "names_costco_quote": walmart["quote"]})


def _without_models(conn: psycopg.Connection) -> dict:
    """The lane asked with no embedder, no reranker and no LLM at all, each time this file is
    built. That it still answers is a claim of the site, so it is tried and not inferred."""
    reply = ask(conn, NAMED, as_of=date.fromisoformat(AS_OF), configuration="with_graph",
                settings=Settings(), models=ModelSet(), writer=NullTraceWriter())
    if (reply.status, reply.route) != ("answered", "graph") or reply.trace.fallbacks:
        raise ExportError("the graph lane no longer answers without an embedder")
    return {"question": NAMED, "models": [], "status": reply.status, "route": reply.route,
            "answer": reply.text}


def _recorded(name: str) -> dict | None:
    """A recording that a story points to, if it has been made."""
    made = existing(RECORDINGS / f"{name}.json")
    return made and {
        "question": made["request"]["question"], "as_of": made["request"]["as_of"],
        "recording": name, "status": made["response"]["status"],
        "trace_id": made["response"]["trace_id"], "answer": made["response"]["text"]}


# ---- 3.8 as-of ----

_REASON_FILE = "blobs/JNJ/0000200406-24-000075/jnj-20240630.htm"
_REASON_HEADING = re.compile(r"Note \d+\s*[-–—]\s*Kenvue separation")


def _reason(accession: str, taken_out: int) -> dict:
    """Why the figure changed, in the words of the report that changed it. The sales of the
    separated business must be exactly the difference between the two figures."""
    if accession not in _REASON_FILE:
        raise ExportError(f"the reason is quoted from another filing than {accession}")
    blocks = [b.text for b in narrative.blocks_from_html((repo_root() / _REASON_FILE).read_bytes())]
    at = next((i for i, text in enumerate(blocks) if _REASON_HEADING.fullmatch(text)), None)
    if at is None or "recast" not in blocks[at + 1]:
        raise ExportError("the filing no longer states the reason of the restatement")
    row = blocks.index("Sales to customers", at)
    # the table's columns: the quarter, then the six months that the restated figure covers
    six_months = blocks[row + 2]
    if Decimal(six_months.strip("$").replace(",", "")) * 1_000_000 != taken_out:
        raise ExportError(f"the separated sales of {six_months} million are not the difference")
    return {"accession": accession, "heading": blocks[at], "quote": blocks[at + 1],
            "separated_sales": {"value": taken_out, "display": millions(taken_out)}}


def as_of(conn: psycopg.Connection) -> Exported:
    fixture = "fixtures/supersession_confirmed.json"
    case = json.loads(read(fixture))
    company = _company(conn, case["ticker"])

    def visible(moment: datetime) -> dict | None:
        """What the rule of the whole system shows at this moment."""
        rows = [f for f in AsOfContext(conn, moment).facts(
            company_id=company, concept=case["concept"], period_end=case["period_end"])
            if f["period_start"].isoformat() == case["period_start"]]
        return max(rows, key=lambda f: f["knowledge_time"]) if rows else None

    checked = check_records.problem(golden_folder(), "restatement", *check_records.restatement_claim(case)) is None
    figures = []
    for key in ("original", "superseding"):
        public = datetime.fromisoformat(case[key]["knowledge_time"])
        row = visible(public)
        if row is None or row["value"] != Decimal(case[key]["value"]) \
                or row["accession"] != case[key]["accession"]:
            raise ExportError(f"the {key} figure of {fixture} is not in the database")
        figures.append({"id": key, "fact_id": row["fact_id"], "value": int(row["value"]),
                        "display": millions(row["value"]), "public_at": utc(public),
                        "accession": row["accession"], "replaced_by": row["superseded_by"]})
    first, second = figures
    if first["replaced_by"] != second["fact_id"]:
        raise ExportError("the first figure does not point to the second")
    stops = []
    for asked in ("2023-07-01", "2024-01-01", "2025-01-01"):
        row = visible(_midnight(asked))
        stops.append({"as_of": asked, "shows": next((f["id"] for f in figures if row and
                                                     f["fact_id"] == row["fact_id"]), None),
                      "display": millions(row["value"]) if row else "nothing public yet"})
    reason = _reason(second["accession"], first["value"] - second["value"])
    askable = [r for r in map(_recorded, ("jnj-q2-2024-before", "jnj-q2-2024")) if r]
    path = _trace_path(TODAY_RUN)
    april = read_trace(path, BY_ID["cat-april"].question)
    guarded = {"press_release": "0000018230-24-000016", "report": "0000018230-24-000020"}
    known = filings(conn, guarded.values())
    limit = april["as_of"]
    passages = [{"passage_id": p["passage_id"], "accession": p["accession"], "section": p["section"]}
                for p in _stage(april, "context")["passages"]]
    if guarded["report"] in {p["accession"] for p in passages}:
        raise ExportError("the recorded run used a report that was not public yet")
    period = [case["period_start"], case["period_end"]]
    return _story(
        conn, "as-of", run=TODAY_RUN, trace=april,
        used=[first["accession"], second["accession"], *guarded.values(),
              *(p["accession"] for p in passages)],
        sources=[file_source(fixture), file_source(path), file_source(_REASON_FILE), file_source(TEXTS),
                 database_source("facts, documents, tickers")],
        label=None if checked else "No second agent has checked this example yet",
        gaps=[missing("A recorded question for the Johnson & Johnson figure",
                      "It cannot be asked: fiscal 2023 is not in the loaded calendar, and the numbers"
                      " lane declines totals over two quarters. These are stored rows"),
              missing("run_id and trace_id for the Johnson & Johnson part",
                      "Those given above belong to the Caterpillar question of step 7")],
        items={
            "period": {"ticker": case["ticker"], "start": period[0], "end": period[1]},
            "figures": figures, "stops": stops,
            "changes": [{"from": f["public_at"], "shows": f["id"]} for f in figures],
            "countersigned": checked, "reason": reason,
            **({"askable": askable} if askable else {}),
            "text": {"question": april["question"], "recording": "cat-april", "as_of": limit,
                     "documents": [{"kind": kind, "accession": a, "form": known[a]["form"],
                                    "public_at": known[a]["public_at"],
                                    "visible": known[a]["public_at"] <= limit}
                                   for kind, a in guarded.items()],
                     "passages": passages},
            "filter": "knowledge_time <= as_of"},
        values={
            "period_start": day(period[0]), "period_end": day(period[1]),
            "first_value": first["display"], "first_day": day(first["public_at"]),
            "first_accession": first["accession"],
            "second_value": second["display"], "second_day": day(second["public_at"]),
            "second_accession": second["accession"],
            "reason_sentence": results.texts()["stories"]["as_of_reason"]["text"].format(
                separated_sales=reason["separated_sales"]["display"]),
            "press_release_day": day(known[guarded["press_release"]]["public_at"]),
            "report_day": day(known[guarded["report"]]["public_at"]), "text_as_of": day(limit)})


# ---- 3.9 checking ----

_CLAIMS = (("bare", "416,161", True), ("million", "$416,161 million", True),
           ("billion", "$416,161 billion", False), ("rounded", "$416.2 billion", False),
           ("known_limit", "Net income was 416,161 million", True))


_WORDS_FOR = {1: "one", 2: "two", 3: "three"}


def _figures(step: dict) -> list[str]:
    """The figures of a draft, without the IDs of the results it cites."""
    draft = re.sub(r"\[r\d+\]", "", step["arguments"]["answer"])
    return re.findall(r"\d[\d,.]*\d", draft)


def checking(conn: psycopg.Connection) -> Exported:
    old_path, new_path = _trace_path(FIRST_AGENT_RUN), _trace_path(AGENT_RUN)
    refused, passed = read_trace(old_path, GROWTH), read_trace(new_path, GROWTH)
    table = chunks(conn, [297])[297]
    lines = table["text"].splitlines()
    note = next(line for line in lines if "in millions" in line)
    claims = []
    for key, words, expected in _CLAIMS:
        problems = [p for m in extract_numbers(words) if (p := text_mismatch(m, table["text"]))]
        if (not problems) != expected:
            raise ExportError(f"the check now decides differently about {words!r}")
        claims.append({"id": key, "claim": words, "passes": not problems,
                       "reason": problems[0] if problems else None})
    drafts = [s for s in refused["agent_steps"] if s["action"] == "finish"]
    later = [s for s in passed["agent_steps"] if s["action"] == "finish"][-1]
    if drafts[0]["arguments"]["answer"] != later["arguments"]["answer"]:
        raise ExportError("the accepted answer is not the sentence that was refused before")
    if _figures(drafts[0]) != _figures(drafts[1]) or any(
            f["kind"] != "number" or "does not cite" not in f["detail"]
            for c in refused["checks"] for f in c["failures"]):
        raise ExportError("the refused drafts differ in more than the sources they name")
    return _story(
        conn, "checking", run=FIRST_AGENT_RUN, trace=refused,
        used={table["accession"], *(c[1:21] for c in passed["outcome"]["citations"])},
        sources=[file_source(old_path), file_source(new_path),
                 file_source("backend/src/us_rag/query/numbers_in_text.py"), file_source(TEXTS),
                 database_source("chunks, documents")],
        label="Refused draft, shown to explain the check",
        gaps=[missing("A run for example A", "The claims are examples from the documentation. The"
                      " passage is real, and today's check decided about them when this file was"
                      " written")],
        items={
            "passage": {"chunk_id": 297, "passage_id": "p1", "accession": table["accession"],
                        "section": table["section"], "note": note, "row": "Total net sales",
                        "digits": "416,161", "text": table["text"]},
            "claims": claims,
            "refused": [{"attempt": c["attempt"], "draft": s["arguments"]["answer"],
                         "failures": c["failures"]}
                        for s, c in zip(drafts, refused["checks"], strict=True)],
            "shown_instead": {"status": refused["outcome"]["status"],
                              "text": refused["outcome"]["text"],
                              "reason": refused["outcome"]["reason"]},
            "accepted": {"run_id": AGENT_RUN, "trace_id": passed["trace_id"],
                         "code_version": passed["code_version"],
                         "recorded_at": passed["started_at"],
                         "draft": later["arguments"]["answer"],
                         "figures_checked": passed["checks"][-1]["numbers_checked"],
                         "answer": passed["outcome"]["text"]}},
        values={"note": note, "figure": "416,161", "shown_instead": refused["outcome"]["text"],
                "refused_sentence": results.texts()["stories"]["checking_refused"]["text"].format(
                    **{key: _WORDS_FOR[len(c["failures"])]
                       for key, c in zip(("first", "second"), refused["checks"], strict=True)}),
                "refusals": str(len(drafts))})


# ---- 3.10 one evaluation run ----


def evaluation_run(conn: psycopg.Connection) -> Exported:
    name = "small_chunks"
    rows = [r for r in results.shown_rows() if r.question_set == "golden_text"
            and r.mode == "search_only"]
    row = next(r for r in rows if r.configuration == name)
    # its own parent run, also when the parent has been measured again since
    parent = next(r for r in read_rows(repo_root() / "evaluation_results") if r.run_id == row.compared_run_id)
    files = [f"{RUNS}/{r.run_id}/questions.jsonl" for r in (parent, row)]
    before, after = (_scores(file) for file in files)
    judged = results.comparison(row.comparisons["mrr"])
    texts = {q.id: q.question for q in load_question_set("golden_text")}
    squares = []
    for i in sorted(after):
        change = (after[i] > before[i]) - (after[i] < before[i])
        outcome = {1: "better", -1: "worse", 0: "same"}[change]
        listed = "better" if i in judged["better"] else "worse" if i in judged["worse"] else "same"
        if outcome != listed:
            raise ExportError(f"{i}: the run says {outcome}, the results row says {listed}")
        squares.append({"id": i, "question": texts[i], "outcome": outcome,
                        "parent": f"{before[i]:.2f}", "changed": f"{after[i]:.2f}"})
    sets = {s["name"]: s for s in chunk_sets(conn)}
    # as many as the results page shows: the more there are, the likelier one passes by luck
    counted = [c for r in results.results().body["rows"] for c in r["comparisons"]]
    return _story(
        conn, "evaluation-run", run=row.run_id, used=[],
        label="Provisional: the answer keys have not passed all three checks"
        if provisional(row, read_states(golden_folder())) else None,
        sources=[*(file_source(f) for f in files), file_source("evaluation_results/results.jsonl"),
                 file_source("golden/factual_v0.yaml"), database_source("chunk_sets")],
        gaps=[missing("trace_id", "A run holds one trace per question")],
        question=None,
        items={
            "row": _run(row), "parent": _run(parent),
            "changed": next(c["changed"] for c in results.configurations().body["configurations"]
                            if c["name"] == name),
            "score": "mrr", "squares": squares, "comparison": judged},
        values={
            "configuration": name, "parent": parent.configuration,
            "target_tokens": str(sets["small"]["target_tokens"]), "questions": str(row.questions),
            "won": str(len(judged["better"])), "lost": str(len(judged["worse"])),
            "tied": str(judged["same"]), "chance": f"{judged['chance_by_luck'] * 100:.0f} percent",
            "limit": "5 percent", "verdict": judged["verdict"],
            "parent_score": results.display(parent, "mrr", parent.scores["mrr"]),
            "score": results.display(row, "mrr", row.scores["mrr"]),
            "comparisons_made": str(len(counted))})


def _run(row: ResultRow) -> dict:
    return {"configuration": row.configuration, "run_id": row.run_id,
            "code_version": row.code_version, "finished_at": row.finished_at}


def _scores(path: str) -> dict[str, float]:
    records = (json.loads(line) for line in read(path).splitlines())
    return {r["id"]: r["scores"]["mrr"] for r in records if "mrr" in r["scores"]}


STORIES: dict[str, Callable[[psycopg.Connection], Exported]] = {
    "ingestion": ingestion, "chunking": chunking, "router": router, "numbers": numbers,
    "text": text, "agent": agent, "graph": graph, "as-of": as_of, "checking": checking,
    "evaluation-run": evaluation_run}
