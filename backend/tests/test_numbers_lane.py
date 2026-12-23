"""The numbers lane's defects (HLD §3.4), each as a test that failed before its fix.
Figures are the companies' own; the rows are made here, in the test database."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from us_rag.query.metrics import Abstention, derived_ttm, metric_value, q4_value
from us_rag.query.numbers import (
    answer_metric,
    as_reported,
    calculation_requested,
    extract_metric_key,
)
from us_rag.query.router import RouteDecision

AS_OF = date(2026, 3, 1)
REVENUE = "RevenueFromContractWithCustomerExcludingAssessedTax"
CASH_FLOW = "NetCashProvidedByUsedInOperatingActivities"
CALENDAR = {  # Apple, fiscal year 2025
    "FY": (date(2024, 9, 29), date(2025, 9, 27)),
    "Q1": (date(2024, 9, 29), date(2024, 12, 28)),
    "Q2": (date(2024, 12, 29), date(2025, 3, 29)),
    "Q3": (date(2025, 3, 30), date(2025, 6, 28)),
    "Q4": (date(2025, 6, 29), date(2025, 9, 27)),
}
MAPPINGS = {"revenue": (REVENUE, "USD"), "gross_profit": ("GrossProfit", "USD"),
            "operating_cash_flow": (CASH_FLOW, "USD"), "total_assets": ("Assets", "USD"),
            "diluted_eps": ("EarningsPerShareDiluted", "USD/shares")}


@pytest.fixture
def add(conn, company_id):
    """add(concept, period, value, accession, start=...) stores one Apple fact for a period.
    `start` replaces the calendar's first day, as in a year-to-date row."""
    for metric, (tag, unit) in MAPPINGS.items():
        conn.execute("INSERT INTO metric_mappings (metric_key, us_gaap_tag, unit)"
                     " VALUES (%s, %s, %s)", (metric, tag, unit))
    for ticker in ("AAPL", "MSFT"):
        for period, (start, end) in CALENDAR.items():
            conn.execute(
                "INSERT INTO fiscal_calendars (company_id, fiscal_year, fiscal_period,"
                " period_start, period_end) VALUES (%s, 2025, %s, %s, %s)"
                " ON CONFLICT (company_id, fiscal_year, fiscal_period) DO UPDATE"
                " SET period_start = EXCLUDED.period_start, period_end = EXCLUDED.period_end",
                (company_id(ticker), period, start, end))

    def store(concept, period, value, accession, *, start=None, unit="USD", instant=False):
        first, last = CALENDAR[period]
        known = datetime(2025, 11, 1, tzinfo=timezone.utc)
        conn.execute(
            "INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime)"
            " VALUES (%s, %s, '10-Q', %s, %s) ON CONFLICT (accession) DO NOTHING",
            (accession, company_id("AAPL"), known.date(), known))
        conn.execute(
            "INSERT INTO facts (company_id, concept, value, unit, period_start, period_end,"
            " period_kind, knowledge_time, accession, source)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, '10-Q')",
            (company_id("AAPL"), concept, Decimal(value), unit,
             None if instant else (start or first), last,
             "instant" if instant else "duration", known, accession))

    return store


@pytest.fixture
def ask_lane(conn):
    def call(question, tickers=("AAPL",)):
        return answer_metric(conn, question, RouteDecision("metric", 0.85, list(tickers)), AS_OF)
    return call


# ---- 1. gross margin was "$0 million" without a citation ----


def test_gross_margin_is_a_percentage_that_cites_both_filings(add, ask_lane):
    add("GrossProfit", "FY", "195201000000", "A-GP")
    add(REVENUE, "FY", "416161000000", "A-REV")
    outcome = ask_lane("What was Apple's gross margin for fiscal year 2025?")
    assert outcome.escalate is None and outcome.answer.status == "answered"
    assert "was 46.9% [" in outcome.answer.text and "$" not in outcome.answer.text
    assert outcome.answer.citations == ["[A-GP · FY2025 · as-of 2026-03-01]",
                                        "[A-REV · FY2025 · as-of 2026-03-01]"]
    assert all(c in outcome.answer.text for c in outcome.answer.citations)


