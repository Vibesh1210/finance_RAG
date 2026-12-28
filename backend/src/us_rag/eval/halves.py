"""The two halves of a question set (EV1 step 1.3, ADR-0033).

    make questions-split SET=generated     draw the halves once and save golden/halves.yaml

Settings are chosen on the tuning half; the final half shows what is left of the gain. Half of a set
is asked for by name, `generated_tuning` or `generated_final`, wherever a set is evaluated, so each
half has its own rows, its own comparisons and its own table. Its answer keys are those of the whole
set, which is why the state of the keys and their fingerprint are the whole set's.

The split is drawn before the first result and never again: whoever draws twice can choose.
"""

from __future__ import annotations

import argparse
import random
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path

import yaml

HALVES_FILE = "halves.yaml"
HALVES = ("tuning", "final")

_HEADER = """\
# Which question belongs to the tuning half and which to the final half (ADR-0033).
# Written once by `make questions-split`, before the first result on the set. Do not edit it: moving a
# question after seeing scores would make the final half worthless as a test.
"""


def whole_set(name: str) -> tuple[str, str | None]:
    """("generated", "tuning") for `generated_tuning`; ("generated", None) for the whole set."""
    for half in HALVES:
        if name.endswith(f"_{half}"):
            return name.removesuffix(f"_{half}"), half
    return name, None


def only_whole(name: str) -> None:
    """Answer keys are checked for a whole set; a checked half would say nothing about the other."""
    if (whole := whole_set(name))[1]:
        raise ValueError(f"{name} is a half; keys are checked for the whole set: SET={whole[0]}")


def ids_of(folder: Path, name: str, half: str, ids: Sequence[str]) -> set[str]:
    """The questions of one half. A split that does not fit the set as it is now is an error."""
    saved = _read(folder).get(name)
    if saved is None:
        raise ValueError(f"{name} has not been split: make questions-split SET={name}")
    listed = [i for h in HALVES for i in saved[h]]
    if len(listed) != len(set(listed)) or set(listed) != set(ids):
        odd = sorted({i for i in listed if listed.count(i) > 1} | (set(listed) ^ set(ids)))
        raise ValueError(f"{HALVES_FILE} does not fit {name}; each question must be in one half: {odd}")
    return set(saved[half])


def draw(strata: Mapping[str, tuple], seed: int) -> dict[str, list[str]]:
    """`strata`: question id -> (company, kind). Within a company the questions lie sorted by kind,
    in random order inside a kind, and go to the two sides in turn. The side that starts changes from
    company to company, so odd numbers do not all fall on one side."""
    dice = random.Random(seed)
    companies: dict[object, list[str]] = defaultdict(list)
    for question in sorted(strata):
        companies[strata[question][0]].append(question)
    order = sorted(companies)
    dice.shuffle(order)
    drawn: dict[str, list[str]] = {half: [] for half in HALVES}
    for start, company in enumerate(order):
        questions = companies[company]
        dice.shuffle(questions)
        questions.sort(key=lambda i: strata[i][1])  # stable: random inside a kind
        for place, question in enumerate(questions):
            drawn[HALVES[(start + place) % 2]].append(question)
    return {half: sorted(ids) for half, ids in drawn.items()}


def save(folder: Path, name: str, drawn: Mapping[str, Sequence[str]], seed: int) -> Path:
    data = _read(folder)
    if name in data:
        raise ValueError(f"{name} has already been split; the halves are drawn once")
    data[name] = {"drawn_on": f"{datetime.now(timezone.utc):%Y-%m-%d}", "seed": seed,
                  **{half: list(drawn[half]) for half in HALVES}}
    path = folder / HALVES_FILE
    path.write_text(_HEADER + yaml.safe_dump(data, sort_keys=False, default_flow_style=None, width=100),
                    encoding="utf-8")
    return path


def _read(folder: Path) -> dict:
    path = folder / HALVES_FILE
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.db import connect_ro
    from us_rag.eval.question_sets import golden_folder, load_question_set, main_entries

    parser = argparse.ArgumentParser(description="Split a question set into a tuning and a final half")
    parser.add_argument("--set", dest="name", required=True)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        only_whole(args.name)
        entries = main_entries(args.name)
        with connect_ro() as conn:
            company = dict(conn.execute("SELECT accession, company_id FROM documents").fetchall())
        strata = {q.id: (company[q.quotes[0].accession], entries[q.id].get("kind", q.group))
                  for q in load_question_set(args.name) if q.quotes}
        drawn = draw(strata, args.seed)
        path = save(golden_folder(), args.name, drawn, args.seed)
    except ValueError as error:
        print(f"Error: {error}")
        return 2
    print(", ".join(f"{half}: {len(ids)} questions" for half, ids in drawn.items()) + f". Saved in {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
