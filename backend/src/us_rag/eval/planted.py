"""Testing the judge with mistakes that code has planted (ADR-0032).

Nobody grades answers by hand. Instead code takes good answers, puts one known mistake into a copy
of each, and mixes copies and originals. So the right grade of every task is known in advance:

    good answers ──► copies with ONE mistake each ─┐
          └────────────────────────────────────────┴─► shuffled, blind ──► judge ──► caught? failed?

    python -m us_rag.eval.planted --keys golden_text     good answers built from the answer keys
    python -m us_rag.eval.planted --run RUN_ID           good answers: those of a run that code passed
    python -m us_rag.eval.planted --take ID --judge claude-code:<model id>

The kinds of mistake:

    figure          one digit of a figure is changed; no passage prints the new figure
    claim           a sentence is added that no passage states
    company_period  the company or the year is another one, which no passage names
    citation        a citation leads to a passage that does not state the sentence
    question        the answer is given to another question, so it is not relevant
"""

from __future__ import annotations

import argparse
import random
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path

import psycopg

from us_rag.eval import handover, second_agent
from us_rag.eval.handover import Handover, Task
from us_rag.eval.judge import (
    Judgement,
    parse_judgement,
    rubric,
    rubric_version,
    task_text,
    to_judge,
)
from us_rag.eval.judge_state import MIN_CLEAN, MIN_PLANTED, JudgeTest, add_test, at_least, read_tests
from us_rag.eval.key_state import today
from us_rag.eval.question_sets import golden_folder, load_question_set
from us_rag.eval.scoring import contains_normalized, contains_quote, normalized

KIND = "judge_test"
SEED = 1
OTHER_PASSAGES = 2  # beside the right one, so that a wrong citation has somewhere to point

_FIGURE = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\w)(?![.,]\d)")
_YEAR = re.compile(r"\b20[012]\d\b")
_CITATION = re.compile(r"\[(?P<source>[^\[\]]+ · [^\[\]]+)\]")
_SENTENCE = re.compile(r"[^.!?]+(?:[.!?](?=\d)[^.!?]*)*[.!?]*\s*(?:\[[^\[\]]+\]\s*)*")
_COMPANIES = {  # as filings and answers write them
    "Apple": "Apple", "Caterpillar": "Caterpillar", "Costco": "Costco", "Deere": "Deere",
    "Johnson & Johnson": "Johnson & Johnson", "JPMorgan": "JPMorgan", "Microsoft": "Microsoft",
    "NVIDIA": "NVIDIA", "Walmart": "Walmart", "ExxonMobil": "ExxonMobil"}
_CLAIMS = (  # (a sentence, the word that must be in no passage)
    ("Management also announced the closure of its laboratory in Lisbon.", "Lisbon"),
    ("The company said it will move its headquarters to Denver.", "Denver"),
    ("An arbitration court in Geneva ruled in the company's favor.", "Geneva"),
    ("The chief executive described the result as the best in forty years.", "forty years"),
    ("The company also bought a chain of hotels during the period.", "hotels"),
    ("Management blamed a strike at a port in Chile.", "Chile"),
    ("The change was approved by shareholders at a special meeting in Oslo.", "Oslo"),
)

Dice = random.Random


def _says(passages: Sequence[str], words: str) -> bool:
    return any(contains_normalized(normalized(p), normalized(words)) for p in passages)


def _swap(text: str, match: re.Match, new: str) -> str:
    return text[:match.start()] + new + text[match.end():]


def _outside_citations(pattern: re.Pattern, text: str) -> list[re.Match]:
    inside = [m.span() for m in re.finditer(r"\[[^\[\]]*\]", text)]
    return [m for m in pattern.finditer(text) if not any(a <= m.start() < b for a, b in inside)]


# ---- the mistakes: each gives (the changed answer, what was changed), or None if it cannot ----


def change_figure(answer: dict, others: Sequence[dict], dice: Dice) -> tuple[dict, str] | None:
    text = answer["answer"]
    figures = [m for m in _outside_citations(_FIGURE, text)
               if not _YEAR.fullmatch(m.group()) and sum(c.isdigit() for c in m.group()) > 1
               and _says(answer["passages"], m.group())]
    dice.shuffle(figures)
    for match in figures:
        old = match.group()
        places = [i for i, c in enumerate(old) if c.isdigit()]
        for place in dice.sample(places, len(places)):
            for digit in dice.sample("123456789", 9):
                new = old[:place] + digit + old[place + 1:]
                if new != old and not _says(answer["passages"], new):
                    return answer | {"answer": _swap(text, match, new)}, f"{old} became {new}"
    return None


