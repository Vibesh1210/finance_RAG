"""Check 3 of an answer key: the owner reads a random sample of about 25 (ADR-0032).

    python -m us_rag.eval.spot_check --sheet SET                       write the sheet and its PDF
    python -m us_rag.eval.spot_check --result SET --right 25           all of them looked right
    python -m us_rag.eval.spot_check --result SET --right 24 --wrong F12 [--note "..."]

The sample is drawn by code from the fingerprint of the set. So nobody chooses it, the result
command can draw it again to compare, and a repaired set gets a new sample by itself.
"""

from __future__ import annotations

import argparse
import math
import random
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import psycopg

from us_rag.env import repo_root
from us_rag.eval.check_keys import KeyView, look_at_keys, print_state
from us_rag.eval.filing_text import excerpt
from us_rag.eval.key_state import Check, KeyState, record, today
from us_rag.eval.halves import only_whole
from us_rag.eval.question_sets import golden_folder, load_question_set, question_set_sha256, set_state

SAMPLE = 25
SURE = 0.95
_SPECIAL = re.compile(r"([\\`*_\[\]<>|#~$])")


def draw(ids: Sequence[str], sha256: str) -> tuple[int, list[str]]:
    """(the seed, the ids in the order of the set). Every key has the same chance; a set of 25
    keys or fewer is read whole."""
    seed = int(sha256[:8], 16)
    picked = set(random.Random(seed).sample(sorted(ids), min(SAMPLE, len(ids))))
    return seed, [i for i in ids if i in picked]


def most_wrong(population: int, sample: int, wrong: int) -> int:
    """The largest number of wrong keys in the whole set that still fits the sample: with more,
    a sample would show so few in less than 5% of all draws (hypergeometric distribution)."""
    def chance(bad: int) -> float:  # of finding at most `wrong` when `bad` keys are wrong
        return sum(math.comb(bad, k) * math.comb(population - bad, sample - k)
                   for k in range(min(wrong, bad, sample) + 1)) / math.comb(population, sample)

    fits = wrong
    while fits < population and chance(fits + 1) > 1 - SURE:
        fits += 1
    return fits


def what_it_says(population: int, sample: int, wrong: int) -> str:
    if sample == population:
        return f"All {population} keys were read, so nothing is left to estimate."
    most = most_wrong(population, sample, wrong)
    return (f"{wrong} wrong of {sample} read: with 95% confidence at most {most} of the {population} keys"
            f" are wrong ({most / population:.0%}).")


# ---- the sheet ----


def sheet_path(results: Path, name: str, sha256: str) -> Path:
    return results / "spot_checks" / f"{name}_{sha256[:8]}.md"


def _plain(text: str) -> str:
    return _SPECIAL.sub(r"\\\1", " ".join(text.split()))


def _entry(number: int, view: KeyView) -> list[str]:
    q = view.question
    lines = [f"## {number}. {q.id}", "", f"**Question:** {_plain(q.question)}", "",
             f"**As of:** {q.as_of}", "", "**Key:**", "",
             *(f"- {_plain(line)}" for line in view.key), ""]
    seen = set()
    for shown in view.shown:
        if shown.mark in seen:  # one place for each quote or figure is enough for a person
            continue
        seen.add(shown.mark)
        lines += [f"> {_plain(excerpt(shown))}", "", f"[{_plain(shown.title)}]({shown.url})", ""]
    if view.around:
        lines += [f"- {_plain(line)}" for line in view.around] + [""]
    if view.near:  # long, and already read by the second agent
        lines += [f"The second agent read the {len(view.near)} passages nearest to the question. None answers it.", ""]
    return lines


def render_sheet(name: str, views: Sequence[KeyView], population: int, seed: int, sha256: str) -> str:
    lines = [
        f"This sheet holds {len(views)} of the {population} answer keys of `{name}`, drawn at random by code"
        f" (seed {seed}, set {sha256[:16]}). Code has checked every key against the filings, and a second agent"
        " has read every key beside its passage. Reading this sheet takes ten to fifteen minutes.", "",
        "For each key, ask three things:", "",
        "1. Does the key answer the question?",
        "2. Is it the right company and the right period?",
        "3. Would a real person ask this question?", "",
        "Each key has a link to the filing at sec.gov. Open it only if you doubt a key.", "",
        "Then say how many looked right and which ones did not, for example \"24 right, F12 is wrong\"."
        f" The command that records it: `make spot-result SET={name} RIGHT=24 WRONG=F12`", ""]
    for number, view in enumerate(views, start=1):
        lines += _entry(number, view)
    return "\n".join(lines).rstrip() + "\n"


