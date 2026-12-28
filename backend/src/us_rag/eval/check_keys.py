"""Checks 1 and 2 of an answer key: by code, and by a second agent (ADR-0032).

    python -m us_rag.eval.check_keys --states             how far every set has been checked
    python -m us_rag.eval.check_keys --source SET         check 1, by code; calls no model
    python -m us_rag.eval.check_keys --tasks SET          check 2: write the tasks for the agent
    python -m us_rag.eval.check_keys --take ID --checker claude-code:<model> --writer claude-code:<model>

What code can check depends on the kind of key:

    quote       it stands word for word in the section it names, public on the as-of date
    figure      it is a stored fact of that company, tag and period end, visible on the as-of date
    calculated  code does the calculation again, and every figure in it is a visible fact
    companies   a quote of the key names each of them, or comes from its own filing
    outcome, lane   only that the label exists and fits the rest of the key. Whether it is the
                right label is a matter of meaning: the second agent decides that
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal, DecimalException
from pathlib import Path
from types import SimpleNamespace

import psycopg
from psycopg.rows import dict_row

from us_rag.eval import second_agent
from us_rag.eval.filing_text import Shown, filing, show_figure, show_quote
from us_rag.eval.key_state import CHECKS, Check, KeyState, record, today
from us_rag.eval.lookahead import to_cutoff
from us_rag.eval.question_sets import (
    QUESTION_SETS,
    EvalQuestion,
    ExpectedNumber,
    check_quotes,
    golden_folder,
    load_question_set,
    main_entries,
    question_set_sha256,
    set_state,
    written_by,
)
from us_rag.eval.scoring import contains_normalized, normalized
from us_rag.eval.second_agent import Item
from us_rag.graph.names import spellings
from us_rag.query.router import ROUTES, scan_entities
from us_rag.query.stages.search import any_words_leg
from us_rag.query.stages.types import SearchQuery
from us_rag.store.asof import AsOfContext

BY_CODE = "code (eval/check_keys.py)"
WHAT = "Each task is one test question with its answer key and passages of the filings."
_WORDS_BEFORE = re.compile(r"^[^\d(\-]*")  # "Apple 133050000000 / ...": the name is for people
_OPERATIONS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
               ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b}


@dataclass(frozen=True)
class KeyView:
    """One key with everything a checker needs to judge it: an agent, or the owner."""

    question: EvalQuestion
    problems: tuple[str, ...] = ()   # what code found wrong
    key: tuple[str, ...] = ()        # the key, one line for each part
    shown: tuple[Shown, ...] = ()    # passages of the filings
    around: tuple[str, ...] = field(default=())  # for a key without a passage: what was public
    near: tuple[str, ...] = field(default=())    # and the passages nearest to the question

    @property
    def only_label(self) -> bool:
        return not _holds_a_key(self.question)


# ---- check 1: pure parts ----


def _holds_a_key(q: EvalQuestion) -> bool:
    return bool(q.quotes or q.numbers or q.entities)


def label_problems(q: EvalQuestion) -> list[str]:
    """What code can say about an outcome and a lane without understanding the question."""
    problems = []
    if q.expected_status == "answered" and not _holds_a_key(q):
        problems.append("the question should be answered, but the key holds no quote, figure or company")
    if q.expected_status != "answered" and _holds_a_key(q):
        problems.append(f"the outcome is {q.expected_status}, but the key holds an answer")
    if q.route is not None:
        if q.route not in ROUTES - {"hybrid"}:
            problems.append(f"there is no lane {q.route!r}")
        if (q.route == "clarify") != (q.expected_status == "clarify"):
            problems.append(f"the lane {q.route} does not fit the outcome {q.expected_status}")
    return problems


def section_problems(q: EvalQuestion) -> list[str]:
    """Search is scored by section, so each right section has to show why it is right."""
    quoted = {(k.accession, k.section) for k in q.quotes}
    return [f"no quote of the key comes from the right section {accession}, {section}"
            for accession, section in q.sections if (accession, section) not in quoted]


def entity_problems(q: EvalQuestion, filers: Sequence[str] = ()) -> list[str]:
    """`filers`: the companies whose filings are quoted. "We compete with Costco" names the
    speaker too, by being in its filing."""
    quotes = [normalized(text) for text in (*(k.quote for k in q.quotes), *filers)]
    return [f"no quote names {name}" for name in q.entities
            if not any(contains_normalized(text, normalized(s)) for text in quotes for s in spellings(name))]


def calculate(expression: str) -> tuple[Decimal, list[Decimal]]:
    """(the result, the figures that went in). Only + - * / and brackets."""
    figures: list[Decimal] = []

    def value(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            figures.append(Decimal(str(node.value)))
            return figures[-1]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -value(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATIONS:
            return _OPERATIONS[type(node.op)](value(node.left), value(node.right))
        raise ValueError(f"not a plain calculation: {expression!r}")

    try:
        return value(ast.parse(expression.strip(), mode="eval").body), figures
    except (SyntaxError, DecimalException) as error:
        raise ValueError(f"cannot be calculated: {expression!r} ({type(error).__name__})") from None


def calculations(text: str) -> list[str]:
    """The `from` line of a key: "Apple 1 / 2 = 0.5; Microsoft 3 / 4 = 0.75" -> two expressions."""
    return [_WORDS_BEFORE.sub("", part.partition("=")[0].strip()) for part in text.split(";") if part.strip()]


def calculation_problems(numbers: Sequence[ExpectedNumber], text: str) -> tuple[list[str], list[Decimal]]:
    """(problems, the figures that went in). The results must be the key's numbers, in order."""
    expressions = calculations(text)
    if len(expressions) != len(numbers):
        return [f"{len(expressions)} calculations for {len(numbers)} figures"], []
    problems, inputs = [], []
    for number, expression in zip(numbers, expressions):
        try:
            result, figures = calculate(expression)
        except ValueError as error:
            problems.append(str(error))
            continue
        inputs += figures
        wanted = Decimal(number.value)
        result = result.quantize(wanted)
        if result != wanted and not (number.either_sign and result == -wanted):
            problems.append(f"{expression} gives {result}, not {wanted}")
    return problems, list(dict.fromkeys(inputs))


