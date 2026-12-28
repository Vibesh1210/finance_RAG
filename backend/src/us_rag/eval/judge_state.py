"""Has this judge been tested, and how did it do? (ADR-0032)

The test itself, with planted mistakes, is eval/planted.py. Its results are committed, one line
for each test, in evaluation_results/judge_tests.jsonl. A test counts for one judge and one version
of the instructions; the newest one decides, and the note says how many there were.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

FILE = "judge_tests.jsonl"

# what a judge has to reach (reasons: ADR-0032)
MIN_PLANTED, MIN_CLEAN = 10, 20     # planted answers of each kind, clean answers
MIN_CAUGHT, MIN_CAUGHT_KIND = 0.9, 0.8
MAX_CLEAN_FAILED = 0.1


@dataclass(frozen=True)
class JudgeTest:
    judge: str
    rubric: str
    on: str
    handover: str
    source: str                       # "keys of golden_text" or "run <id>"
    seed: int
    kinds: tuple[str, ...]            # the kinds of mistake that a test must hold
    planted: Mapping[str, int]        # kind -> how many
    caught: Mapping[str, int]
    clean: int
    clean_failed: int
    missed: tuple[dict, ...] = field(default=())  # planted ones that passed, clean ones that failed

    @property
    def shortfalls(self) -> list[str]:
        """Empty: passed."""
        short = [f"{self.planted.get(k, 0)} planted mistakes of the kind {k}, {MIN_PLANTED} are needed"
                 for k in self.kinds if self.planted.get(k, 0) < MIN_PLANTED]
        if self.clean < MIN_CLEAN:
            short.append(f"{self.clean} clean answers, {MIN_CLEAN} are needed")
        if short:
            return short
        for k in self.kinds:
            if self.caught.get(k, 0) < MIN_CAUGHT_KIND * self.planted[k]:
                short.append(f"caught {self.caught.get(k, 0)} of {self.planted[k]} of the kind {k},"
                             f" {MIN_CAUGHT_KIND:.0%} are needed")
        if sum(self.caught.values()) < MIN_CAUGHT * sum(self.planted.values()):
            short.append(f"caught {sum(self.caught.values())} of {sum(self.planted.values())} in all,"
                         f" {MIN_CAUGHT:.0%} are needed")
        if self.clean_failed > MAX_CLEAN_FAILED * self.clean:
            short.append(f"failed {self.clean_failed} of {self.clean} clean answers, at most"
                         f" {MAX_CLEAN_FAILED:.0%} may fail")
        return short

    @property
    def right(self) -> str:
        """"57 of 70": answers where the judge gave the grade that was known in advance."""
        total = sum(self.planted.values()) + self.clean
        return f"{sum(self.caught.values()) + self.clean - self.clean_failed} of {total}"

    @property
    def kappa(self) -> float | None:
        """Cohen's kappa of the judge with the known truth."""
        planted, caught = sum(self.planted.values()), sum(self.caught.values())
        truth = [False] * planted + [True] * self.clean
        judge = ([False] * caught + [True] * (planted - caught)
                 + [False] * self.clean_failed + [True] * (self.clean - self.clean_failed))
        return cohens_kappa(truth, judge)

    def __str__(self) -> str:
        kinds = ", ".join(f"{k} {self.caught.get(k, 0)} of {n}" for k, n in self.planted.items())
        kappa = "not defined" if self.kappa is None else f"{self.kappa:.2f}"
        return (f"planted mistakes caught: {kinds}; clean answers failed: {self.clean_failed} of {self.clean};"
                f" Cohen's kappa with the known grades {kappa}")


@dataclass(frozen=True)
class JudgeState:
    tested: bool
    right: str | None  # "66 of 70"; None unless tested
    explanation: str

    @property
    def word(self) -> str:
        return "tested" if self.tested else "untested"


def cohens_kappa(first, second) -> float | None:
    """Agreement of two graders on yes or no, after taking away what chance alone would give:
    1 is perfect, 0 is no better than chance. None if both gave everything the same grade:
    then chance already explains all of it, and the figure is not defined."""
    n, same = len(first), sum(a == b for a, b in zip(first, second, strict=True))
    chance = sum(first) * sum(second) + (n - sum(first)) * (n - sum(second))  # times n * n
    return None if chance == n * n else (same * n - chance) / (n * n - chance)


def at_least(found: int, of: int) -> float:
    """The lowest true share that still fits `found` of `of`, with 95% confidence (exact binomial
    bound). 45 of 50 caught does not mean 90%: it means that the true share is likely above 80%."""
    low, high = 0.0, 1.0
    for _ in range(50):
        middle = (low + high) / 2
        chance = sum(math.comb(of, k) * middle**k * (1 - middle) ** (of - k) for k in range(found, of + 1))
        low, high = (middle, high) if chance < 0.05 else (low, middle)
    return low


def read_tests(results: Path) -> list[JudgeTest]:
    path = results / FILE
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return [JudgeTest(**{**x, "kinds": tuple(x["kinds"]), "missed": tuple(x["missed"])})
            for x in map(json.loads, filter(None, lines))]


def add_test(results: Path, test: JudgeTest) -> None:
    results.mkdir(parents=True, exist_ok=True)
    with (results / FILE).open("a", encoding="utf-8") as out:
        out.write(json.dumps(asdict(test), ensure_ascii=False) + "\n")


def judge_state(results: Path, judge: str, rubric: str) -> JudgeState:
    tests = [t for t in read_tests(results) if (t.judge, t.rubric) == (judge, rubric)]
    if not tests:
        return JudgeState(False, None, f"untested with {rubric}: make judge-test, then make judge-test-take")
    newest = tests[-1]
    count = f" (test {len(tests)} of this judge and these instructions)" if len(tests) > 1 else ""
    if newest.shortfalls:
        return JudgeState(False, None, f"did not pass its test of {newest.on}{count}: {'; '.join(newest.shortfalls)}")
    return JudgeState(True, newest.right, f"tested on {newest.on}{count}: {newest}")
