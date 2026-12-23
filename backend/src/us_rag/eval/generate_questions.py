"""Make the generated question set (HLD §12.1, R1_lld.md §14). Owner: engineer H.

Run by hand; the result is spot-checked by a person and then frozen as
golden/generated_v1.yaml. Rejected questions are kept, each with its reason.

    python -m us_rag.eval.generate_questions --dry-run          how many calls it would make
    python -m us_rag.eval.generate_questions --max-calls 40     write some; repeat to continue
    python -m us_rag.eval.generate_questions --freeze           filter and save the set

Written questions are saved one by one in evaluation_results/runs/generate_seed<seed>_per<n>/, so a
stopped run continues where it was. Freezing makes no calls, and works on a part of the
sample too: the companies take turns, so a part is still spread evenly.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta, timezone
from pathlib import Path

import psycopg
import yaml

from us_rag.env import repo_root
from us_rag.eval.judge import CappedLLM
from us_rag.eval.question_sets import Quote, golden_folder
from us_rag.eval.scoring import contains_normalized, contains_quote, normalized
from us_rag.ingest.narrative import sections_for_document
from us_rag.models.base import LLM, ModelBadReply
from us_rag.prompts import load_prompt

OUTPUT_FILE = "generated_v1.yaml"
KEPT_PER_COMPANY = 12
SPOT_CHECKS_PER_COMPANY = 3
PASSAGE_CHARS = (1200, 2800)  # about 300 to 700 tokens; larger than a small chunk on purpose
MIN_QUOTE_WORDS = 5
COPIED_RUN = 8                # this many words in a row, shared with the passage: copied wording
DUPLICATE_SHARE = 0.8         # share of words two questions have in common
DEFAULT_MAX_CALLS = 30

# out of 20 passages of one company: (form, kind of section) -> how many
_SHARES = {
    ("10-K", "business"): 2, ("10-K", "risk"): 3, ("10-K", "results"): 3,
    ("10-Q", "results"): 4, ("10-Q", "risk"): 2, ("8-K", "release"): 6,
}
_KINDS = {"Item 1": "business", "Item 1A": "risk", "Item 7": "results",
          "Part I Item 2 (MD&A)": "results", "Part II Item 1A (Risk Factors)": "risk"}


@dataclass(frozen=True)
class SampledPassage:
    ticker: str
    accession: str
    doc_type: str
    section: str
    public_date: date  # the UTC date of knowledge_time
    text: str          # cut from the whole section, not taken from a chunk set
    company: str = ""  # the name, for the prompt
    period: str = ""   # "FY2025 Q3", or the publication date where no fiscal period is known


@dataclass(frozen=True)
class GeneratedQuestion:
    id: str            # G001, ...
    question: str
    as_of: date        # set by code: public_date + 1 day
    quotes: tuple[Quote, ...]
    group: str         # plain | copied_wording
    rejected: str | None = None  # quote_not_found | quote_too_short | near_duplicate |
    #                              leaks_answer | bad_reply | over_company_share


# ---- 1. sample ----


def sample_passages(conn: psycopg.Connection, *, per_company: int = 20,
                    seed: int = 1) -> list[SampledPassage]:
    """The same seed gives the same sample. Companies take turns in the list."""
    companies = conn.execute(
        "SELECT ticker, company_id, name FROM tickers JOIN companies USING (company_id)"
        " ORDER BY ticker").fetchall()
    samples = [_sample_company(conn, *company, per_company, seed) for company in companies]
    longest = max((len(s) for s in samples), default=0)
    return [s[i] for i in range(longest) for s in samples if i < len(s)]


def _sample_company(conn: psycopg.Connection, ticker: str, company_id: int, name: str,
                    per_company: int, seed: int) -> list[SampledPassage]:
    dice = random.Random(f"{seed}:{ticker}")
    documents = conn.execute(
        "SELECT accession, form, acceptance_datetime, blob_path,"
        " (SELECT min(fiscal_context) FROM chunks c WHERE c.accession = d.accession)"
        " FROM documents d WHERE company_id = %s AND corpus AND status = 'fetched'"
        " AND blob_path IS NOT NULL ORDER BY accession", (company_id,)).fetchall()
    dice.shuffle(documents)
    wanted = {key: max(1, round(share * per_company / sum(_SHARES.values())))
              for key, share in _SHARES.items()}
    picked: list[SampledPassage] = []
    for _ in range(3):  # a second passage from one section only if there are too few
        for accession, form, known, blob, fiscal in documents:
            if len(picked) >= per_company or not any(wanted.values()):
                break
            kinds = {k for (f, k), n in wanted.items() if n and form.startswith(f)}
            if not kinds:
                continue
            path = repo_root() / blob
            if not path.exists():
                continue
            sections = list(sections_for_document(form, path.parent, path).items())
            dice.shuffle(sections)
            for section, paragraphs in sections:
                kind = "release" if form.startswith("8-K") else _KINDS.get(section)
                if kind not in kinds or (text := _cut_passage(paragraphs, dice)) is None:
                    continue
                if any(p.text == text for p in picked):
                    continue
                public = known.astimezone(timezone.utc).date()
                picked.append(SampledPassage(
                    ticker, accession, form, section, public, text, company=name,
                    period=fiscal or f"published on {public.isoformat()}"))
                wanted[next(k for k in wanted if form.startswith(k[0]) and k[1] == kind)] -= 1
                break  # one passage per filing and round, so no filing dominates
    return picked[:per_company]


def _cut_passage(paragraphs: Sequence[str], dice: random.Random) -> str | None:
    """Whole paragraphs in a row from a random start, with real prose in them. None: no luck."""
    smallest, largest = PASSAGE_CHARS
    starts = list(range(len(paragraphs)))
    dice.shuffle(starts)
    for start in starts[:40]:
        taken: list[str] = []
        for paragraph in paragraphs[start:]:
            if taken and sum(map(len, taken)) + len(paragraph) > largest:
                break
            taken.append(paragraph)
        text = "\n".join(taken)
        prose = sum(len(p) for p in taken if len(p) >= 150)  # table cells are short
        if smallest <= len(text) <= 2 * largest and prose >= 0.6 * len(text):
            return text
    return None


# ---- 2. write ----


def write_question(llm: LLM, passage: SampledPassage) -> GeneratedQuestion:
    """Prompt "write_question", json_mode, for one passage. The id is given by the caller."""
    prompt = load_prompt("write_question")
    as_of = passage.public_date + timedelta(days=1)  # a date means its first minute, in UTC
    bad = GeneratedQuestion("", "", as_of, (), "plain", "bad_reply")
    try:
        reply = llm.complete(
            prompt.render(company=f"{passage.company} ({passage.ticker})", passage=passage.text,
                          accession=passage.accession, section=passage.section,
                          period=passage.period),
            system=prompt.system or None, json_mode=True, max_tokens=1024)
        data = json.loads(reply.text)
    except (ModelBadReply, json.JSONDecodeError):
        return bad
    if not isinstance(data, dict):
        return bad
    question, quote = data.get("question"), data.get("quote")
    if not (isinstance(question, str) and question.strip() and isinstance(quote, str) and quote.strip()):
        return bad
    if (data.get("accession"), data.get("section")) != (passage.accession, passage.section):
        return replace(bad, question=question)
    key = Quote(passage.accession, passage.section, " ".join(quote.split()))
    return GeneratedQuestion("", " ".join(question.split()), as_of, (key,), "plain")


# ---- 3. filter ----


def filter_questions(conn: psycopg.Connection, questions: Sequence[GeneratedQuestion],
                     passages: Sequence[SampledPassage]) -> list[GeneratedQuestion]:
    """Apply the filters of HLD §12.1 in order; returns all, rejected ones marked.
    `passages[i]` is the passage `questions[i]` was written from."""
    stored = [(accession, section, known, normalized(text)) for accession, section, known, text in
              conn.execute("SELECT accession, section, knowledge_time, text FROM chunks"
                           " WHERE knowledge_time <= %s ORDER BY knowledge_time, chunk_id",
                           (max((q.as_of for q in questions), default=date.min),)).fetchall()]
    results: list[GeneratedQuestion] = []
    kept: list[GeneratedQuestion] = []
    per_company: Counter[str] = Counter()
    for question, passage in zip(questions, passages, strict=True):
        question = _filter_one(question, passage, stored, kept)
        if question.rejected is None and per_company[passage.ticker] >= KEPT_PER_COMPANY:
            question = replace(question, rejected="over_company_share")
        if question.rejected is None:
            per_company[passage.ticker] += 1
            kept.append(question)
        results.append(question)
    return results


def _filter_one(q: GeneratedQuestion, passage: SampledPassage, stored: list[tuple],
                kept: Sequence[GeneratedQuestion]) -> GeneratedQuestion:
    if q.rejected:
        return q
    key = q.quotes[0]
    if not contains_quote(passage.text, key.quote):
        return replace(q, rejected="quote_not_found")
    if len(key.quote.split()) < MIN_QUOTE_WORDS:
        return replace(q, rejected="quote_too_short")
    q = replace(q, quotes=_all_places(key, q.as_of, stored))
    if any(_near_duplicate(q.question, other.question) for other in kept):
        return replace(q, rejected="near_duplicate")
    if _longest_shared_run(q.question, passage.text) >= COPIED_RUN:
        q = replace(q, group="copied_wording")
    if any(quote.accession in q.question or contains_quote(q.question, quote.quote)
           for quote in q.quotes):
        return replace(q, rejected="leaks_answer")
    return q


def _all_places(key: Quote, as_of: date, stored: list[tuple]) -> tuple[Quote, ...]:
    """The key, and every other filing public by that date with the same sentence. Scoring
    counts them as one answer that may be found in any of these places."""
    words = normalized(key.quote)
    places = {(key.accession, key.section): key}
    for accession, section, known, text in stored:
        if (accession, section) not in places and _public(known, as_of) and contains_normalized(text, words):
            places[(accession, section)] = Quote(accession, section, key.quote)
    return tuple(places.values())


def _public(known, as_of: date) -> bool:
    return known.astimezone(timezone.utc).date() < as_of  # as_of counts from midnight UTC


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", normalized(text))


def _near_duplicate(a: str, b: str) -> bool:
    """Almost the same words and the same numbers: "fiscal 2024" and "fiscal 2025" differ."""
    first, second = set(_words(a)), set(_words(b))
    digits = [{w for w in words if any(c.isdigit() for c in w)} for words in (first, second)]
    return digits[0] == digits[1] and len(first & second) >= DUPLICATE_SHARE * len(first | second)


def _longest_shared_run(question: str, passage: str) -> int:
    words, text = _words(question), " " + " ".join(_words(passage)) + " "
    longest = 0
    for start in range(len(words)):
        while (end := start + longest + 1) <= len(words) and f" {' '.join(words[start:end])} " in text:
            longest += 1
    return longest


# ---- 4. the whole pipeline ----


def saved_sample(conn: psycopg.Connection, folder: Path, *, per_company: int,
                 seed: int) -> list[SampledPassage]:
    """The sample, kept on disk: making it reads about 150 filings (two minutes), and a later
    change to the filing reader must not change it half way through."""
    path = folder / "passages.jsonl"
    if not path.exists():
        print("sampling passages (reads the filings, no model; about two minutes)", flush=True)
        passages = sample_passages(conn, per_company=per_company, seed=seed)
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(asdict(p), ensure_ascii=False, default=str) + "\n"
                                for p in passages), encoding="utf-8")
    return [_passage(json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines()]


def _passage(data: dict) -> SampledPassage:
    return SampledPassage(**data | {"public_date": date.fromisoformat(data["public_date"])})


def write_all(llm: LLM, passages: Sequence[SampledPassage], folder: Path) -> int:
    """Write a question for each passage not done yet, saving each at once. Returns how many
    were written now. A model error (cap, quota, no connection) passes to the caller."""
    done = load_written(folder)
    folder.mkdir(parents=True, exist_ok=True)
    count = 0
    for i, passage in enumerate(passages, start=1):
        qid = f"G{i:03d}"
        if qid in done:
            continue
        question = replace(write_question(llm, passage), id=qid)
        line = {"question": asdict(question), "passage": asdict(passage), "model": llm.name,
                "prompt_version": load_prompt("write_question").version}
        with (folder / "written.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
        count += 1
    return count


def load_written(folder: Path) -> dict[str, dict]:
    path = folder / "written.jsonl"
    if not path.exists():
        return {}
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {line["question"]["id"]: line for line in lines}


def freeze(conn: psycopg.Connection, folder: Path, golden: Path, *, seed: int = 1) -> dict:
    """Filter what has been written and save the set. An existing set is never replaced: a
    later version is a new file (HLD §12.1, step 6)."""
    path = golden / OUTPUT_FILE
    if path.exists():
        raise ValueError(f"{path} exists; a frozen set is never changed")
    lines = [line for _, line in sorted(load_written(folder).items())]
    if not lines:
        raise ValueError("no question has been written yet")
    if len(makers := {(line["model"], line["prompt_version"]) for line in lines}) > 1:
        raise ValueError(f"the questions come from different models or prompts: {sorted(makers)}")
    passages = [_passage(line["passage"]) for line in lines]
    questions = [GeneratedQuestion(**line["question"] | {
        "as_of": date.fromisoformat(line["question"]["as_of"]),
        "quotes": tuple(Quote(**q) for q in line["question"]["quotes"])}) for line in lines]
    results = filter_questions(conn, questions, passages)
    kept = [q for q in results if q.rejected is None]
    ticker = {q.id: p.ticker for q, p in zip(results, passages)}
    data = {
        "status": "draft", "model": lines[0]["model"], "prompt_version": lines[0]["prompt_version"],
        "seed": seed, "passages_used": len(lines),
        "rejected_counts": dict(Counter(q.rejected for q in results if q.rejected)),
        "spot_check": _spot_checks(kept, ticker, seed),
        "questions": [_entry(q) for q in kept],
        "rejected": [_entry(q) | {"reason": q.rejected} for q in results if q.rejected],
    }
    header = ("# Generated questions (HLD §12.1). Written by a model, filtered by code. OWNER: read the\n"
              "# questions listed under spot_check: is the question clear, does the quote answer it,\n"
              "# would a real person ask it? If more than 3 of 30 are bad, the set is made again.\n"
              "# Always reported apart from the hand-written questions.\n")
    path.write_text(header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100),
                    encoding="utf-8")
    return data


def _entry(q: GeneratedQuestion) -> dict:
    return {"id": q.id, "question": q.question, "as_of": q.as_of, "group": q.group,
            "status": "draft", "quotes": [asdict(quote) for quote in q.quotes]}


def _spot_checks(kept: Sequence[GeneratedQuestion], ticker: dict[str, str], seed: int) -> list[str]:
    dice = random.Random(seed)
    by_company: dict[str, list[str]] = {}
    for q in kept:
        by_company.setdefault(ticker[q.id], []).append(q.id)
    return sorted(i for ids in by_company.values()
                  for i in dice.sample(ids, min(SPOT_CHECKS_PER_COMPANY, len(ids))))


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.db import connect_ro
    from us_rag.models.base import ModelError
    from us_rag.models.factory import build_models
    from us_rag.settings import load_settings

    parser = argparse.ArgumentParser(description="Write the generated question set")
    parser.add_argument("--per-company", type=int, default=20, help="passages per company")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS)
    parser.add_argument("--dry-run", action="store_true", help="only say how many calls it needs")
    parser.add_argument("--freeze", action="store_true", help="filter and save the set; no calls")
    args = parser.parse_args(argv)
    settings = load_settings()
    folder = settings.eval_dir / "runs" / f"generate_seed{args.seed}_per{args.per_company}"
    with connect_ro() as conn:
        if args.freeze:
            try:
                data = freeze(conn, folder, golden_folder(), seed=args.seed)
            except ValueError as error:
                print(f"Error: {error}")
                return 2
            print(f"{len(data['questions'])} kept, rejected: {data['rejected_counts']}. Saved in"
                  f" {golden_folder() / OUTPUT_FILE}")
            return 0
        passages = saved_sample(conn, folder, per_company=args.per_company, seed=args.seed)
    waiting = len(passages) - len(load_written(folder))
    print(f"{len(passages)} passages; {waiting} calls needed, one per passage; at most"
          f" {args.max_calls} in this run.", flush=True)
    if args.dry_run or waiting <= 0:
        return 0
    real = build_models(settings).llm
    if real is None:
        print("No LLM is configured: set LLM_URL and LLM_MODEL.")
        return 2
    llm = CappedLLM(real, args.max_calls)
    try:
        write_all(llm, passages, folder)
    except ModelError as error:
        print(f"Stopped after {llm.calls} calls: {error}\nEverything so far is saved; run the same"
              " command again to continue, or --freeze to use what there is.")
        return 3
    print("All questions are written. Next: --freeze")
    return 0


if __name__ == "__main__":
    sys.exit(main())