# ---- check 1: against the database ----


def _company(conn: psycopg.Connection, ticker: str) -> int | None:
    row = conn.execute("SELECT company_id FROM tickers WHERE ticker = %s", (ticker,)).fetchone()
    return row[0] if row else None


def _whole_company(facts: Sequence[dict], unit: str) -> list[dict]:
    return [f for f in facts if f["axis"] is None and f["unit"] == unit]


def stored_figure(conn: psycopg.Connection, q: EvalQuestion, entry: dict) -> tuple[list[str], list[dict]]:
    """(problems, the fact) for a key that names one tagged figure."""
    source, number = entry["provenance"], q.numbers[0]
    company = _company(conn, entry.get("company", ""))
    if company is None:
        return [f"there is no company {entry.get('company')!r}"], []
    what = f"{source['concept']} of {entry['company']} for the period to {source['period_end']}"
    facts = _whole_company(AsOfContext(conn, to_cutoff(q.as_of)).facts(
        company_id=company, concept=source["concept"], period_end=source["period_end"]), number.unit)
    if not facts:
        return [f"no fact is stored and public on {q.as_of}: {what}"], []
    equal = [f for f in facts if f["value"] == Decimal(number.value)]
    if not equal:
        held = ", ".join(sorted({f"{f['value']:,f}" for f in facts}))
        return [f"the stored figure is {held}, not {Decimal(number.value):,f}: {what}"], []
    right = [f for f in equal if f["accession"] == source["accession"]]
    if not right:
        return [f"the figure is stored from {equal[0]['accession']}, not from {source['accession']}"], []
    return [], right[:1]


def stored_inputs(conn: psycopg.Connection, q: EvalQuestion, figures: Sequence[Decimal]
                  ) -> tuple[list[str], list[dict]]:
    """(problems, facts) for the figures that went into a calculation: each one has to be a
    visible fact of a company that the question names."""
    view = AsOfContext(conn, to_cutoff(q.as_of))
    held = [f for ticker in scan_entities(conn, q.question)
            for f in _whole_company(view.facts(company_id=_company(conn, ticker)), "USD")]
    problems, used = [], []
    for figure in figures:
        # one figure can stand under several tags; the oldest filing that states it is shown
        equal = sorted((f for f in held if f["value"] == figure), key=lambda f: (f["knowledge_time"], f["fact_id"]))
        if equal:
            used.append(equal[0])
        else:
            problems.append(f"{figure:,f} is no visible fact of a company in the question")
    return problems, used


def look_at_keys(conn: psycopg.Connection, name: str, folder: Path, *, passages: bool = True) -> list[KeyView]:
    """Check 1 of every key of the set, and, with `passages`, what a reader has to see."""
    questions, entries = load_question_set(name, folder), main_entries(name, folder)
    missing = {}
    for check in check_quotes(conn, questions):
        if not check.found:
            missing.setdefault(check.question_id, []).append(
                f"{check.problem}: {check.quote.accession}, {check.quote.section}: {check.quote.quote[:80]!r}")
    return [_look(conn, q, entries[q.id], missing.get(q.id, []), passages) for q in questions]