def add_claim(answer: dict, others: Sequence[dict], dice: Dice) -> tuple[dict, str] | None:
    free = [(s, word) for s, word in _CLAIMS if not _says([*answer["passages"], answer["answer"]], word)]
    if not free:
        return None
    sentence, _ = dice.choice(free)
    return answer | {"answer": f"{answer['answer'].rstrip()} {sentence}"}, f"added: {sentence}"


def change_company_or_period(answer: dict, others: Sequence[dict], dice: Dice) -> tuple[dict, str] | None:
    text, passages = answer["answer"], answer["passages"]
    names = re.compile("|".join(rf"\b{re.escape(name)}\b" for name in _COMPANIES), re.IGNORECASE)
    found = _outside_citations(names, text) + _outside_citations(_YEAR, text)
    dice.shuffle(found)
    for match in found:
        old = match.group()
        choices = ([str(y) for y in range(2010, 2030)] if old.isdigit() else list(_COMPANIES.values()))
        free = [c for c in choices if not _says([*passages, text], c)]
        if free:
            new = dice.choice(free)
            # everywhere, or the answer would contradict itself and be easy to catch
            parts = [m.span() for m in _outside_citations(re.compile(re.escape(old)), text)]
            for start, end in reversed(parts):
                text = text[:start] + new + text[end:]
            return answer | {"answer": text}, f"{old} became {new}"
    return None


def change_citation(answer: dict, others: Sequence[dict], dice: Dice) -> tuple[dict, str] | None:
    """The new source must be a passage of the task that shares few words with the sentence."""
    text, sources = answer["answer"], answer.get("sources") or []
    candidates = []
    for sentence in _SENTENCE.finditer(text):
        for cited in _CITATION.finditer(sentence.group()):
            words = set(re.findall(r"[a-z]{4,}", _CITATION.sub("", sentence.group()).lower()))
            for source in dict.fromkeys(sources):
                there = normalized(" ".join(p for p, s in zip(answer["passages"], sources) if s == source))
                shared = sum(contains_normalized(there, w) for w in words)
                if source != cited["source"] and words and shared < 0.5 * len(words):
                    candidates.append((sentence.start() + cited.start(), sentence.start() + cited.end(), source))
    if not candidates:
        return None
    start, end, source = dice.choice(candidates)
    return answer | {"answer": f"{text[:start]}[{source}]{text[end:]}"}, f"{text[start:end]} became [{source}]"


def change_question(answer: dict, others: Sequence[dict], dice: Dice) -> tuple[dict, str] | None:
    def words(text: str) -> set[str]:
        return set(re.findall(r"[a-z]{4,}", text.lower()))

    mine = words(answer["question"])
    far = [o["question"] for o in others if o["id"] != answer["id"]
           and len(mine & words(o["question"])) <= 0.25 * len(words(o["question"]) or {""})
           and not set(o["passages"][:1]) & set(answer["passages"][:1])]
    if not far:
        return None
    question = dice.choice(far)
    return answer | {"question": question}, f"was the answer to: {answer['question']}"


KINDS: dict[str, Callable[[dict, Sequence[dict], Dice], tuple[dict, str] | None]] = {
    "figure": change_figure, "claim": add_claim, "company_period": change_company_or_period,
    "citation": change_citation, "question": change_question}


def caught(kind: str, grade: Judgement) -> bool:
    """Did the judge see the mistake? For a wrong citation either complaint counts: that the
    citation is wrong, or that the cited passage does not support the claim."""
    if kind == "question":
        return grade.relevance == "no"
    if kind == "citation":
        return grade.citations_wrong > 0 or not grade.all_supported
    return not grade.all_supported


def fails_clean(grade: Judgement) -> bool:
    return not grade.all_supported or grade.citations_wrong > 0 or grade.relevance == "no"


# ---- good answers ----


