"""The agent's five tools: exact values with citations, or a ToolError. The metric tools and
the search run against the test database; calculate is pure."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from us_rag.agent.tools import (
    calculate,
    compare_metrics,
    get_series,
    lookup_metric,
    search_filings,
)
from us_rag.agent.types import NumberResult, ToolError
from us_rag.configurations import get_configuration
from us_rag.models.base import ModelSet, ModelUnavailable
from us_rag.models.stand_in import StandInEmbedder
from us_rag.query.metrics import derived_cagr, derived_margin, derived_yoy
from us_rag.query.stages.types import QuestionContext
from us_rag.settings import Settings
from us_rag.store.asof import insert_fact
from us_rag.trace import Trace

AS_OF = date(2026, 3, 1)
TAGS = {"revenue": ("Revenues", "USD"), "gross_profit": ("GrossProfit", "USD"),
        "diluted_eps": ("EarningsPerShareDiluted", "USD/shares")}


@pytest.fixture
def add_fact(conn, company_id):
    """`add_fact("NVDA", "revenue", "FY2025", 130497, known="2025-02-26")` stores one fact, in
    millions of dollars, and the calendar row and filing it needs. Nothing is committed."""
    for metric, (tag, unit) in TAGS.items():
        conn.execute("INSERT INTO metric_mappings (metric_key, us_gaap_tag, unit)"
                     " VALUES (%s, %s, %s)", (metric, tag, unit))

    def add(ticker, metric, period, value, *, known="2025-02-26", start=None, end=None):
        company, tag, unit = company_id(ticker), *TAGS[metric]
        year, name = int(period[-4:]), period[:2]
        if start:
            conn.execute(
                "INSERT INTO fiscal_calendars (company_id, fiscal_year, fiscal_period,"
                " period_start, period_end) VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (company, year, name, start, end))
        start, end = conn.execute(
            "SELECT period_start, period_end FROM fiscal_calendars WHERE company_id = %s"
            " AND fiscal_year = %s AND fiscal_period = %s", (company, year, name)).fetchone()
        known_at = datetime.fromisoformat(known).replace(tzinfo=timezone.utc)
        accession = f"{ticker}-{period.replace(' ', '-')}-{known}"
        conn.execute(
            "INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime)"
            " VALUES (%s, %s, '10-K', %s, %s) ON CONFLICT (accession) DO NOTHING",
            (accession, company, known_at.date(), known_at))
        insert_fact(conn, company_id=company, concept=tag, axis=None, member=None,
                    value=Decimal(str(value)) * (10**6 if unit == "USD" else 1), unit=unit,
                    period_start=start, period_end=end, period_kind="duration",
                    knowledge_time=known_at, accession=accession, source="10-K",
                    preliminary=False, human_verified=False)
    return add


@pytest.fixture
def nvidia(add_fact):
    add_fact("NVDA", "revenue", "FY2023", 26974, start="2022-01-31", end="2023-01-29",
             known="2023-02-24")
    add_fact("NVDA", "revenue", "FY2024", 60922, known="2024-02-21")
    add_fact("NVDA", "revenue", "FY2025", 130497)
    add_fact("NVDA", "gross_profit", "FY2024", 44301, known="2024-02-21")
    add_fact("NVDA", "gross_profit", "FY2025", 97858)


# ---- lookup_metric ----


def test_lookup_gives_an_exact_value_with_its_source(conn, nvidia):
    result = lookup_metric(conn, "NVDA", "revenue", "FY2025", as_of=AS_OF)
    assert (result.value, result.unit) == (Decimal("130497000000"), "USD")
    assert result.label == "NVDA revenue FY2025"
    assert (result.ticker, result.metric, result.period) == ("NVDA", "revenue", "FY2025")
    assert result.period_end == date(2025, 1, 26)
    assert result.citations == ("[NVDA-FY2025-2025-02-26 · FY2025 · as-of 2026-03-01]",)
    assert lookup_metric(conn, "nvidia", "revenue", " fy 2025", as_of=AS_OF) == result


def test_a_lookup_never_sees_a_later_filing(conn, nvidia):
    with pytest.raises(ToolError, match="as of 2025-01-01"):
        lookup_metric(conn, "NVDA", "revenue", "FY2025", as_of=date(2025, 1, 1))


def test_gross_margin_is_a_ratio_citing_both_inputs(conn, nvidia):
    result = lookup_metric(conn, "NVDA", "gross_margin", "FY2025", as_of=AS_OF)
    assert result.value == derived_margin(conn, "NVDA", "FY2025", as_of=AS_OF).value
    assert result.unit == "ratio" and "97858000000 / 130497000000" in result.computation
    assert result.citations == ("[NVDA-FY2025-2025-02-26 · FY2025 · as-of 2026-03-01]",)


def test_a_fourth_quarter_is_derived_and_cites_all_four_inputs(conn, nvidia, add_fact):
    for metric, quarters in {"revenue": (26044, 30040, 35082),
                             "gross_profit": (20406, 22574, 26156)}.items():
        for number, value in enumerate(quarters, start=1):
            add_fact("NVDA", metric, f"Q{number} FY2025", value, known=f"2024-{3 * number + 2:02d}-28")
    result = lookup_metric(conn, "NVDA", "revenue", "Q4 FY2025", as_of=AS_OF)
    assert result.value == Decimal("39331000000") and result.period == "Q4 FY2025"
    assert len(result.citations) == 4
    margin = lookup_metric(conn, "NVDA", "gross_margin", "Q4 FY2025", as_of=AS_OF)
    assert margin.value == Decimal(97858 - 20406 - 22574 - 26156) / Decimal(39331)
    assert len(margin.citations) == 4
    (compared,) = compare_metrics(conn, ["NVDA"], "revenue", "Q4 FY2025", as_of=AS_OF)
    assert compared.value == result.value  # not the full year, which ends on the same day


def test_a_zero_revenue_margin_is_an_error_not_a_crash(conn, add_fact):
    add_fact("NVDA", "revenue", "FY2025", 0)
    add_fact("NVDA", "gross_profit", "FY2025", 5)
    with pytest.raises(ToolError, match="cannot be calculated"):
        lookup_metric(conn, "NVDA", "gross_margin", "FY2025", as_of=AS_OF)


@pytest.mark.parametrize(("company", "metric", "period", "message"), [
    ("Tesla", "revenue", "FY2025", "no company matches"),
    ("NVDA", "ebitda", "FY2025", "unknown metric 'ebitda'; use one of: revenue"),
    ("NVDA", "net_income", "FY2025", "net income is not one of the figures"),
    ("NVDA", "revenue", "2025", "write FY2025"),
    ("NVDA", "revenue", "Q3 2025", "write FY2025"),
    ("NVDA", "revenue", "FY2025 as of 2030-01-01", "write FY2025"),
    ("NVDA", "revenue", "FY2031", "FY2031"),
    ("NVDA", "revenue", "Q4 FY2031", "FY2031"),
])
def test_a_lookup_that_cannot_be_done_says_why(conn, nvidia, company, metric, period, message):
    with pytest.raises(ToolError, match=message):
        lookup_metric(conn, company, metric, period, as_of=AS_OF)


# ---- get_series, compare_metrics ----


def test_a_series_is_oldest_first(conn, nvidia):
    series = get_series(conn, "NVIDIA", "revenue", 3, as_of=AS_OF)
    assert [r.period for r in series] == ["FY2023", "FY2024", "FY2025"]
    assert series[0].value == Decimal("26974000000") and series[0].caveat is None


def test_a_margin_series_leaves_out_years_without_data(conn, nvidia):
    series = get_series(conn, "NVDA", "gross_margin", 3, as_of=AS_OF)
    assert [r.period for r in series] == ["FY2024", "FY2025"]
    assert all(r.unit == "ratio" for r in series)


def test_a_series_respects_the_as_of_date(conn, nvidia):
    series = get_series(conn, "NVDA", "revenue", 2, as_of=date(2024, 6, 1))
    assert [r.period for r in series] == ["FY2023", "FY2024"]
    with pytest.raises(ToolError, match="no revenue"):
        get_series(conn, "NVDA", "revenue", 2, as_of=date(2020, 1, 1))


@pytest.mark.parametrize("last_n", [1, 6, "3", True])
def test_a_series_has_two_to_five_years(conn, last_n):
    with pytest.raises(ToolError, match="2 to 5"):
        get_series(conn, "NVDA", "revenue", last_n, as_of=AS_OF)


def test_a_comparison_names_the_companies_it_leaves_out(conn, nvidia, add_fact):
    add_fact("MSFT", "revenue", "FY2025", 281724, known="2025-07-30")
    results = compare_metrics(conn, ["NVDA", "Microsoft", "WMT", "NVIDIA"], "revenue", "FY2025",
                              as_of=AS_OF)
    assert [(r.ticker, r.value) for r in results] == [
        ("NVDA", Decimal("130497000000")), ("MSFT", Decimal("281724000000"))]
    assert all("WMT" in r.caveat and "interpret" in r.caveat for r in results)
    complete = compare_metrics(conn, ["NVDA", "MSFT"], "revenue", "FY2025", as_of=AS_OF)
    assert [r.caveat for r in complete] == [None, None]


def test_a_margin_comparison(conn, nvidia, add_fact):
    add_fact("MSFT", "revenue", "FY2025", 200, known="2025-07-30")
    add_fact("MSFT", "gross_profit", "FY2025", 100, known="2025-07-30")
    results = compare_metrics(conn, ["NVDA", "MSFT"], "gross_margin", "FY2025", as_of=AS_OF)
    assert results[1].value == Decimal("0.5") and results[1].caveat is None


def test_a_comparison_without_any_data_is_an_error(conn, nvidia):
    with pytest.raises(ToolError, match="WMT.*MSFT"):
        compare_metrics(conn, ["WMT", "MSFT"], "revenue", "FY2025", as_of=AS_OF)
    with pytest.raises(ToolError, match="at least one"):
        compare_metrics(conn, [], "revenue", "FY2025", as_of=AS_OF)


# ---- calculate ----


def _n(value, *, unit="USD", ticker="AAPL", metric="revenue", period="FY2024", cite="[a]", **more):
    ends = {"FY2023": date(2023, 9, 30), "FY2024": date(2024, 9, 28), "FY2025": date(2025, 9, 27)}
    return NumberResult(f"{ticker} {metric} {period}", Decimal(str(value)), unit, (cite,), ticker,
                        metric, period, ends.get(period), **more)


OLD, NEW = _n(391035), _n(416161, period="FY2025", cite="[b]")


def test_the_four_operations():
    difference = calculate("difference", OLD, NEW)
    assert (difference.value, difference.unit) == (Decimal(25126), "USD")
    assert difference.computation == "416161 - 391035 = 25126"
    assert difference.citations == ("[a]", "[b]")
    change = calculate("percent_change", OLD, NEW)
    assert change.unit == "ratio" and change.value == Decimal(25126) / Decimal(391035)
    ratio = calculate("ratio", _n(1), _n(4, metric="net_income"))
    assert (ratio.value, ratio.unit, ratio.citations) == (Decimal("0.25"), "ratio", ("[a]",))
    growth = calculate("growth_rate", _n(100, period="FY2023"), _n(400, period="FY2025"))
    assert growth.value.quantize(Decimal("1e-20")) == 1 and growth.unit == "ratio"


def test_a_calculation_names_the_results_it_was_made_from():
    first, second = replace(OLD, result_id="r1"), replace(NEW, result_id="r2")
    assert calculate("difference", first, second).inputs == ("r1", "r2")
    assert calculate("difference", OLD, NEW).inputs == ()  # the MCP server gives no IDs


def test_a_difference_of_two_ratios_stays_a_ratio():
    points = calculate("difference", _n("0.4621", unit="ratio"), _n("0.4691", unit="ratio"))
    assert (points.value, points.unit) == (Decimal("0.0070"), "ratio")


def test_results_equal_the_existing_growth_code(conn, nvidia):
    old, middle, new = get_series(conn, "NVDA", "revenue", 3, as_of=AS_OF)
    yoy = derived_yoy(conn, "NVDA", "revenue", 2025, as_of=AS_OF)
    change = calculate("percent_change", middle, new)
    assert (change.value, change.computation) == (yoy.value, yoy.computation)
    cagr = derived_cagr(conn, "NVDA", "revenue", 2023, 2025, as_of=AS_OF)
    growth = calculate("growth_rate", old, new)
    assert (growth.value, growth.computation) == (cagr.value, cagr.computation)


@pytest.mark.parametrize(("operation", "first", "second", "message"), [
    ("ratio", OLD, _n(0), "divide by zero"),
    ("percent_change", _n(0), NEW, "above zero"),
    ("percent_change", _n(-5), NEW, "above zero"),
    ("difference", OLD, _n("0.4", unit="ratio"), "different units.*USD.*ratio"),
    ("ratio", OLD, _n(5, unit="EUR"), "different units"),
    ("ratio", OLD, _n(5, unit="USD/shares"), "different units"),
    ("percent_change", OLD, _n(5, unit="USD millions"), "different units"),
    ("growth_rate", NEW, OLD, "earlier year first"),
    ("growth_rate", OLD, OLD, "earlier year first"),
    ("growth_rate", OLD, replace(NEW, ticker="MSFT"), "same company"),
    ("growth_rate", OLD, replace(NEW, metric="net_income"), "same company"),
    ("growth_rate", _n(1, period="Q1 FY2024"), _n(2, period="Q1 FY2025"), "full fiscal years"),
    ("growth_rate", _n(-1), NEW, "above zero"),
    ("growth_rate", calculate("difference", OLD, NEW), calculate("difference", OLD, NEW), "looked up"),
    ("sum", OLD, NEW, "unknown operation"),
])
def test_a_calculation_that_makes_no_sense_is_refused(operation, first, second, message):
    with pytest.raises(ToolError, match=message):
        calculate(operation, first, second)


def test_caveats_are_carried_over_and_swapped_years_are_pointed_out():
    assert calculate("ratio", replace(OLD, caveat="x"), replace(NEW, caveat="x")).caveat == "x"
    assert calculate("percent_change", OLD, NEW).caveat is None
    assert "back in time, from FY2025 to FY2024" in calculate("percent_change", NEW, OLD).caveat


# ---- search_filings ----


@pytest.fixture
def ctx(conn):
    def make(*, error=None, strict=False, as_of=AS_OF):
        question = "How do they compare?"
        return QuestionContext(
            conn=conn, question=question, as_of=as_of, configuration=get_configuration("today"),
            settings=Settings(), models=ModelSet(embedder=StandInEmbedder(error=error)),
            trace=Trace(question, as_of), tickers=("AAPL",), strict=strict)
    return make


def test_search_uses_the_given_query_companies_and_the_fixed_date(ctx, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 7", "gross margin rose", accession="A-1")
    stand_in_chunks("AAPL", "Item 7", "gross margin fell", accession="A-2", known="2026-06-01")
    stand_in_chunks("MSFT", "Item 7", "gross margin rose", accession="M-1")
    context = ctx()
    assert [p.accession for p in search_filings(context, "gross margin", ["Apple"])] == ["A-1"]
    assert {p.accession for p in search_filings(context, "gross margin", [])} == {"A-1", "M-1"}
    assert context.question == "How do they compare?" and context.tickers == ("AAPL",)
    assert [s.stage for s in context.trace.stages][:4] == ["rewrite", "search", "rerank", "context"]
    assert context.trace.stages[0].output["queries"][0]["text"] == "gross margin"


def test_a_search_without_results_or_with_an_unknown_company_is_an_error(ctx, stand_in_chunks):
    with pytest.raises(ToolError, match="no passages"):
        search_filings(ctx(), "gross margin", ["AAPL"])
    with pytest.raises(ToolError, match="Tesla"):
        search_filings(ctx(), "gross margin", ["Tesla"])


def test_an_embedder_failure_is_a_tool_error_except_in_strict_mode(ctx, stand_in_chunks):
    down = ModelUnavailable("bge-m3", "http://localhost:1", "tunnel closed")
    with pytest.raises(ToolError, match="tunnel closed"):
        search_filings(ctx(error=down), "gross margin", [])
    with pytest.raises(ModelUnavailable):
        search_filings(ctx(error=down, strict=True), "gross margin", [])
