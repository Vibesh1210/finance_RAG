"""Make the generated question set (HLD §12.1, ADR-0031).

A Claude Code agent writes the questions, so the work goes to it and comes back by files
(eval/handover.py). The result is frozen as golden/generated_v1.yaml. It starts as a draft
and goes through the three checks of every set (eval/check_keys.py, ADR-0032). Rejected questions are kept, each with its reason.

    python -m us_rag.eval.generate_questions --dry-run     how many tasks it would write
    python -m us_rag.eval.generate_questions               write the tasks for the agent
    python -m us_rag.eval.generate_questions --take ID --writer claude-code:<model id>
    python -m us_rag.eval.generate_questions --freeze      filter and save the set

None of these calls a model. The second way, `--llm --max-calls 40`, asks the working LLM.

Written questions are saved one by one in evaluation_results/runs/generate_seed<seed>_per<n>/, so a
stopped run continues where it was. Freezing makes no calls, and works on a part of the
sample too: the companies take turns, so a part is still spread evenly.
"""

from __future__ import annotations

import argparse
import hashlib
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
from us_rag.eval import handover
from us_rag.eval.handover import Handover, TakenIn, Task
from us_rag.eval.judge import CappedLLM
from us_rag.eval.question_sets import Quote, golden_folder
from us_rag.eval.scoring import contains_normalized, contains_quote, normalized
from us_rag.ingest.narrative import sections_for_document
from us_rag.models.base import LLM, ModelBadReply
from us_rag.prompts import load_prompt

OUTPUT_FILE = "generated_v1.yaml"
KEPT_PER_COMPANY = 12
PASSAGE_CHARS = (1200, 2800)  # about 300 to 700 tokens; larger than a small chunk on purpose
MIN_QUOTE_WORDS = 5
COPIED_RUN = 8                # this many words in a row, shared with the passage: copied wording
DUPLICATE_SHARE = 0.8         # share of words two questions have in common
SAME_REPORT = timedelta(days=30)  # a press release and its 10-Q; two quarters are about 90 days apart
DEFAULT_MAX_CALLS = 30

# what an agent may call its question; the brief write_question_agent.txt explains each
KINDS = ("reason", "risk", "segment", "event", "figure")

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
    kind: str = ""     # one of KINDS; empty for a question by the working LLM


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
    try:
        reply = llm.complete(
            prompt.render(company=f"{passage.company} ({passage.ticker})", passage=passage.text,
                          accession=passage.accession, section=passage.section,
                          period=passage.period),
            system=prompt.system or None, json_mode=True, max_tokens=1024)
        data = json.loads(reply.text)
    except (ModelBadReply, json.JSONDecodeError):
        data = None
    return parse_question(data, passage)


def parse_question(data: object, passage: SampledPassage) -> GeneratedQuestion:
    """The one check of a written question's shape, whoever wrote it."""
    as_of = passage.public_date + timedelta(days=1)  # a date means its first minute, in UTC
    bad = GeneratedQuestion("", "", as_of, (), "plain", "bad_reply")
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
    return _apply_filters(questions, passages, stored)


def _apply_filters(questions: Sequence[GeneratedQuestion], passages: Sequence[SampledPassage],
                   stored: list[tuple]) -> list[GeneratedQuestion]:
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
    """The key, and the other filings of the same report with the same sentence. Scoring counts
    them as one answer that may be found in any of these places. A question names its period, and
    companies repeat whole paragraphs every quarter: an older filing with the same words is not
    what was asked for."""
    words = normalized(key.quote)
    places = {(key.accession, key.section): key}
    for accession, section, known, text in stored:
        if ((accession, section) not in places and _public(known, as_of)
                and as_of - known.astimezone(timezone.utc).date() <= SAME_REPORT
                and contains_normalized(text, words)):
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
    return load_sample(folder)


def load_sample(folder: Path) -> list[SampledPassage]:
    lines = (folder / "passages.jsonl").read_text(encoding="utf-8").splitlines()
    return [_passage(json.loads(line)) for line in lines]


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
        _save_question(folder, replace(write_question(llm, passage), id=qid), passage, llm.name,
                       load_prompt("write_question").version)
        count += 1
    return count


def _save_question(folder: Path, question: GeneratedQuestion, passage: SampledPassage, writer: str,
                   version: str, **more: str) -> None:
    line = {"question": asdict(question), "passage": asdict(passage), "model": writer,
            "prompt_version": version} | more
    with (folder / "written.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")