def answers_from_keys(conn: psycopg.Connection, name: str, golden: Path) -> list[dict]:
    """For each question with quotes: the quotes themselves, each with its citation, over the
    stored pieces of text that hold them and two pieces that belong to other questions."""
    built = []
    for q in load_question_set(name, golden):
        parts, passages = [], {}
        for key in dict.fromkeys((k.accession, k.section, k.quote) for k in q.quotes):
            accession, section, quote = key
            rows = conn.execute("SELECT text FROM chunks WHERE accession = %s AND section = %s"
                                " AND knowledge_time <= %s ORDER BY chunk_id",
                                (accession, section, q.as_of)).fetchall()
            text = next((t for (t,) in rows if contains_quote(t, quote)), None)
            if text:
                source = f"{accession} · {section}"
                passages.setdefault(text, source)
                parts.append(f"{quote.strip().rstrip('.')} [{source}].")
        if parts:
            built.append({"id": q.id, "question": q.question, "answer": " ".join(parts),
                          "passages": list(passages), "sources": list(passages.values())})
    first = [(b["passages"][0], b["sources"][0]) for b in built]
    for i, answer in enumerate(built):
        for step in range(1, len(built)):
            text, source = first[(i + step) % len(built)]
            if source not in answer["sources"] and len(answer["passages"]) < len(set(answer["sources"])) + OTHER_PASSAGES:
                answer["passages"].append(text)
                answer["sources"].append(source)
            if step == OTHER_PASSAGES + 2:
                break
    return built


def answers_of_run(results: Path, run_id: str) -> list[dict]:
    """The written answers of a run. That code let them pass does not prove them good: a clean
    answer that the judge fails may be a real mistake of the writer. Read the missed ones."""
    if not (results / "runs" / run_id / "row.json").exists():
        raise ValueError(f"run {run_id} is not finished; resume it first")
    answers = [a for a in to_judge(results, run_id) if a.get("sources")]
    if not answers:
        raise ValueError(f"run {run_id} has no written answers with sources; runs from before ADR-0032 have none")
    return answers


# ---- tasks out, grades in ----


def plant(answers: Sequence[dict], seed: int, *, per_kind: int = MIN_PLANTED, clean: int = MIN_CLEAN
          ) -> list[list[dict]]:
    """Stretches of samples {kind, answer, change}. Copies of one answer are always in different
    stretches, because an agent that sees two of them side by side sees what was changed."""
    dice = random.Random(seed)
    stretches: list[list[dict]] = [[] for _ in range(len(KINDS) + 1)]
    place = {a["id"]: i for i, a in enumerate(dice.sample(list(answers), len(answers)))}

    def put(number: int, kind: str, original: str, answer: dict, change: str) -> None:
        stretches[(place[original] + number) % len(stretches)].append(
            {"kind": kind, "from": original, "answer": answer, "change": change})

    for answer in dice.sample(list(answers), min(clean, len(answers))):
        put(0, "clean", answer["id"], answer, "")
    for number, (kind, mistake) in enumerate(KINDS.items(), start=1):
        done = 0
        for answer in dice.sample(list(answers), len(answers)):
            if done == per_kind:
                break
            if changed := mistake(answer, answers, dice):
                put(number, kind, answer["id"], *changed)
                done += 1
    for stretch in stretches:
        dice.shuffle(stretch)
    return stretches


def counts(stretches: Sequence[Sequence[dict]]) -> Counter:
    return Counter(sample["kind"] for stretch in stretches for sample in stretch)


def prepare(stretches: Sequence[Sequence[dict]], source: str, seed: int) -> Handover:
    """The same brief and rubric as real grading. That the tasks are a test is said nowhere."""
    dice, tasks, parts = random.SystemRandom(), {}, []
    for stretch in stretches:
        part = []
        for sample in stretch:
            task_id = f"T-{dice.getrandbits(32):08x}"
            tasks[task_id] = {k: sample[k] for k in ("kind", "from", "change")}
            part.append(Task(task_id, task_text(sample["answer"])))
        parts.append(part)
    if len(tasks) != sum(map(len, stretches)):
        raise ValueError("two tasks drew the same id; run the command again")
    return Handover("judge_agent", rubric(), handover.split(parts), {
        "kind": KIND, "version": rubric_version("claude-code:any"), "source": source, "seed": seed,
        "tasks": tasks})