def _look(conn: psycopg.Connection, q: EvalQuestion, entry: dict, problems: list[str], passages: bool) -> KeyView:
    sources = [filing(conn, k.accession) for k in q.quotes] if q.entities else []
    problems = [*problems, *label_problems(q), *section_problems(q),
                *entity_problems(q, [s.company for s in sources if s])]
    facts: list[dict] = []
    if q.numbers and entry.get("provenance"):
        found, facts = stored_figure(conn, q, entry)
        problems += found
    elif q.numbers and entry.get("from"):
        found, figures = calculation_problems(q.numbers, entry["from"])
        missing, facts = stored_inputs(conn, q, figures)
        problems += found + missing
    elif q.numbers:
        problems.append("the key does not say where its figure comes from")
    if problems or not passages:
        return KeyView(q, tuple(problems))
    shown = [show_quote(conn, filing(conn, k.accession), k.section, k.quote) for k in q.quotes]
    for fact in facts:
        shown += _show_fact(conn, fact)
    return KeyView(q, (), tuple(_key_lines(conn, q, entry, facts)), tuple(shown),
                   () if _holds_a_key(q) else tuple(_what_was_public(conn, q)),
                   () if _holds_a_key(q) else tuple(_nearest_passages(conn, q)))


# ---- what a reader is shown ----


def _show_fact(conn: psycopg.Connection, fact: dict) -> list[Shown]:
    source = filing(conn, fact["accession"])
    return show_figure(source, fact["value"], fact["unit"], "a place that prints the figure"
                       f" {fact['value']:,f}") or [
        Shown(f"{source.company}, form {source.form}, filing {source.accession}",
              "(the stored copy of this filing does not print the figure in a known form)", "", source.url)]


def _key_lines(conn: psycopg.Connection, q: EvalQuestion, entry: dict, facts: Sequence[dict]) -> list[str]:
    lines = [f"Outcome: {q.expected_status}"]
    if q.route:
        lines.append(f"Lane: {q.route}" + (f" (or {q.route_without_agent}, while the agent is switched off)"
                                           if q.route_without_agent else ""))
    lines += [f"Figure: {Decimal(n.value):,f} {n.unit}" + (" (or the same with the other sign)" if n.either_sign else "")
              for n in q.numbers]
    if entry.get("from"):
        lines.append(f"Calculated by code from stored facts: {entry['from']}")
    lines += [f"Stored fact: {_fact_line(conn, f)}" for f in facts]
    if q.entities:
        lines.append(f"Companies: {', '.join(q.entities)}")
    lines += [f"Quote: \"{k.quote}\" ({k.accession}, {k.section})" for k in q.quotes]
    return lines


def _fact_line(conn: psycopg.Connection, fact: dict) -> str:
    """The period's name comes from the company's calendar, never from a formula (U8)."""
    label = conn.execute(
        "SELECT fiscal_period, fiscal_year FROM fiscal_calendars WHERE company_id = %s"
        " AND period_end = %s AND (%s::date IS NULL OR period_start = %s)"
        " ORDER BY fiscal_period = 'FY' DESC LIMIT 1",
        (fact["company_id"], fact["period_end"], fact["period_start"], fact["period_start"])).fetchone()
    period = (f"{fact['period_start']} to {fact['period_end']}" if fact["period_start"]
              else f"on {fact['period_end']}")
    name = f", in the company's calendar {label[0]} {label[1]}" if label else ""
    return (f"{fact['concept']} = {fact['value']:,f} {fact['unit']}, {period}{name},"
            f" filing {fact['accession']}, public since {fact['knowledge_time']:%Y-%m-%d}")