def load_written(folder: Path) -> dict[str, dict]:
    path = folder / "written.jsonl"
    if not path.exists():
        return {}
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {line["question"]["id"]: line for line in lines}


def _questions(lines: Sequence[dict]) -> tuple[list[GeneratedQuestion], list[SampledPassage]]:
    return [GeneratedQuestion(**line["question"] | {
        "as_of": date.fromisoformat(line["question"]["as_of"]),
        "quotes": tuple(Quote(**q) for q in line["question"]["quotes"])}) for line in lines], [
        _passage(line["passage"]) for line in lines]


# ---- the agent as writer: tasks out, questions in (ADR-0031) ----


def _agent_version() -> str:
    return f"{load_prompt('write_question').version}+{load_prompt('write_question_agent').version}"


def _fingerprint(passage: SampledPassage) -> str:
    text = json.dumps(asdict(passage), ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def prepare_questions(passages: Sequence[SampledPassage], folder: Path) -> Handover:
    """One task for each sampled passage that has no question yet."""
    done = load_written(folder)
    todo = {qid: p for i, p in enumerate(passages, start=1) if (qid := f"G{i:03d}") not in done}
    if not todo:
        raise ValueError("nothing left to write; the next step is `make questions FREEZE=1`")
    tasks = [Task(qid, (
        f"Company: {p.company} ({p.ticker})\nForm: {p.doc_type}\nFiling: {p.accession}\n"
        f"Section: {p.section}\nPeriod: {p.period}\nPublic since: {p.public_date}\n\n"
        f"<passage>\n{p.text}\n</passage>")) for qid, p in todo.items()]
    prompt, given = load_prompt("write_question"), "(as the task says)"
    rules = prompt.render(company=given, accession=given, section=given, period=given,
                          passage="(the passage of the task)")
    return Handover("write_question_agent", f"{prompt.system}\n\n{rules}", handover.split([tasks]),
                    {"kind": "question", "version": _agent_version(), "folder": folder.name,
                     "tasks": {qid: _fingerprint(p) for qid, p in todo.items()}})


def take_questions(runs: Path, handover_id: str, writer: str) -> TakenIn:
    """Checks an agent's questions and saves them beside those written before. A reply of the
    wrong shape is listed and can be corrected. Any other question is kept, and the filters are
    shown at once; freezing runs them again, then also against all other filings."""
    handover.check_agent(writer)
    key = handover.read_key(runs, handover_id, "question")
    handover.check_version(key, _agent_version())
    folder = runs / key["folder"]
    passages = {f"G{i:03d}": p for i, p in enumerate(load_sample(folder), start=1)}
    if any(qid not in passages or _fingerprint(passages[qid]) != mark
           for qid, mark in key["tasks"].items()):
        raise ValueError(f"the sample in {folder} has changed since the tasks were written")
    done = load_written(folder)
    handover.check_one_agent(list(done.values()), handover_id, writer, lambda line: line["model"])

    def parse(qid: str, reply: dict) -> GeneratedQuestion:
        question = parse_question(reply, passages[qid])
        if question.rejected:
            raise ModelBadReply(writer, "questions", "it needs a question, a quote, and the filing and"
                                                     " section of its own task")
        if reply.get("kind") not in KINDS:
            raise ModelBadReply(writer, "questions", f"kind is {reply.get('kind')!r}, not one of"
                                                     f" {', '.join(KINDS)}")
        return replace(question, id=qid, kind=reply["kind"])

    good, problems = handover.read_replies(runs, handover_id, key, parse)
    new = {qid: q for qid, q in sorted(good.items()) if qid not in done}
    for qid, question in new.items():
        _save_question(folder, question, passages[qid], writer, key["version"], handover=handover_id)
    written = [line for _, line in sorted(load_written(folder).items())]
    filtered = Counter(q.rejected for q in _apply_filters(*_questions(written), []) if q.rejected)
    return TakenIn(len(new), len(good) - len(new), problems, filtered=dict(filtered))


def freeze(conn: psycopg.Connection, folder: Path, golden: Path, *, seed: int = 1,
           dry_run: bool = False) -> dict:
    """Filter what has been written and save the set; `dry_run` filters and saves nothing. An
    existing set is never replaced: a later version is a new file (HLD §12.1, step 6)."""
    path = golden / OUTPUT_FILE
    if path.exists():
        raise ValueError(f"{path} exists; a frozen set is never changed")
    lines = [line for _, line in sorted(load_written(folder).items())]
    if not lines:
        raise ValueError("no question has been written yet")
    if len(makers := {(line["model"], line["prompt_version"]) for line in lines}) > 1:
        raise ValueError(f"the questions come from different models or prompts: {sorted(makers)}")
    questions, passages = _questions(lines)
    results = filter_questions(conn, questions, passages)
    kept = [q for q in results if q.rejected is None]
    data = {
        "status": "draft", "model": lines[0]["model"], "prompt_version": lines[0]["prompt_version"],
        "seed": seed, "passages_used": len(lines),
        "rejected_counts": dict(Counter(q.rejected for q in results if q.rejected)),
        "questions": [_entry(q) for q in kept],
        "rejected": [_entry(q) | {"reason": q.rejected} for q in results if q.rejected],
    }
    if dry_run:
        return data
    header = ("# Generated questions (HLD §12.1). Written by a model, filtered by code. Whether the set\n"
              "# can be trusted stands in set_states.yaml: code, a second agent and a random sample read\n"
              "# by the owner check it (ADR-0032).\n"
              "# Always reported apart from the hand-written questions.\n")
    path.write_text(header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100),
                    encoding="utf-8")
    return data


