"""Figures that a gate used to leave to a person: code and a second agent check them (ADR-0032).

    python -m us_rag.eval.check_records --tasks releases [--dry-run]
    python -m us_rag.eval.check_records --take ID --checker claude-code:<model id>

    releases      figures that a model copied out of press releases (ingest/headline.py)
    facts         20 stored facts, two for each company, against the filing (gate 2, check 2)
    restatement   the replaced revenue figure of Johnson & Johnson (gate 2, check 9)

Code goes first. A record that code refuses gets no task. The verdicts are kept in
golden/record_checks.yaml, each with the very claim that was checked: a figure that has changed
since counts as unchecked. The gates and the insert command ask `problem()`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import psycopg
import yaml

from us_rag.env import repo_root
from us_rag.eval import second_agent
from us_rag.eval.filing_text import Shown, filing, show_figure
from us_rag.eval.question_sets import golden_folder
from us_rag.eval.scoring import contains_normalized, contains_quote, normalized
from us_rag.eval.second_agent import Item
from us_rag.ingest import headline
from us_rag.store.asof import AsOfContext
from us_rag.units import UnitError

FILE = "record_checks.yaml"
WHAT = ("Each task is one figure that a database holds, with the place in the company's filing that it"
        " should come from. The question is only whether the filing shows this figure for this company,"
        " under this heading and for this period. The parts of this brief on quotes, outcomes and lanes"
        " do not apply.")
XBRL = "the company's own XBRL data, loaded by code"
_HEADER = """\
# Figures checked by code and by a second agent (ADR-0032). Written by `make records-take`; do not
# edit it. `claim` is what was checked: a figure that has changed since counts as unchecked.
"""
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_AROUND = 1500  # characters of a press release before and after the quote


@dataclass(frozen=True)
class Record:
    id: str
    claim: dict[str, str]
    problem: str = ""        # found by code
    text: str = ""           # for the agent


# ---- what each kind holds ----


def release_claim(row: Mapping) -> tuple[str, dict[str, str]]:
    names = ("ticker", "concept", "unit", "period_start", "period_end", "value", "value_text", "quote")
    return f"{row['accession']}/{row['concept']}", {n: str(row[n]) for n in names}


def release_problem(row: Mapping, text: str) -> str:
    """What a model copied must stand in the release word for word, and code must read the same
    amount from it."""
    if not row["quote"].strip() or not contains_quote(text, row["quote"]):
        return "the quote is not in the press release"
    number = _NUMBER.search(row["value_text"])
    if number is None or not contains_normalized(normalized(row["quote"]), number.group()):
        return f"the quote does not hold the figure {row['value_text']!r}"
    try:
        if headline.normalize_value(row["metric"], row["value_text"]) != Decimal(row["value"]):
            return f"{row['value_text']!r} is not {row['value']}"
    except UnitError as error:
        return str(error)
    return ""


def releases(conn: psycopg.Connection | None) -> list[Record]:
    """Rows without a value make no claim: the model found none, or code could not read it."""
    records = []
    for row in headline.load_staged():
        if "error" in row or "value" not in row:
            continue
        name, claim = release_claim(row)
        text = headline.release_text(row["exhibit_path"])
        records.append(Record(name, claim, release_problem(row, text), _release_task(row, text)))
    return records


def _release_task(row: Mapping, text: str) -> str:
    # the quote can differ from the text in spacing, so its first words find the place
    flat = " ".join(text.split())
    at = max(0, flat.find(" ".join(row["quote"].split())))
    return (f"Company: {row['ticker']}\nPress release: {row['accession']}\n\n<key>\n"
            f"{row['metric']} of the quarter {row['period_start']} to {row['period_end']} ({row['fiscal']}): "
            f"{Decimal(row['value']):,f} {row['unit']}, copied as {row['value_text']!r}\n"
            "It must be the figure of that quarter alone, as reported under US accounting rules (GAAP), not"
            f" an adjusted one.\nQuote: \"{row['quote']}\"\n</key>\n\n<passages>\n[1] The beginning of the release\n"
            f"{flat[:_AROUND]}\n\n[2] Around the quote\n{flat[max(0, at - _AROUND):at + _AROUND]}\n</passages>")


def facts(conn: psycopg.Connection) -> list[Record]:
    slots = json.loads((repo_root() / "fixtures/spot_checks.template.json").read_text())["facts"]
    return [_fact(conn, slot) for slot in slots]


def fact_id(slot: Mapping) -> str:
    return f"{slot['ticker']}/{slot['concept']}/{slot['period_end']}"


def fact_claim(conn: psycopg.Connection, slot: Mapping) -> dict[str, str]:
    """The slot with the value that the database holds from that filing; empty if there is none."""
    company = conn.execute("SELECT company_id FROM tickers WHERE ticker = %s", (slot["ticker"],)).fetchone()
    rows = AsOfContext(conn, datetime.now(timezone.utc)).facts(
        company_id=company[0], concept=slot["concept"], period_end=slot["period_end"]) if company else []
    values = {r["value"] for r in rows if r["axis"] is None and r["unit"] == slot["unit"]
              and r["accession"] == slot["source_accession"]
              and str(r["period_start"]) == str(slot.get("period_start"))}
    if len(values) != 1:
        return {}
    return {"ticker": slot["ticker"], "concept": slot["concept"], "unit": slot["unit"],
            "period_start": str(slot.get("period_start")), "period_end": slot["period_end"],
            "accession": slot["source_accession"], "value": f"{values.pop():f}"}


def _fact(conn: psycopg.Connection, slot: Mapping) -> Record:
    name, claim = fact_id(slot), fact_claim(conn, slot)
    if not claim:
        return Record(name, claim, "the database does not hold exactly one such fact from this filing")
    shown = show_figure(filing(conn, claim["accession"]), Decimal(claim["value"]), claim["unit"], "the figure")
    return Record(name, claim, "" if shown else "the stored filing does not print this figure",
                  _figure_task(claim["ticker"], [f"{claim['concept']} for {claim['period_start']} to"
                                                 f" {claim['period_end']}: {Decimal(claim['value']):,f}"
                                                 f" {claim['unit']}"], shown))


def _figure_task(ticker: str, key: Sequence[str], shown: Sequence[Shown]) -> str:
    passages = "\n\n".join(f"[{i}] {s.title}\n{s.text}" for i, s in enumerate(shown, start=1))
    return (f"Company: {ticker}\n\n<key>\n" + "\n".join(key) + f"\n</key>\n\n<passages>\n{passages}\n</passages>")


def restatement_claim(case: Mapping) -> tuple[str, dict[str, str]]:
    return f"{case['ticker']}/{case['concept']}/{case['period_end']}", {
        "period_start": case["period_start"], "period_end": case["period_end"],
        "first": case["original"]["value"], "first_filing": case["original"]["accession"],
        "later": case["superseding"]["value"], "later_filing": case["superseding"]["accession"]}


def read_case() -> dict:
    return json.loads((repo_root() / "fixtures/supersession_confirmed.json").read_text())


def restatement(conn: psycopg.Connection) -> list[Record]:
    """Code finds the replaced fact and its replacement. The agent reads the later filing: the
    first one is from before the stored window, so its text is not here, and the task says so."""
    case = read_case()
    name, claim = restatement_claim(case)
    row = conn.execute(
        "SELECT f.value, f.accession, n.value, n.accession FROM facts f JOIN facts n ON n.fact_id = f.superseded_by"
        " JOIN tickers t ON t.company_id = f.company_id WHERE t.ticker = %s AND f.concept = %s"
        " AND f.period_start = %s AND f.period_end = %s AND f.accession = %s",
        (case["ticker"], case["concept"], case["period_start"], case["period_end"], claim["first_filing"])).fetchone()
    wanted = (Decimal(claim["first"]), claim["first_filing"], Decimal(claim["later"]), claim["later_filing"])
    if row is None or tuple(row) != wanted:
        return [Record(name, claim, f"the database holds {row}, not {wanted}")]
    shown = show_figure(filing(conn, claim["later_filing"]), wanted[2], "USD", "the later figure")
    key = [f"{case['concept']} for {case['period_start']} to {case['period_end']}: {wanted[2]:,f} USD in the later filing.",
           f"An earlier filing ({claim['first_filing']}) gave {wanted[0]:,f} USD for the same period, before a part of"
           " the business was separated. That filing is not stored here; code has compared its figure with the"
           " company's own data. Judge only the later figure."]
    return [Record(name, claim, "" if shown else "the stored filing does not print the later figure",
                   _figure_task(case["ticker"], key, shown))]


KINDS = {"releases": (releases, "the language model that read the press releases"), "facts": (facts, XBRL),
         "restatement": (restatement, XBRL)}


# ---- what has been checked ----


def read_checks(golden: Path) -> dict[str, dict[str, dict]]:
    path = golden / FILE
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}


def problem(golden: Path, kind: str, name: str, claim: Mapping[str, str]) -> str | None:
    """None: a second agent agreed with exactly this claim. Otherwise why it does not count."""
    entry = read_checks(golden).get(kind, {}).get(name)
    if entry is None or entry["claim"] != dict(claim):
        return "no second agent has checked it yet"
    return None if entry["verdict"] == "agrees" else f"the second agent {entry['verdict']}: {entry['reason']}"


def save(golden: Path, kind: str, claims: Mapping[str, dict], verdicts: Mapping[str, dict]) -> None:
    checks = read_checks(golden)
    checks.setdefault(kind, {}).update({name: {
        "claim": claims[name], **{k: line[k] for k in ("verdict", "reason", "by", "writer", "on")}}
        for name, line in verdicts.items()})
    (golden / FILE).write_text(_HEADER + yaml.safe_dump(checks, sort_keys=True, allow_unicode=True, width=100),
                               encoding="utf-8")


# ---- the command ----


def _main_tasks(kind: str, golden: Path, runs: Path, dry_run: bool) -> int:
    from us_rag.db import connect_ro

    read, writer = KINDS[kind]
    if kind == "releases":  # the press releases and the copied figures are files
        records = read(None)
    else:
        with connect_ro(autocommit=True) as conn:
            records = read(conn)
    refused = [r for r in records if r.problem]
    for r in refused:
        print(f"  refused by code: {r.id}: {r.problem}")
    good = {r.id: r for r in records if not r.problem}
    items = [Item(r.id, r.text) for r in good.values()]
    print(f"{kind}: code passed {len(good)} of {len(records)} figures.")
    if not good:
        return 1
    done = second_agent.saved_verdicts(runs, kind)
    verdicts = {i.id: done.get((i.id, second_agent.fingerprint(i))) for i in items}
    claims = {name: r.claim for name, r in good.items()}
    if all(verdicts.values()):
        print("Every figure as it is now has a verdict already.")
        if not dry_run:
            save(golden, kind, claims, verdicts)
        return 1 if refused else 0
    work = second_agent.prepare(runs, kind, WHAT, items, {"records": kind, "claims": claims, "writer": writer})
    print(f"{work.count} have no verdict yet; {len(work.parts)} files.")
    if not dry_run:
        saved = work.save(runs)
        second_agent.print_saved(saved, f"make records-take HANDOVER={saved.id} CHECKER=claude-code:<model id>")
    return 1 if refused else 0


def take(runs: Path, golden: Path, handover_id: str, checker: str) -> second_agent.Taken:
    if "records" not in second_agent.read_task(runs, handover_id):
        raise ValueError(f"handover {handover_id} holds answer keys; use make keys-take")
    taken = second_agent.take(runs, handover_id, checker, None)
    if not taken.open:
        save(golden, taken.key["records"], taken.key["claims"], taken.verdicts)
    return taken


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.settings import load_settings

    parser = argparse.ArgumentParser(description="Check stored figures with code and a second agent")
    job = parser.add_mutually_exclusive_group(required=True)
    job.add_argument("--tasks", choices=KINDS)
    job.add_argument("--take", metavar="HANDOVER")
    parser.add_argument("--checker", help="with --take: claude-code:<model id>")
    parser.add_argument("--dry-run", action="store_true", help="write nothing")
    args = parser.parse_args(argv)
    golden, runs = golden_folder(), load_settings().eval_dir / "runs"
    try:
        if args.tasks:
            return _main_tasks(args.tasks, golden, runs, args.dry_run)
        if not args.checker:
            raise ValueError("name the checking agent: CHECKER=claude-code:<model id>")
        return second_agent.print_taken(take(runs, golden, args.take, args.checker))
    except ValueError as error:
        print(f"Error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