def test_a_filing_that_holds_both_inputs_is_cited_once(add, ask_lane):
    add("GrossProfit", "FY", "195201000000", "A-10K")
    add(REVENUE, "FY", "416161000000", "A-10K")
    answer = ask_lane("What was Apple's gross margin for fiscal year 2025?").answer
    assert answer.citations == ["[A-10K · FY2025 · as-of 2026-03-01]"]


def test_ratios_have_one_decimal_and_other_units_are_unchanged():
    assert as_reported(Decimal("0.4690516"), "ratio") == "46.9%"
    assert as_reported(Decimal("416161000000"), "USD") == "$416,161 million"
    assert as_reported(Decimal("13.64"), "USD/shares") == "$13.64 per share"


def test_gross_profit_margin_means_gross_margin():
    assert extract_metric_key("Apple's gross profit margin for FY2025") == "gross_margin"
    assert extract_metric_key("Apple's gross profit for FY2025") == "gross_profit"


# ---- 2. "revenue growth" was answered with revenue ----


@pytest.mark.parametrize("question", [
    "What was Apple's revenue growth for fiscal year 2025?",
    "How fast did Apple's revenue grow in fiscal 2025?",
    "How much did Apple's net income change in fiscal 2025?",
    "What was the CAGR of Apple's revenue to fiscal year 2025?",
    "What was the ratio of Apple's net income to its revenue in fiscal 2025?",
    "What was Apple's net income margin for fiscal year 2025?",
    "What was Apple's operating margin for fiscal year 2025?",
])
def test_a_calculation_is_handed_over_and_never_answered_with_the_plain_figure(
        add, ask_lane, question):
    add(REVENUE, "FY", "416161000000", "A-10K")
    outcome = ask_lane(question)
    assert outcome.escalate == "needs_calculation"
    answer = outcome.answer
    assert (answer.status, answer.reason) == ("abstained", "needs_calculation")
    assert "calculation" in answer.text and "416" not in answer.text
    assert answer.numbers == [] and answer.citations == []


def test_calculation_also_covers_comparisons(add, ask_lane):
    outcome = ask_lane("How much more revenue did Apple have than Microsoft in fiscal 2025?",
                       ("AAPL", "MSFT"))
    assert outcome.escalate == "needs_calculation"


@pytest.mark.parametrize("question", [
    "What was Apple's total net sales for fiscal year 2025?",
    "What was Apple's gross margin for fiscal year 2025?",
    "What was Apple's gross profit margin for fiscal year 2025?",
    "Compare Apple's and Microsoft's total revenue for fiscal year 2025.",
    "What was Microsoft's diluted earnings per share for fiscal year 2025?",
])
def test_plain_figures_are_not_calculations(question):
    assert not calculation_requested(question)


# ---- 3. a year-to-date value was returned under a quarter label ----


def test_a_year_to_date_value_never_answers_for_the_quarter(add, conn, ask_lane):
    add(CASH_FLOW, "Q2", "53887000000", "A-Q2", start=CALENDAR["FY"][0])  # 26 weeks
    result = metric_value(conn, "AAPL", "operating_cash_flow", "Q2 FY2025", as_of=AS_OF)
    assert isinstance(result, Abstention) and result.reason == "no_data_as_of"
    assert "2024-09-29 to 2025-03-29" in result.detail  # says what the filings do report
    answer = ask_lane("What was Apple's operating cash flow for Q2 FY2025?").answer
    assert answer.status == "abstained" and "53,887" not in answer.text


def test_the_quarter_is_chosen_when_both_periods_are_reported(add, conn):
    add(REVENUE, "Q2", "219659000000", "A-Q2", start=CALENDAR["FY"][0])
    add(REVENUE, "Q2", "95359000000", "A-Q2")
    assert metric_value(conn, "AAPL", "revenue", "Q2 FY2025", as_of=AS_OF).value == 95359000000


def test_a_full_year_is_not_a_fourth_quarter_nor_the_reverse(add, conn):
    add(REVENUE, "FY", "416161000000", "A-10K")
    q4 = metric_value(conn, "AAPL", "revenue", "Q4 FY2025", as_of=AS_OF)
    assert isinstance(q4, Abstention)
    add("GrossProfit", "Q4", "48341000000", "A-8K")
    fy = metric_value(conn, "AAPL", "gross_profit", "FY2025", as_of=AS_OF)
    assert isinstance(fy, Abstention)