def write_sheet(conn: psycopg.Connection, name: str, golden: Path, results: Path, *, dry_run: bool = False
                ) -> tuple[Path, int, int]:
    """(the file, keys on the sheet, keys in the set)"""
    only_whole(name)
    now = set_state(name, golden)
    if now.state not in ("agent_checked", "confirmed"):
        raise ValueError(f"{name} is {now.state}; checks 1 and 2 have to pass before the owner reads a sample")
    ids = [q.id for q in load_question_set(name, golden)]
    seed, picked = draw(ids, now.sha256)
    path = sheet_path(results, name, now.sha256)
    if not dry_run:
        views = [v for v in look_at_keys(conn, name, golden) if v.question.id in picked]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_sheet(name, views, len(ids), seed, now.sha256), encoding="utf-8")
    return path, len(picked), len(ids)


def build_pdf(sheet: Path, name: str) -> Path:
    pdf = sheet.with_suffix(".pdf")
    subprocess.run(
        ["uv", "run", "--script", str(repo_root() / "docs/tools/build_pdf.py"), "--out", str(pdf),
         "--title", f"Spot check: {name}", "--status", "For the owner",
         "--subtitle", "A random sample of answer keys, each with its question and its place in the filing.",
         str(sheet)], cwd=repo_root(), check=True)
    return pdf


# ---- the result ----


def record_result(name: str, golden: Path, results: Path, right: int, wrong: Sequence[str], note: str = "",
                  *, dry_run: bool = False) -> tuple[Check, KeyState]:
    """The owner's finding, as they report it. The numbers have to add up to the sheet."""
    only_whole(name)
    sha256 = question_set_sha256(name, golden)
    if not sheet_path(results, name, sha256).exists():
        raise ValueError(f"there is no sheet for {name} as it is now: make spot-sheet SET={name}")
    ids = [q.id for q in load_question_set(name, golden)]
    seed, picked = draw(ids, sha256)
    if strangers := sorted(set(wrong) - set(picked)):
        raise ValueError(f"not on the sheet: {', '.join(strangers)}")
    if right + len(set(wrong)) != len(picked):
        raise ValueError(f"the sheet holds {len(picked)} keys, but {right} right and {len(set(wrong))} wrong"
                         f" are {right + len(set(wrong))}")
    check = Check(today(), "the owner", len(picked), dict.fromkeys(sorted(set(wrong)), note or "looked wrong to the owner"),
                  sample_of=len(ids), seed=seed, sample=tuple(picked))
    return check, set_state(name, golden) if dry_run else record(golden, name, sha256, "owner", check)


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.db import connect_ro
    from us_rag.settings import load_settings

    parser = argparse.ArgumentParser(description="The owner's random sample of answer keys")
    job = parser.add_mutually_exclusive_group(required=True)
    job.add_argument("--sheet", metavar="SET", help="draw the sample and write the sheet")
    job.add_argument("--result", metavar="SET", help="record what the owner found")
    parser.add_argument("--right", type=int, help="with --result: how many keys looked right")
    parser.add_argument("--wrong", default="", help="with --result: ids of the wrong ones, F12,F20")
    parser.add_argument("--note", default="", help="with --result: what is wrong with them")
    parser.add_argument("--dry-run", action="store_true", help="write nothing")
    args = parser.parse_args(argv)
    golden, results = golden_folder(), load_settings().eval_dir
    try:
        if args.sheet:
            with connect_ro(autocommit=True) as conn:
                path, count, population = write_sheet(conn, args.sheet, golden, results, dry_run=args.dry_run)
            print(f"{count} of {population} keys, drawn at random: {path}")
            print("If none is wrong: " + what_it_says(population, count, 0))
            if not args.dry_run:
                print(f"PDF: {build_pdf(path, args.sheet)}")
                print(f"Then: make spot-result SET={args.sheet} RIGHT=<how many> [WRONG=<id>,<id>]")
            return 0
        if args.right is None:
            raise ValueError("say how many looked right: RIGHT=25")
        wrong = [i for i in re.split(r"[,\s]+", args.wrong) if i]
        check, state = record_result(args.result, golden, results, args.right, wrong, args.note, dry_run=args.dry_run)
        print(what_it_says(check.sample_of, check.checked, len(check.failed_keys)))
        print_state(args.result, state)
        if check.failed_keys:
            print(f"The set goes back. Repair or drop {', '.join(check.failed_keys)}, look for the same mistake in"
                  f" the other keys, then start again with make keys-source SET={args.result}. The next sheet is a"
                  " new sample.")
        return 1 if check.failed_keys else 0
    except ValueError as error:
        print(f"Error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
