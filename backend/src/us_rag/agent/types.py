"""Shared data of the agent lane, and the numbered list of results. Complete."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal

from us_rag.query.stages.types import Passage


class ActionError(ValueError):
    """The LLM's reply is not a usable action. The message goes back to the LLM."""


class ToolError(ValueError):
    """A tool could not give a result (no data, unknown company, wrong inputs). The message
    goes back to the LLM and is recorded; it never ends the question by itself."""


@dataclass(frozen=True)
class Action:
    name: str
    arguments: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Subject:
    """What one looked-up figure is about."""

    ticker: str
    metric: str
    period: str | None = None         # FY2025 | Q3 FY2025
    period_end: date | None = None
    also_called: tuple[str, ...] = ()


@dataclass(frozen=True)
class FiledTotal:
    """One of the two filed totals behind a cash-flow quarter that our code calculated (ADR-0026)."""

    label: str
    value: Decimal
    period: str                       # FY2025 | Q1 FY2025 | 6M FY2025, 9M FY2025: the first months
    period_end: date
    citation: str
    caveat: str | None = None


@dataclass(frozen=True)
class NumberResult:
    """One exact value from a tool. `result_id` is given by ResultList.add_number."""

    label: str        # "AAPL revenue FY2025"
    value: Decimal    # base units: dollars, dollars per share, or a plain ratio (0.4691)
    unit: str         # USD | USD/shares | ratio
    citations: tuple[str, ...]  # "[accession · period · as-of date]"; a calculation has all inputs'
    ticker: str | None = None
    metric: str | None = None
    period: str | None = None         # FY2025 | Q3 FY2025
    period_end: date | None = None
    computation: str | None = None    # the formula with its inputs, for calculations
    caveat: str | None = None
    result_id: str = ""
    inputs: tuple[str, ...] = ()      # the result IDs a calculation in the loop was made from
    # Other metric names for the same line of this company's filing: Apple's revenue is its net
    # sales. Empty for Walmart, where the two are different figures.
    also_called: tuple[str, ...] = ()
    about: tuple[Subject, ...] = ()   # a calculation: every looked-up figure behind it, in order
    totals: tuple[FiledTotal, ...] = ()  # a calculated cash-flow quarter: what it was made from

    @property
    def subjects(self) -> tuple[Subject, ...]:
        """What the final check compares with the sentence; empty if it is not known."""
        if self.about or not (self.ticker and self.metric):
            return self.about
        return (Subject(self.ticker, self.metric, self.period, self.period_end, self.also_called),)


class ResultList:
    """Everything the tools returned for one question: r1, r2, ... are numbers and p1, p2, ...
    are passages. IDs are never reused, so a citation always means one thing."""

    def __init__(self) -> None:
        self.numbers: dict[str, NumberResult] = {}
        self.passages: dict[str, Passage] = {}

    def add_number(self, result: NumberResult) -> NumberResult:
        """The filed totals of a calculated quarter become results of their own, before it, and
        its inputs: like the inputs of a calculation, they may then be cited and quoted."""
        if result.totals:
            result = replace(result, inputs=tuple(self._add_total(result, t) for t in result.totals))
        result = replace(result, result_id=f"r{len(self.numbers) + 1}")
        self.numbers[result.result_id] = result
        return result

    def _add_total(self, quarter: NumberResult, total: FiledTotal) -> str:
        """The ID of the total; the one it has already, if it was looked up before."""
        number = NumberResult(total.label, total.value, quarter.unit, (total.citation,), quarter.ticker,
                              quarter.metric, total.period, total.period_end, caveat=total.caveat)
        known = (i for i, n in self.numbers.items() if replace(n, result_id="") == number)
        return next(known, None) or self.add_number(number).result_id

    def add_passages(self, passages: Sequence[Passage]) -> list[Passage]:
        """New labels, because every search starts again at p1. A passage found before keeps
        its first label."""
        known = {p.chunk_ids: p for p in self.passages.values()}
        added = []
        for passage in passages:
            if passage.chunk_ids not in known:
                passage = replace(passage, passage_id=f"p{len(self.passages) + 1}")
                self.passages[passage.passage_id] = known[passage.chunk_ids] = passage
            added.append(known[passage.chunk_ids])
        return added

    def number(self, result_id: str) -> NumberResult:
        if result_id not in self.numbers:
            raise ToolError(f"there is no number result {result_id!r}")
        return self.numbers[result_id]
