"""The five tools, as plain functions over existing code (R1_lld.md §12).

The agent loop and the MCP server call the same functions. `as_of` is always given by our
code. Every tool raises ToolError instead of returning "no data"; the metric tools turn an
Abstention from query/metrics.py into a ToolError with the numbers lane's plain reason.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import psycopg

from us_rag.agent.types import FiledTotal, NumberResult, ToolError
from us_rag.entities import UnknownEntityError, resolve_one
from us_rag.fiscal import FiscalGapError
from us_rag.fiscal import resolve as resolve_period
from us_rag.models.base import ModelError
from us_rag.query.metrics import (
    Abstention,
    DerivedResult,
    MetricResult,
    Q4Result,
    _cagr,
    _pct_change,
    _ratio,
    derived_margin,
    metric_compare,
    metric_series,
    metric_value,
    q4_value,
    year_to_date_inputs,
)
from us_rag.query.numbers import HELD_METRICS, SALES_METRICS, cite, is_same_line, plain_reason
from us_rag.query.stages.pipeline import retrieve_passages
from us_rag.query.stages.types import Passage, QuestionContext

METRICS = HELD_METRICS  # the numbers lane's own list, so the two cannot differ
NOT_COMPARABLE = "not every company has a comparable value; interpret the comparison with care"
_PERIOD = re.compile(r"(?:Q([1-4])\s*)?FY\s*(\d{4})", re.IGNORECASE)
_FISCAL_YEAR = re.compile(r"FY(\d{4})")
_MONTHS_TO = {"Q2": 6, "Q3": 9}  # months from the first day of the fiscal year to a quarter's end

_Found = MetricResult | Q4Result | DerivedResult


def lookup_metric(conn: psycopg.Connection, company: str, metric: str, period: str, *,
                  as_of: date | datetime) -> NumberResult:
    """One value: metric_value; q4_value for a "Q4 FYxxxx" period; derived_margin for
    gross_margin (unit "ratio", citations of both inputs)."""
    _require_metric(metric)
    period = _period(period)
    ticker = ticker_of(conn, company)
    found = _fetch(conn, ticker, metric, period, as_of)
    if isinstance(found, Abstention):
        raise ToolError(f"no {metric} for {ticker} {period}: "
                        f"{_why(conn, found, metric, period, as_of)}")
    return _number(conn, found, ticker, metric, period, as_of=as_of)


def get_series(conn: psycopg.Connection, company: str, metric: str, last_n: int, *,
               as_of: date | datetime) -> list[NumberResult]:
    """The last `last_n` (2 to 5) fiscal years, OLDEST first, from metric_series. Years
    without data are left out; none left: ToolError."""
    _require_metric(metric)
    if type(last_n) is not int or not 2 <= last_n <= 5:
        raise ToolError(f"last_n must be a whole number from 2 to 5, not {last_n!r}")
    ticker = ticker_of(conn, company)
    # A margin is not a stored metric: take the years from revenue, then derive each one.
    stored = "revenue" if metric == "gross_margin" else metric
    points = metric_series(conn, ticker, stored, last_n=last_n, as_of=as_of).points
    if metric == "gross_margin":
        points = [p if isinstance(p, Abstention)
                  else _fetch(conn, ticker, metric, p.citation.period, as_of) for p in points]
    found = [p for p in reversed(points) if not isinstance(p, Abstention)]
    if not found:
        detail = f": {_why(conn, points[0], metric, None, as_of)}" if points else ""
        raise ToolError(f"no {metric} for {ticker} in the last {last_n} fiscal years{detail}")
    return [_number(conn, p, ticker, metric, _period_of(p), as_of=as_of) for p in found]


def compare_metrics(conn: psycopg.Connection, companies: Sequence[str], metric: str, period: str,
                    *, as_of: date | datetime) -> list[NumberResult]:
    """One metric across companies. Companies without data are left out and named in every
    other result's caveat, together with the comparison's own caveat; none left: ToolError.

    metric_compare does the ordinary case. It knows neither gross margin nor a fourth quarter,
    so those are fetched one company at a time, exactly as lookup_metric does."""
    _require_metric(metric)
    period = _period(period)
    tickers = list(dict.fromkeys(ticker_of(conn, company) for company in companies))
    if not tickers:
        raise ToolError("name at least one company to compare")
    if metric == "gross_margin" or period.startswith("Q4"):
        legs = [_fetch(conn, ticker, metric, period, as_of) for ticker in tickers]
        own_caveat = None
    else:
        compared = metric_compare(conn, tickers, metric, period, as_of=as_of)
        legs, own_caveat = compared.results, compared.caveat
    pairs = list(zip(tickers, legs, strict=True))
    missing = [f"{t} ({_why(conn, leg, metric, period, as_of)})" for t, leg in pairs
               if isinstance(leg, Abstention)]
    if len(missing) == len(pairs):
        raise ToolError(f"no {metric} for {period}: {'; '.join(missing)}")
    if missing or any(getattr(leg, "caveat", None) for leg in legs):
        own_caveat = own_caveat or NOT_COMPARABLE
    left_out = f"left out, no data: {', '.join(missing)}" if missing else None
    return [_number(conn, leg, t, metric, period, own_caveat, left_out, as_of=as_of)
            for t, leg in pairs if not isinstance(leg, Abstention)]


def search_filings(ctx: QuestionContext, query: str, companies: Sequence[str]) -> list[Passage]:
    """Stages 1 to 4 through pipeline.retrieve_passages, with a copy of `ctx` that has the
    query as its question and the companies' IDs (an empty list searches all). Same trace,
    same as-of date. No passages: ToolError. A ModelError (embedder down) becomes a ToolError,
    except when ctx.strict: then it passes through."""
    if not query.strip():
        raise ToolError("the search query is empty")
    tickers = tuple(dict.fromkeys(ticker_of(ctx.conn, company) for company in companies))
    company_ids = tuple(resolve_one(ctx.conn, ticker).company_id for ticker in tickers)
    search = replace(ctx, question=query, tickers=tickers, company_ids=company_ids)
    try:
        passages = retrieve_passages(search).passages
    except ModelError as error:
        if ctx.strict:
            raise
        raise ToolError(f"the search is not available: {error}") from error
    if not passages:
        raise ToolError("no passages were found for this search")
    return passages


def calculate(operation: str, first: NumberResult, second: NumberResult) -> NumberResult:
    """Exact Decimal arithmetic on two earlier results; no database, no LLM. The formulas are
    those of query/metrics.py, so a growth rate here equals derived_yoy and derived_cagr.

    difference      second - first            same unit required; keeps the unit
    percent_change  (second - first) / first  same unit; unit "ratio"; first must be positive
    ratio           first / second            same unit; unit "ratio"; second must not be 0
    growth_rate     (second / first) ** (1 / years) - 1   both positive, same company and
                    metric, fiscal years, first the earlier; years from the period labels
    A difference or percent_change between two metrics AND two periods is refused: from revenue
    in one year to net sales in the next is no change of either.
    Citations are both inputs', without repeats. `computation` is the formula with its values.
    """
    a, b = first.value, second.value
    if first.unit != second.unit:
        raise ToolError(f"cannot combine different units: {first.label} is in {first.unit}, "
                        f"{second.label} is in {second.unit}")
    if (operation in ("difference", "percent_change") and first.metric and second.metric
            and first.metric != second.metric and first.period != second.period):
        raise ToolError(f"{first.label} and {second.label} are different metrics of different "
                        "periods: compare one metric over time, or two metrics of one period")
    unit = "ratio"
    if operation == "difference":
        value, formula, unit = b - a, f"{b} - {a}", first.unit
    elif operation == "percent_change":
        if a <= 0:
            raise ToolError(f"percent_change needs a first value above zero; {first.label} is {a}")
        value, formula = _pct_change(b, a), f"({b} - {a}) / {a}"
    elif operation == "ratio":
        if b == 0:
            raise ToolError(f"cannot divide by zero: {second.label} is 0")
        value, formula = _ratio(a, b), f"{a} / {b}"
    elif operation == "growth_rate":
        years = _years_between(first, second)
        if a <= 0 or b <= 0:
            raise ToolError("growth_rate needs two values above zero")
        value, formula = _cagr(a, b, years), f"({b}/{a})^(1/{years}) - 1"
    else:
        raise ToolError(f"unknown operation {operation!r}")
    joiner = "/" if operation == "ratio" else "to"
    return NumberResult(
        label=f"{operation}: {first.label} {joiner} {second.label}", value=value, unit=unit,
        citations=tuple(dict.fromkeys(first.citations + second.citations)),
        ticker=first.ticker if first.ticker == second.ticker else None,
        computation=f"{formula} = {value}",
        inputs=tuple(n.result_id for n in (first, second) if n.result_id),
        about=(first.subjects + second.subjects if first.subjects and second.subjects else ()),
        caveat=_join(first.caveat, second.caveat, _backwards(operation, first, second)))


# ---- helpers ----


def _require_metric(metric: str) -> None:
    if metric not in METRICS:
        raise ToolError(f"unknown metric {metric!r}; use one of: {', '.join(METRICS)}")


def _why(conn: psycopg.Connection, missing: Abstention, metric: str, period: str | None,
         as_of: date | datetime) -> str:
    """The reason in the numbers lane's own words. A series does not say which year failed, so
    there only a reason that holds for every year is reworded."""
    if period is None and missing.reason != "no_comparable_mapping":
        return missing.detail
    return plain_reason(conn, missing, metric, period or "", as_of)


def _period(text: str) -> str:
    """FY2025 or Q3 FY2025, in the one spelling the rest of the code uses. "2025" and
    "Q3 2025" are refused: they do not say whether fiscal or calendar time is meant."""
    match = _PERIOD.fullmatch(text.strip())
    if match is None:
        raise ToolError(f"period {text!r} is not usable; write FY2025 or Q3 FY2025")
    quarter, year = match.groups()
    return f"Q{quarter} FY{year}" if quarter else f"FY{year}"


def ticker_of(conn: psycopg.Connection, company: str) -> str:
    """The ticker for a ticker or a name, so "Apple" and "AAPL" give the same results."""
    try:
        company_id = resolve_one(conn, company).company_id
    except UnknownEntityError as error:
        raise ToolError(str(error)) from error
    return conn.execute(
        "SELECT ticker FROM tickers WHERE company_id = %s"
        " ORDER BY valid_to DESC NULLS FIRST, valid_from DESC, ticker LIMIT 1",
        (company_id,)).fetchone()[0]


def _fetch(conn: psycopg.Connection, ticker: str, metric: str, period: str,
           as_of: date | datetime) -> _Found | Abstention:
    fourth_quarter = int(period[-4:]) if period.startswith("Q4") else None
    try:
        if metric == "gross_margin":
            if fourth_quarter:
                return _q4_margin(conn, ticker, fourth_quarter, as_of)
            return derived_margin(conn, ticker, period, as_of=as_of)
        if fourth_quarter:
            return q4_value(conn, ticker, metric, fourth_quarter, as_of=as_of)
        return metric_value(conn, ticker, metric, period, as_of=as_of)
    except FiscalGapError as error:
        raise ToolError(f"{ticker} {period} is not in the fiscal calendar") from error
    except ArithmeticError as error:
        raise ToolError(f"{metric} for {ticker} {period} cannot be calculated: "
                        "the revenue is zero") from error


def _q4_margin(conn, ticker: str, year: int, as_of) -> DerivedResult | Abstention:
    """derived_margin reads metric_value, which cannot tell a fourth quarter from the full
    year ending on the same day. Both inputs therefore come from q4_value."""
    profit = q4_value(conn, ticker, "gross_profit", year, as_of=as_of)
    revenue = q4_value(conn, ticker, "revenue", year, as_of=as_of)
    for part in (profit, revenue):
        if isinstance(part, Abstention):
            return part
    value = _ratio(profit.value, revenue.value)
    return DerivedResult("margin", ticker, f"gross_margin Q4 FY{year}", value, "ratio",
                         f"{profit.value} / {revenue.value} = {value}", [profit, revenue],
                         _join(profit.caveat, revenue.caveat))


def _period_of(found: _Found) -> str:
    source = found.inputs[0] if isinstance(found, DerivedResult) else found
    return source.citation.period


def _number(conn, found: _Found, ticker: str, metric: str, period: str,
            *caveats: str | None, as_of: date | datetime) -> NumberResult:
    parts = found.inputs if isinstance(found, DerivedResult) else [found]
    if any(getattr(part, "preliminary", False) for part in parts):
        caveats = ("preliminary, from an earnings release", *caveats)
    if any(year_to_date_inputs(part) for part in parts):  # ADR-0026
        caveats = ("calculated from two filed year-to-date totals, not filed itself", *caveats)
    company_id = resolve_one(conn, ticker).company_id
    same_line = tuple(other for other in METRICS if metric in SALES_METRICS and other != metric
                      and is_same_line(conn, ticker, metric, other, as_of))
    return NumberResult(
        label=f"{ticker} {metric} {period}", value=Decimal(found.value), unit=found.unit,
        citations=tuple(dict.fromkeys(_citations(found))), ticker=ticker, metric=metric, period=period,
        period_end=resolve_period(conn, company_id, ticker, period).period_end,
        computation=getattr(found, "computation", None), caveat=_join(found.caveat, *caveats),
        also_called=same_line, totals=_filed_totals(found, ticker, metric))


def _filed_totals(found: _Found, ticker: str, metric: str) -> tuple[FiledTotal, ...]:
    """The two totals behind a calculated cash-flow quarter. The total that ends with Q2 or Q3 is
    named by its months, so that it is never taken for that quarter."""
    totals = []
    for total in year_to_date_inputs(found):
        period = total.citation.period
        year, months = period[-6:], _MONTHS_TO.get(period[:2])
        label = f"first {months} months of {year}" if months else period
        totals.append(FiledTotal(
            f"{ticker} {metric} {label}", Decimal(total.value), f"{months}M {year}" if months else period,
            total.period_end, cite(total), total.caveat))
    return tuple(totals)


def _citations(found: _Found) -> list[str]:
    """A calculated value (a margin, or a fourth quarter as FY - Q1 - Q2 - Q3) cites all the
    values it rests on; a reported one cites its own filing."""
    inputs = getattr(found, "inputs", ())
    return [c for part in inputs for c in _citations(part)] if inputs else [cite(found)]


def _years_between(first: NumberResult, second: NumberResult) -> int:
    if first.metric is None or (first.ticker, first.metric) != (second.ticker, second.metric):
        raise ToolError("growth_rate needs the same metric of the same company twice, looked up "
                        "and not calculated")
    years = [_FISCAL_YEAR.fullmatch(result.period or "") for result in (first, second)]
    if None in years:
        raise ToolError("growth_rate needs two full fiscal years; use percent_change for quarters")
    distance = int(years[1][1]) - int(years[0][1])
    if distance <= 0:
        raise ToolError(f"growth_rate needs the earlier year first: {first.period} is not "
                        f"before {second.period}")
    return distance


def _backwards(operation: str, first: NumberResult, second: NumberResult) -> str | None:
    """Swapped inputs give a correct figure with the wrong meaning: a rise reads as a fall."""
    if (operation in ("difference", "percent_change") and first.metric is not None
            and (first.ticker, first.metric) == (second.ticker, second.metric)
            and first.period_end and second.period_end and first.period_end > second.period_end):
        return f"this goes back in time, from {first.period} to {second.period}"
    return None


def _join(*caveats: str | None) -> str | None:
    return "; ".join(dict.fromkeys(c for c in caveats if c)) or None
