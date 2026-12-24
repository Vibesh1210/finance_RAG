"""One quarter of a cash-flow figure, from two filed year-to-date totals (ADR-0026).

The figures are Apple's operating cash flow for fiscal 2025, in millions of dollars. Each total
becomes public on the day its filing did, so the as-of date decides what can be calculated."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from us_rag.agent.tools import compare_metrics, lookup_metric
from us_rag.agent.types import ToolError
from us_rag.query.metrics import (
    Abstention,
    MetricResult,
    derived_ttm,
    metric_value,
    q4_value,
)
from us_rag.query.numbers import answer_metric
from us_rag.query.router import RouteDecision
from us_rag.store.asof import insert_fact, supersede

AS_OF = date(2026, 3, 1)
METRIC = "operating_cash_flow"
TAG = "NetCashProvidedByUsedInOperatingActivities"
START = date(2024, 9, 29)
CALENDAR = {
    "FY": (START, date(2025, 9, 27)), "Q1": (START, date(2024, 12, 28)),
    "Q2": (date(2024, 12, 29), date(2025, 3, 29)), "Q3": (date(2025, 3, 30), date(2025, 6, 28)),
    "Q4": (date(2025, 6, 29), date(2025, 9, 27)),
}
TOTALS = {"Q1": (29_935, "2025-01-31"), "Q2": (53_887, "2025-05-02"),
          "Q3": (81_754, "2025-08-01"), "FY": (111_482, "2025-10-31")}
QUARTERS = {"Q1": 29_935, "Q2": 23_952, "Q3": 27_867, "Q4": 29_728}


@pytest.fixture
def add(conn, company_id):
    """add("Q2", 53887, "2025-05-02") stores the total from the first day of the fiscal year to
    the end of Q2; `start` replaces that first day."""
    for metric, tag, unit in ((METRIC, TAG, "USD"), ("revenue", "Revenues", "USD")):
        conn.execute("INSERT INTO metric_mappings (metric_key, us_gaap_tag, unit)"
                     " VALUES (%s, %s, %s)", (metric, tag, unit))
    for ticker in ("AAPL", "MSFT"):
        for period, (first, last) in CALENDAR.items():
            conn.execute(
                "INSERT INTO fiscal_calendars (company_id, fiscal_year, fiscal_period, period_start,"
                " period_end) VALUES (%s, 2025, %s, %s, %s)"
                " ON CONFLICT (company_id, fiscal_year, fiscal_period) DO UPDATE"
                " SET period_start = EXCLUDED.period_start, period_end = EXCLUDED.period_end",
                (company_id(ticker), period, first, last))

    def store(period, millions, known, *, start=START, ticker="AAPL", concept=TAG, unit="USD"):
        at = datetime.fromisoformat(known).replace(tzinfo=timezone.utc)
        accession = f"{ticker}-{period}-{known}"
        conn.execute(
            "INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime)"
            " VALUES (%s, %s, '10-Q', %s, %s) ON CONFLICT (accession) DO NOTHING",
            (accession, company_id(ticker), at.date(), at))
        insert_fact(conn, company_id=company_id(ticker), concept=concept, axis=None, member=None,
                    value=Decimal(millions) * 1_000_000, unit=unit, period_start=start,
                    period_end=CALENDAR[period][1], period_kind="duration", knowledge_time=at,
                    accession=accession, source="10-Q", preliminary=False, human_verified=False)

    return store


@pytest.fixture
def year(add):
    for period, (millions, known) in TOTALS.items():
        add(period, millions, known)
    return add


@pytest.fixture
def ask_lane(conn):
    def call(question, tickers=("AAPL",), as_of=AS_OF):
        return answer_metric(conn, question, RouteDecision("metric", 0.85, list(tickers)), as_of).answer
    return call


def _value(conn, quarter, as_of=AS_OF):
    if quarter == "Q4":
        return q4_value(conn, "AAPL", METRIC, 2025, as_of=as_of)
    return metric_value(conn, "AAPL", METRIC, f"{quarter} FY2025", as_of=as_of)


# ---- the figure ----


@pytest.mark.parametrize("quarter, millions", QUARTERS.items())
def test_each_quarter_is_one_total_minus_the_one_before(year, conn, quarter, millions):
    result = _value(conn, quarter)
    assert result.value == millions * 1_000_000
    through, before = {"Q1": ("", ""), "Q2": ("Q2", "Q1"), "Q3": ("Q3", "Q2"), "Q4": ("FY", "Q3")}[quarter]
    if quarter == "Q1":  # filed as it is
        assert result.computation is None and result.inputs == ()
        return
    assert [int(i.value / 1_000_000) for i in result.inputs] == [TOTALS[through][0], TOTALS[before][0]]
    assert [i.period_end for i in result.inputs] == [CALENDAR[through][1], CALENDAR[before][1]]
    assert result.computation.endswith(f"= {result.value}")


def test_the_four_quarters_make_the_year(year, conn):
    assert derived_ttm(conn, "AAPL", METRIC, as_of=AS_OF).value == 111_482_000_000


def test_nothing_is_written(year, conn):
    before = conn.execute("SELECT count(*) FROM facts").fetchone()
    for quarter in QUARTERS:
        _value(conn, quarter)
    assert conn.execute("SELECT count(*) FROM facts").fetchone() == before


def test_a_filed_quarter_wins_over_the_subtraction(year, conn):
    """Microsoft files the three months beside the year to date."""
    year("Q2", 20_000, "2025-05-02", start=CALENDAR["Q2"][0])
    result = _value(conn, "Q2")
    assert (result.value, result.inputs) == (20_000_000_000, ())


def test_other_metrics_are_never_subtracted_from_running_totals(add, conn):
    for period, (millions, known) in TOTALS.items():
        add(period, millions, known, concept="Revenues")
    for period in ("Q2 FY2025", "Q3 FY2025"):
        result = metric_value(conn, "AAPL", "revenue", period, as_of=AS_OF)
        assert isinstance(result, Abstention) and result.needs == ()


# ---- the reply ----


def test_the_reply_shows_the_calculation_and_cites_both_filings(year, ask_lane):
    answer = ask_lane("What was Apple's operating cash flow in Q2 of fiscal 2025?")
    assert answer.status == "answered"
    assert ("was $23,952 million (calculated, not filed: $53,887 million for the fiscal year up to"
            " 2025-03-29 minus $29,935 million up to 2024-12-28)") in answer.text
    assert answer.citations == ["[AAPL-Q2-2025-05-02 · Q2 FY2025 · as-of 2026-03-01]",
                                "[AAPL-Q1-2025-01-31 · Q1 FY2025 · as-of 2026-03-01]"]
    assert all(c in answer.text for c in answer.citations)


def test_the_fourth_quarter_and_a_quarter_given_by_its_last_day(year, ask_lane):
    answer = ask_lane("What was Apple's operating cash flow in Q4 of fiscal 2025?")
    assert "$29,728 million (calculated, not filed: $111,482 million" in answer.text
    assert [c.split(" · ")[1] for c in answer.citations] == ["FY2025", "Q3 FY2025"]
    answer = ask_lane("What was Apple's operating cash flow for the quarter ended June 28, 2025?")
    assert "for Q3 FY2025 was $27,867 million (calculated" in answer.text


def test_filed_figures_are_not_called_calculated(year, ask_lane):
    for period in ("Q1 of fiscal 2025", "fiscal 2025"):
        answer = ask_lane(f"What was Apple's operating cash flow in {period}?")
        assert answer.status == "answered" and "calculated" not in answer.text


def test_two_companies_each_show_their_calculation(year, ask_lane):
    year("Q1", 100, "2025-01-31", ticker="MSFT")
    year("Q2", 300, "2025-05-02", ticker="MSFT")
    answer = ask_lane("Compare Apple's and Microsoft's operating cash flow for Q2 FY2025",
                      ("AAPL", "MSFT"))
    assert "AAPL $23,952 million (calculated" in answer.text
    assert "MSFT $200 million (calculated" in answer.text and len(answer.citations) == 4


# ---- when it cannot be calculated ----


@pytest.mark.parametrize("quarter, as_of, missing", [
    ("Q3", date(2025, 6, 1), "2024-09-29 to 2025-06-28"),   # before the nine months were filed
    ("Q4", date(2025, 10, 1), "2024-09-29 to 2025-09-27"),  # before the annual report
])
def test_a_total_not_yet_public_is_named_and_never_used(year, conn, ask_lane, quarter, as_of, missing):
    assert isinstance(_value(conn, quarter, as_of), Abstention)
    answer = ask_lane(f"What was Apple's operating cash flow in {quarter} of fiscal 2025?", as_of=as_of)
    assert (answer.status, answer.numbers) == ("abstained", [])
    assert missing in answer.text and "$" not in answer.text


def test_the_earlier_total_is_missing(add, ask_lane):
    add("Q2", 53_887, "2025-05-02")
    answer = ask_lane("What was Apple's operating cash flow in Q2 of fiscal 2025?")
    assert (answer.status, answer.reason) == ("abstained", "no_data_as_of")
    assert "calculated by subtraction, but the total for 2024-09-29 to 2024-12-28 is missing" in answer.text


def test_a_total_restated_after_the_other_was_filed_is_not_subtracted(year, conn, ask_lane):
    """One total on the new basis minus one on the old is the figure of no quarter."""
    year("Q2", 50_000, "2025-12-01")
    result = _value(conn, "Q2")
    assert isinstance(result, Abstention) and result.reason == "restated_totals"
    assert "restated" in ask_lane("What was Apple's operating cash flow in Q2 of fiscal 2025?").text
    assert _value(conn, "Q2", date(2025, 11, 1)).value == 23_952_000_000  # before the restatement


def test_a_superseded_total_counts_as_restated_until_the_other_is_restated_too(year, conn):
    """The loader links an old value to the new one, and as-of reads then hide the old one."""
    def link(period, new):
        year(period, new, "2025-12-01")
        old_id, new_id = (row[0] for row in conn.execute(
            "SELECT fact_id FROM facts WHERE concept = %s AND period_end = %s ORDER BY knowledge_time",
            (TAG, CALENDAR[period][1])).fetchall())
        supersede(conn, old_id, new_id)

    link("Q2", 50_000)
    assert _value(conn, "Q2").reason == "restated_totals"
    link("Q1", 28_000)
    assert _value(conn, "Q2").value == 22_000_000_000


def test_a_total_filed_again_unchanged_is_no_restatement(year, conn):
    year("Q1", 29_935, "2026-01-30")
    result = _value(conn, "Q2")
    assert isinstance(result, MetricResult) and result.value == 23_952_000_000


def test_totals_in_another_unit_or_from_another_first_day_are_not_subtracted(add, conn):
    add("Q2", 53_887, "2025-05-02")
    add("Q1", 29_935, "2025-01-31", unit="EUR")
    assert isinstance(_value(conn, "Q2"), Abstention)
    add("Q1", 29_935, "2025-02-01", start=date(2024, 10, 1))
    assert _value(conn, "Q2").reason == "non_tiling_periods"


# ---- the agent's tools ----


def test_the_agents_tools_give_the_same_figure_and_say_that_it_is_calculated(year, conn):
    for quarter in ("Q2", "Q3", "Q4"):
        result = lookup_metric(conn, "Apple", METRIC, f"{quarter} FY2025", as_of=AS_OF)
        assert result.value == QUARTERS[quarter] * 1_000_000 and len(result.citations) == 2
        assert "not filed" in result.caveat and " - " in result.computation
        assert result.value == result.totals[0].value - result.totals[1].value
        assert tuple(t.citation for t in result.totals) == result.citations
    assert [t.period for q in ("Q2", "Q3", "Q4") for t in lookup_metric(
        conn, "Apple", METRIC, f"{q} FY2025", as_of=AS_OF).totals] == [
            "6M FY2025", "Q1 FY2025", "9M FY2025", "6M FY2025", "FY2025", "9M FY2025"]
    first = lookup_metric(conn, "Apple", METRIC, "Q1 FY2025", as_of=AS_OF)
    assert first.caveat is None and first.totals == ()  # filed as it is
    (only,) = compare_metrics(conn, ["Apple"], METRIC, "Q2 FY2025", as_of=AS_OF)
    assert only.value == 23_952_000_000 and "not filed" in only.caveat
    with pytest.raises(ToolError, match="2024-09-29 to 2025-06-28"):
        lookup_metric(conn, "Apple", METRIC, "Q3 FY2025", as_of=date(2025, 6, 1))