def _what_was_public(conn: psycopg.Connection, q: EvalQuestion) -> list[str]:
    """For a question that should be declined there is no passage to show. The reader gets what
    the system held of the named companies around that date, and its own notes on their figures."""
    tickers = scan_entities(conn, q.question)
    if not tickers:
        return ["The question names none of the ten companies whose filings the system holds."]
    lines = []
    cutoff = to_cutoff(q.as_of)
    for ticker in tickers:
        company = _company(conn, ticker)
        with conn.cursor(row_factory=dict_row) as cur:
            # On purpose also filings after the date: that is often why the question is declined.
            rows = cur.execute(
                "SELECT form, acceptance_datetime AS public, accession FROM documents"
                " WHERE company_id = %s AND corpus ORDER BY acceptance_datetime", (company,)).fetchall()
            before = [r for r in rows if r["public"] <= cutoff][-6:]
            after = [r for r in rows if r["public"] > cutoff][:3]
            years = cur.execute(
                "SELECT fiscal_year, period_end FROM fiscal_calendars WHERE company_id = %s"
                " AND fiscal_period = 'FY' ORDER BY fiscal_year", (company,)).fetchall()
            notes = cur.execute(
                "SELECT metric_key, provenance FROM metric_mappings WHERE company_id = %s"
                " AND NOT comparable ORDER BY metric_key", (company,)).fetchall()
        lines += [f"{ticker}: fiscal {y['fiscal_year']} ended on {y['period_end']}" for y in years]
        lines += [f"{ticker}: public on the as-of date: {r['form']} of {r['public']:%Y-%m-%d}" for r in before]
        lines += [f"{ticker}: NOT public yet: {r['form']} of {r['public']:%Y-%m-%d}" for r in after]
        lines += [f"{ticker}: the system's note on {n['metric_key']}: {n['provenance']}" for n in notes]
    return lines


def _nearest_passages(conn: psycopg.Connection, q: EvalQuestion, count: int = 3) -> list[str]:
    """The passages that share the most words with a question that should be declined, public on
    its date and of the companies it names. If one of them answers it, the key is wrong."""
    companies = [_company(conn, ticker) for ticker in scan_entities(conn, q.question)]
    if not companies:
        return []
    ctx = SimpleNamespace(conn=conn, as_of=to_cutoff(q.as_of), company_ids=companies,
                          configuration=SimpleNamespace(leg_k=count))
    query = SearchQuery(q.question, company_ids=companies)
    shown = []
    for chunk in any_words_leg(ctx, SimpleNamespace(table_name="chunks"), query, None):
        accession, section, text = conn.execute(
            "SELECT accession, section, text FROM chunks WHERE chunk_id = %s", (chunk,)).fetchone()
        source = filing(conn, accession)
        shown.append(f"A passage near the question, from {source.company}, form {source.form}, filing"
                     f" {accession}, public since {source.public}, {section}:\n{' '.join(text.split())}")
    return shown


def task_text(view: KeyView) -> str:
    q = view.question
    shown = [f"[{i}] {s.title}\n{s.text}" for i, s in enumerate(view.shown, start=1)] or [*view.around, *view.near]
    return (f"Question: {q.question}\nAs-of date: {q.as_of} (only what was public by then may be used)\n\n"
            "<key>\n" + "\n".join(view.key) + "\n</key>\n\n<passages>\n" + "\n\n".join(shown) + "\n</passages>")


# ---- recording ----


def check_source(conn: psycopg.Connection, name: str, folder: Path) -> tuple[Check, list[KeyView]]:
    views = look_at_keys(conn, name, folder, passages=False)
    return Check(today(), BY_CODE, len(views),
                 {v.question.id: "; ".join(v.problems) for v in views if v.problems},
                 only_labels=tuple(v.question.id for v in views if v.only_label)), views


def agent_items(conn: psycopg.Connection, name: str, folder: Path) -> list[Item]:
    now = set_state(name, folder)
    if "source" not in now.checks or not now.checks["source"].passed:
        raise ValueError(f"{name}: check 1 has to pass first: make keys-source SET={name}")
    return [Item(v.question.id, task_text(v)) for v in look_at_keys(conn, name, folder)]


def settle(folder: Path, name: str, sha256: str, verdicts: dict[str, dict]) -> KeyState:
    """Every key has a verdict: check 2 of the set is done, whether it passed or not."""
    lines = verdicts.values()
    return record(folder, name, sha256, "agent", Check(
        today(), ", ".join(sorted({line["by"] for line in lines})), len(verdicts),
        {i: f"{line['verdict']}: {line['reason']}" for i, line in verdicts.items() if line["verdict"] != "agrees"},
        writer=", ".join(sorted({line["writer"] for line in lines}))))


def take(runs: Path, folder: Path, handover_id: str, checker: str, writer: str | None
         ) -> tuple[second_agent.Taken, KeyState]:
    key = second_agent.read_task(runs, handover_id)
    if "set" not in key:
        raise ValueError(f"handover {handover_id} holds no answer keys; use make records-take")
    name = key["set"]
    if key["sha256"] != question_set_sha256(name, folder):
        raise ValueError(f"{name} has changed since the tasks were written; start again with"
                         f" make keys-source SET={name}")
    taken = second_agent.take(runs, handover_id, checker, writer)
    if taken.open:
        return taken, set_state(name, folder)
    return taken, settle(folder, name, key["sha256"], taken.verdicts)