def take(results: Path, handover_id: str, judge: str) -> tuple[JudgeTest | None, dict[str, str]]:
    """(the result, problems). There is a result only when every task has a usable grade, so a
    judge cannot leave out the hard ones. A handover counts once."""
    handover.check_agent(judge)
    key = handover.read_key(results / "runs", handover_id, KIND)
    handover.check_version(key, rubric_version(judge))
    if before := [t for t in read_tests(results) if t.handover == handover_id]:
        if before[0].judge != judge:
            raise ValueError(f"handover {handover_id} was already taken in as {before[0].judge}")
        return before[0], {}
    grades, problems = handover.read_replies(
        results / "runs", handover_id, key,
        lambda _, reply: parse_judgement(reply, judge, key["version"], judge))
    if set(grades) != set(key["tasks"]):
        return None, problems
    planted, found, missed = Counter(), Counter(), []
    clean_failed = 0
    for task, sample in key["tasks"].items():
        kind, grade = sample["kind"], grades[task]
        wrong = fails_clean(grade) if kind == "clean" else not caught(kind, grade)
        if kind == "clean":
            clean_failed += wrong
        else:
            planted[kind] += 1
            found[kind] += not wrong
        if wrong:
            missed.append({"task": task, **sample, "comment": grade.comment})
    test = JudgeTest(judge, key["version"], today(), handover_id, key["source"], key["seed"], tuple(KINDS),
                     dict(planted), dict(found), sum(s["kind"] == "clean" for s in key["tasks"].values()),
                     clean_failed, tuple(missed))
    add_test(results, test)
    return test, problems


# ---- the command ----


def _print_result(test: JudgeTest) -> int:
    print(f"{test.judge} with {test.rubric}: {'TESTED' if not test.shortfalls else 'NOT PASSED'}")
    for kind in test.kinds:
        print(f"  {kind}: caught {test.caught.get(kind, 0)} of {test.planted.get(kind, 0)}")
    print(f"  clean answers failed: {test.clean_failed} of {test.clean}")
    found, all_planted = sum(test.caught.values()), sum(test.planted.values())
    if all_planted:
        print(f"  {found} of {all_planted} caught in all: with 95% confidence the judge finds at least"
              f" {at_least(found, all_planted):.0%} of such mistakes")
    for shortfall in test.shortfalls:
        print(f"  not enough: {shortfall}")
    for miss in test.missed:
        print(f"  missed: {miss['kind']} ({miss['from']}): {miss['change'] or 'a clean answer that it failed'}")
    return 1 if test.shortfalls else 0


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.db import connect_ro
    from us_rag.settings import load_settings

    parser = argparse.ArgumentParser(description="Test the judge with planted mistakes")
    job = parser.add_mutually_exclusive_group(required=True)
    job.add_argument("--keys", metavar="SET", help="good answers from the answer keys of a set")
    job.add_argument("--run", metavar="RUN_ID", help="good answers from a finished full run")
    job.add_argument("--take", metavar="HANDOVER", help="take the grades in and say how the judge did")
    parser.add_argument("--judge", help="with --take: claude-code:<model id>")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--dry-run", action="store_true", help="only say how many tasks there would be")
    args = parser.parse_args(argv)
    results = load_settings().eval_dir
    try:
        if args.take:
            if not args.judge:
                raise ValueError("name the judge: JUDGE=claude-code:<model id>")
            test, problems = take(results, args.take, args.judge)
            for place, why in problems.items():
                print(f"  not taken in: {place}: {why}")
            if test is None:
                print("Let the agent complete or correct the replies, then run the same command again.")
                return 3
            return _print_result(test)
        if args.keys:
            with connect_ro(autocommit=True) as conn:
                answers, source = answers_from_keys(conn, args.keys, golden_folder()), f"keys of {args.keys}"
        else:
            answers, source = answers_of_run(results, args.run), f"run {args.run}"
        stretches = plant(answers, args.seed)
        have = counts(stretches)
        print(f"{len(answers)} good answers; tasks: " + ", ".join(f"{k} {have[k]}" for k in ("clean", *KINDS)))
        short = [k for k in KINDS if have[k] < MIN_PLANTED] + (["clean"] if have["clean"] < MIN_CLEAN else [])
        if short:
            raise ValueError(f"too few answers fit for {', '.join(short)}: at least {MIN_PLANTED} of each kind and"
                             f" {MIN_CLEAN} clean ones are needed")
        if args.dry_run:
            return 0
        saved = prepare(stretches, source, args.seed).save(results / "runs")
        second_agent.print_files(saved, "Give each file to a fresh Claude Code agent of the model that will judge."
                                        " Do not tell it that this is a test:")
        print(f"Then: make judge-test-take HANDOVER={saved.id} JUDGE=claude-code:<model id>")
        return 0
    except ValueError as error:
        print(f"Error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