def test_a_start_date_a_few_days_off_the_calendar_is_still_the_same_period(add, conn):
    add(REVENUE, "Q2", "95359000000", "A-Q2", start=date(2025, 1, 1))
    assert metric_value(conn, "AAPL", "revenue", "Q2 FY2025", as_of=AS_OF).value == 95359000000


def test_balance_sheet_values_have_no_start_date(add, conn):
    add("Assets", "Q2", "331233000000", "A-Q2", instant=True)
    assert metric_value(conn, "AAPL", "total_assets", "Q2 FY2025", as_of=AS_OF).value \
        == 331233000000


def test_q4_and_trailing_year_are_not_computed_from_year_to_date_values(add, conn):
    first = CALENDAR["FY"][0]
    for period, value in (("FY", "111482000000"), ("Q1", "29935000000"),
                          ("Q2", "53887000000"), ("Q3", "81754000000")):
        add(CASH_FLOW, period, value, f"A-{period}", start=first)
    q4 = q4_value(conn, "AAPL", "operating_cash_flow", 2025, as_of=AS_OF)
    assert isinstance(q4, Abstention)  # was -54,094 million
    assert isinstance(derived_ttm(conn, "AAPL", "operating_cash_flow", as_of=AS_OF), Abstention)


# ---- 4. a comparison without any data said "answered" ----


def test_a_comparison_without_any_data_abstains(add, ask_lane):
    answer = ask_lane("Compare Apple's and Microsoft's total revenue for fiscal year 2025.",
                      ("AAPL", "MSFT")).answer
    assert (answer.status, answer.reason) == ("abstained", "no_data_as_of")
    assert "AAPL" in answer.text and "MSFT" in answer.text
    assert answer.numbers == [] and answer.citations == []


def test_a_comparison_with_one_company_missing_still_answers(add, ask_lane):
    add(REVENUE, "FY", "416161000000", "A-10K")
    answer = ask_lane("Compare Apple's and Microsoft's total revenue for fiscal year 2025.",
                      ("AAPL", "MSFT")).answer
    assert answer.status == "answered"
    assert "AAPL $416,161 million" in answer.text and "MSFT: no data" in answer.text


# ---- 5. a computed fourth quarter cited one filing ----


def test_a_computed_fourth_quarter_cites_all_four_inputs(add, conn, ask_lane):
    for period, value in (("FY", "416161000000"), ("Q1", "124300000000"),
                          ("Q2", "95359000000"), ("Q3", "94036000000")):
        add(REVENUE, period, value, f"A-{period}")
    answer = ask_lane("What was Apple's revenue for Q4 FY2025?").answer
    assert "$102,466 million" in answer.text
    assert answer.citations == [
        "[A-FY · FY2025 · as-of 2026-03-01]", "[A-Q1 · Q1 FY2025 · as-of 2026-03-01]",
        "[A-Q2 · Q2 FY2025 · as-of 2026-03-01]", "[A-Q3 · Q3 FY2025 · as-of 2026-03-01]"]
    assert all(c in answer.text for c in answer.citations)
    result = q4_value(conn, "AAPL", "revenue", 2025, as_of=AS_OF)
    assert result.citation.accession == "A-FY"  # the existing field keeps its meaning
    assert [i.citation.accession for i in result.inputs] == ["A-FY", "A-Q1", "A-Q2", "A-Q3"]


def test_a_reported_fourth_quarter_cites_its_own_filing(add, ask_lane):
    add(REVENUE, "Q4", "102466000000", "A-8K")
    answer = ask_lane("What was Apple's revenue for Q4 FY2025?").answer
    assert answer.citations == ["[A-8K · Q4 FY2025 · as-of 2026-03-01]"]


# ---- found on the way: a fourth quarter outside the calendar raised an error ----


def test_a_fourth_quarter_outside_the_calendar_abstains(add, ask_lane):
    answer = ask_lane("What was Apple's revenue for Q4 FY2031?").answer
    assert (answer.status, answer.reason) == ("abstained", "unresolved_period")