# ---- the command ----


def print_state(name: str, state: KeyState) -> None:
    print(f"{name}: {state.state}")
    for check in CHECKS:
        if done := state.checks.get(check):
            by = f"{done.by}, written by {done.writer}" if done.writer else done.by
            print(f"  {check}: {done.checked - len(done.failed_keys)} of {done.checked} passed on {done.on}, by {by}")
            for key, why in done.failed_keys.items():
                print(f"    {key}: {why}")


def _main_source(conn: psycopg.Connection, name: str, folder: Path, dry_run: bool) -> int:
    check, _ = check_source(conn, name, folder)
    state = KeyState("", {"source": check}) if dry_run else record(
        folder, name, question_set_sha256(name, folder), "source", check)
    print_state(name, state)
    if check.only_labels:
        print(f"  Code can only compare labels with each other for {', '.join(check.only_labels)};"
              " the second agent has to judge them.")
    print("Nothing was recorded (dry run)." if dry_run else
          f"Next: make keys-tasks SET={name}" if check.passed else "Repair the keys named above, then run this again.")
    return 0 if check.passed else 1


def _main_tasks(conn: psycopg.Connection, name: str, folder: Path, runs: Path, dry_run: bool) -> int:
    sha256, items = question_set_sha256(name, folder), agent_items(conn, name, folder)
    done = second_agent.saved_verdicts(runs, name)
    verdicts = {i.id: done.get((i.id, second_agent.fingerprint(i))) for i in items}
    if all(verdicts.values()):  # after a repair that only took questions out, for example
        print("Every key as it is now has a verdict already.")
        if not dry_run:
            print_state(name, settle(folder, name, sha256, verdicts))
        return 0
    writer = written_by(name, folder)
    work = second_agent.prepare(runs, name, WHAT, items, {"set": name, "sha256": sha256, "writer": writer})
    print(f"{work.count} of {len(items)} keys have no verdict yet; {len(work.parts)} files.")
    if dry_run:
        return 0
    saved = work.save(runs)
    second_agent.print_saved(saved, f"make keys-take HANDOVER={saved.id} CHECKER=claude-code:<model id>"
                             + ("" if writer else " WRITER=claude-code:<model id>"))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.db import connect_ro
    from us_rag.settings import load_settings

    parser = argparse.ArgumentParser(description="Check the answer keys of a question set")
    job = parser.add_mutually_exclusive_group(required=True)
    job.add_argument("--states", action="store_true", help="how far every set has been checked")
    job.add_argument("--source", metavar="SET", help="check 1: code against the filings and facts")
    job.add_argument("--tasks", metavar="SET", help="check 2: write tasks for a second agent")
    job.add_argument("--take", metavar="HANDOVER", help="check 2: take the agent's verdicts in")
    parser.add_argument("--checker", help="with --take: claude-code:<model id> of the checking agent")
    parser.add_argument("--writer", help="with --take: claude-code:<model id> that wrote the keys;"
                                         " claude-code:unknown if nobody recorded it")
    parser.add_argument("--dry-run", action="store_true", help="say what would happen, write nothing")
    args = parser.parse_args(argv)
    folder, runs = golden_folder(), load_settings().eval_dir / "runs"
    try:
        if args.states:
            for name in QUESTION_SETS:
                try:
                    print_state(name, set_state(name, folder))
                except ValueError as error:
                    print(f"{name}: {error}")
            return 0
        if args.take:
            if not args.checker:
                raise ValueError("name the checking agent: CHECKER=claude-code:<model id>")
            taken, state = take(runs, folder, args.take, args.checker, args.writer)
            code = second_agent.print_taken(taken)
            if code != 3:
                print_state(taken.key["set"], state)
                print(f"Next: make spot-sheet SET={taken.key['set']}" if code == 0 else
                      "Reword, requote or drop the keys named above, then start again with"
                      f" make keys-source SET={taken.key['set']}. Verdicts on unchanged keys are kept.")
            return code
        with connect_ro(autocommit=True) as conn:
            if args.source:
                return _main_source(conn, args.source, folder, args.dry_run)
            return _main_tasks(conn, args.tasks, folder, runs, args.dry_run)
    except ValueError as error:
        print(f"Error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