def _entry(q: GeneratedQuestion) -> dict:
    return {"id": q.id, "question": q.question, "as_of": q.as_of, "group": q.group,
            "status": "draft", "quotes": [asdict(quote) for quote in q.quotes]} | (
                {"kind": q.kind} if q.kind else {})


def _main_take(runs: Path, handover_id: str, writer: str | None) -> int:
    if not writer:
        raise ValueError("name the writer: --writer claude-code:<model id>")
    taken = take_questions(runs, handover_id, writer)
    print(f"{taken.new} new questions taken in, {taken.already} were there already.")
    if taken.filtered:
        print(f"The filters refuse, so far: {taken.filtered}. They are kept with their reason.")
    for place, why in taken.problems.items():
        print(f"  not taken in: {place}: {why}")
    if taken.problems:
        print("Let an agent complete or correct the replies, then run the same command again.")
        return 3
    print("Next: make questions FREEZE=1")
    return 0


def _main_tasks(passages: Sequence[SampledPassage], folder: Path, dry_run: bool) -> int:
    work = prepare_questions(passages, folder)
    print(f"{len(passages)} passages; {work.count} task{'s' * (work.count != 1)} in {len(work.parts)}"
          f" file{'s' * (len(work.parts) != 1)}, one question each.")
    if dry_run:
        return 0
    saved = work.save(folder.parent)
    print("Give each file to a fresh Claude Code agent as its whole brief:")
    print("\n".join(f"  {path}" for path in saved.files))
    print(f"Then: make questions-take HANDOVER={saved.id} WRITER=claude-code:<model id>")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.db import connect_ro
    from us_rag.models.base import ModelError
    from us_rag.models.factory import build_models
    from us_rag.settings import load_settings

    parser = argparse.ArgumentParser(description="Write the generated question set")
    parser.add_argument("--per-company", type=int, default=20, help="passages per company")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--take", metavar="HANDOVER", help="check and save the questions of an agent")
    parser.add_argument("--writer", help="with --take: claude-code:<model id>")
    parser.add_argument("--llm", action="store_true", help="ask the working LLM, not an agent")
    parser.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS, help="with --llm")
    parser.add_argument("--dry-run", action="store_true", help="only say how much work there is")
    parser.add_argument("--freeze", action="store_true", help="filter and save the set; no calls")
    args = parser.parse_args(argv)
    settings = load_settings()
    folder = settings.eval_dir / "runs" / f"generate_seed{args.seed}_per{args.per_company}"
    try:
        if args.take:
            return _main_take(folder.parent, args.take, args.writer)
        if args.freeze:
            with connect_ro() as conn:
                data = freeze(conn, folder, golden_folder(), seed=args.seed, dry_run=args.dry_run)
            print(f"{len(data['questions'])} kept, rejected: {data['rejected_counts']}. "
                  + ("Nothing was saved (dry run)." if args.dry_run
                     else f"Saved in {golden_folder() / OUTPUT_FILE}"))
            return 0
        if (folder / "passages.jsonl").exists():  # a saved sample needs no database
            passages = load_sample(folder)
        else:
            with connect_ro() as conn:
                passages = saved_sample(conn, folder, per_company=args.per_company, seed=args.seed)
        if not args.llm:
            return _main_tasks(passages, folder, args.dry_run)
    except ValueError as error:
        print(f"Error: {error}")
        return 2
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
