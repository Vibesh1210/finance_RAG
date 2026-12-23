"""The five tools, as plain functions over existing code (R1_lld.md §12). Owner: engineer G.

The agent loop and the MCP server call the same functions. `as_of` is always given by our
code. Every tool raises ToolError instead of returning "no data"; the metric tools turn an
Abstention from query/metrics.py into a ToolError carrying its detail.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime

import psycopg

from us_rag.agent.types import NumberResult
from us_rag.query.stages.types import Passage, QuestionContext

METRICS = (
    "revenue", "net_income", "operating_income", "diluted_eps", "gross_profit",
    "cost_of_revenue", "gross_margin", "total_assets", "total_liabilities",
    "stockholders_equity", "operating_cash_flow", "capital_expenditure",
)


def lookup_metric(conn: psycopg.Connection, company: str, metric: str, period: str, *,
                  as_of: date | datetime) -> NumberResult:
    """STUB. metric_value; q4_value for a "Q4 FYxxxx" period; derived_margin for gross_margin
    (unit "ratio", citations of both inputs). Unknown metric: ToolError listing METRICS."""
    raise NotImplementedError("engineer G: lookup_metric")


def get_series(conn: psycopg.Connection, company: str, metric: str, last_n: int, *,
               as_of: date | datetime) -> list[NumberResult]:
    """STUB. The last `last_n` (2 to 5) fiscal years, OLDEST first, from metric_series. Years
    without data are left out; none left: ToolError."""
    raise NotImplementedError("engineer G: get_series")


def compare_metrics(conn: psycopg.Connection, companies: Sequence[str], metric: str, period: str,
                    *, as_of: date | datetime) -> list[NumberResult]:
    """STUB. metric_compare. Companies without data are left out and named in every other
    result's caveat, together with the comparison's own caveat; none left: ToolError."""
    raise NotImplementedError("engineer G: compare_metrics")


def search_filings(ctx: QuestionContext, query: str, companies: Sequence[str]) -> list[Passage]:
    """STUB. Stages 1 to 4 through pipeline.retrieve_passages, with a copy of `ctx` that has the
    query as its question and the companies' IDs (an empty list searches all). Same trace.
    No passages: ToolError. A ModelError (embedder down) becomes a ToolError, except when
    ctx.strict: then it passes through."""
    raise NotImplementedError("engineer G: search_filings")


def calculate(operation: str, first: NumberResult, second: NumberResult) -> NumberResult:
    """STUB. Exact Decimal arithmetic on two earlier results; no database, no LLM.

    difference      second - first            same unit required; keeps the unit
    percent_change  (second - first) / first  same unit; unit "ratio"; first must be positive
    ratio           first / second            same unit; unit "ratio"; second must not be 0
    growth_rate     (second / first) ** (1 / years) - 1   both positive, same company and
                    metric, fiscal years, first the earlier; years from the period labels
    Citations are both inputs', without repeats. `computation` is the formula with its values.
    """
    raise NotImplementedError("engineer G: calculate")
