"""The numbers lane's defects (HLD §3.4), each as a test that failed before its fix.
Figures are the companies' own; the rows are made here, in the test database."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from us_rag.db import connect_ro
from us_rag.env import repo_root
from us_rag.eval.golden import load_bank
from us_rag.query.metrics import Abstention, derived_ttm, metric_value, q4_value
from us_rag.query.numbers import (
    BARE_YEAR,
    QUARTER_YEAR,
    Period,
    answer_metric,
    as_reported,
    calculation_requested,
    extract_metric_key,
    extract_period,
    read_metrics,
    read_periods,
)
from us_rag.query.router import RouteDecision, classify, scan_entities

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
MAPPINGS = {"revenue": (REVENUE, "USD"), "net_sales": (REVENUE, "USD"),
            "sales": (REVENUE, "USD"), "gross_profit": ("GrossProfit", "USD"),
            "operating_cash_flow": (CASH_FLOW, "USD"), "total_assets": ("Assets", "USD"),
            "net_income": ("NetIncomeLoss", "USD"),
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


def test_year_to_date_values_are_never_taken_for_quarters_in_q4_or_the_trailing_year(add, conn):
    first = CALENDAR["FY"][0]
    for period, value in (("FY", "111482000000"), ("Q1", "29935000000"),
                          ("Q2", "53887000000"), ("Q3", "81754000000")):
        add(CASH_FLOW, period, value, f"A-{period}", start=first)
    q4 = q4_value(conn, "AAPL", "operating_cash_flow", 2025, as_of=AS_OF)
    assert q4.value == 29_728_000_000  # year - nine months (ADR-0026); was once -54,094 million
    assert derived_ttm(conn, "AAPL", "operating_cash_flow", as_of=AS_OF).value == 111_482_000_000


# ---- 4. a comparison without any data said "answered" ----


def test_a_comparison_without_any_data_abstains(add, ask_lane):
    answer = ask_lane("Compare Apple's and Microsoft's total revenue for fiscal year 2025.",
                      ("AAPL", "MSFT")).answer
    assert (answer.status, answer.reason) == ("abstained", "no_data_as_of")
    assert "for Apple" in answer.text and "for Microsoft" in answer.text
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


# ---- several periods in one question: only the first was answered ----


def _labels(question):
    periods, unclear = read_periods(question)
    return [p.label for p in periods], unclear


@pytest.mark.parametrize("words, periods", [
    ("for fiscal 2024 and fiscal 2025", ["FY2024", "FY2025"]),
    ("for fiscal 2025 and fiscal 2024", ["FY2025", "FY2024"]),  # the order asked
    ("in fiscal 2024 and 2025", ["FY2024", "FY2025"]),
    ("for FY2024 and FY2025", ["FY2024", "FY2025"]),
    ("for FY24 and FY2025", ["FY2024", "FY2025"]),
    ("for fiscal 2023, 2024 and 2025", ["FY2023", "FY2024", "FY2025"]),
    ("for fiscal years 2023, 2024, and 2025", ["FY2023", "FY2024", "FY2025"]),
    ("for the 2024 and 2025 fiscal years", ["FY2024", "FY2025"]),
    ("for fiscal 2025 compared to fiscal 2024", ["FY2025", "FY2024"]),
    ("from fiscal 2023 to fiscal 2025", ["FY2023", "FY2024", "FY2025"]),  # and the year between
    ("between fiscal 2023 and 2025", ["FY2023", "FY2024", "FY2025"]),
    ("for Q1 and Q2 of fiscal 2025", ["Q1 FY2025", "Q2 FY2025"]),
    ("for Q1 and Q2 FY2025", ["Q1 FY2025", "Q2 FY2025"]),
    ("for the first and second quarters of fiscal 2025", ["Q1 FY2025", "Q2 FY2025"]),
    ("for Q1 through Q3 of fiscal 2025", ["Q1 FY2025", "Q2 FY2025", "Q3 FY2025"]),
    ("for each quarter of fiscal 2025", ["Q1 FY2025", "Q2 FY2025", "Q3 FY2025", "Q4 FY2025"]),
    ("for Q3 FY2024 and Q3 FY2025", ["Q3 FY2024", "Q3 FY2025"]),
    ("for Q3 of fiscal 2024 and 2025", ["Q3 FY2024", "Q3 FY2025"]),
    ("from Q3 FY2024 to Q1 FY2025", ["Q3 FY2024", "Q4 FY2024", "Q1 FY2025"]),
    ("for fiscal 2025 Q1 and Q2", ["Q1 FY2025", "Q2 FY2025"]),
    ("for FY2024 Q1 and FY2025 Q1", ["Q1 FY2024", "Q1 FY2025"]),
    ("for FY2024 and Q1 FY2025", ["FY2024", "Q1 FY2025"]),
    ("for Q4 and fiscal 2025", ["Q4 FY2025", "FY2025"]),
    ("for fiscal 2025 and its fourth quarter", ["FY2025", "Q4 FY2025"]),
    ("for fiscal 2025 and fiscal 2025", ["FY2025"]),
    # one period; the first two were read as the full year
    ("for Q3 of fiscal 2025", ["Q3 FY2025"]),
    ("for the third quarter of fiscal 2025", ["Q3 FY2025"]),
    ("for the fourth-quarter 2024", ["Q4 FY2024"]),
    ("for fiscal 2024 in its 2025 10-K", ["FY2024"]),
    ("for fiscal 2025's first quarter", ["Q1 FY2025"]),
    ("for 1Q FY2025 and 2Q FY2025", ["Q1 FY2025", "Q2 FY2025"]),
    ("for Q3 FY2025, which ended October 31, 2024", ["Q3 FY2025"]),
    ("for fiscal 2025 (ended January 26, 2025) and fiscal 2024", ["FY2025", "FY2024"]),
    # counted from a named year; the dates are looked up as for any other label
    ("in fiscal 2025 and the prior year", ["FY2025", "FY2024"]),
    ("over the last three years ending with fiscal 2025", ["FY2023", "FY2024", "FY2025"]),
    ("the year before fiscal 2025", ["FY2024"]),
    ("for the first two quarters of fiscal 2025", ["Q1 FY2025", "Q2 FY2025"]),
])
def test_every_named_period_is_read(words, periods):
    assert _labels(f"What was Apple's revenue {words}?") == (periods, None)


@pytest.mark.parametrize("words, periods", [
    ("for the fiscal years ended January 28, 2024 and January 26, 2025",
     [Period(end="2024-01-28", length="year"), Period(end="2025-01-26", length="year")]),
    ("for the 13 weeks ended June 28, 2025", [Period(end="2025-06-28", length="13 weeks")]),
    ("for the six-month period ended March 29, 2025", [Period(end="2025-03-29", length="6 months")]),
    ("for the third quarter ended 28 June 2025", [Period(end="2025-06-28", length="Q3")]),
    ("for the quarter ended June 2025", [Period(end="2025-06", length="quarter")]),
    ("for the period ended 2025-06-28", [Period(end="2025-06-28", length="period")]),
    ("for fiscal 2025, which ended September 27, 2025", [Period("FY2025", "2025-09-27")]),
])
def test_a_period_given_by_its_last_day_keeps_the_day_and_the_length(words, periods):
    assert read_periods(f"What was Apple's revenue {words}?") == (periods, None)


@pytest.mark.parametrize("words, problem", [
    ("in 2024 and fiscal 2025", BARE_YEAR),
    ("in fiscal 2025 and in calendar 2024", BARE_YEAR),
    ("for Q3 2024 and Q3 FY2025", QUARTER_YEAR),
    ("for Q1 and Q2 2024", QUARTER_YEAR),
])
def test_calendar_or_fiscal_is_still_asked(words, problem, ask_lane):
    question = f"What was Apple's revenue {words}?"
    assert read_periods(question)[1] == problem
    answer = ask_lane(question).answer
    assert (answer.status, answer.reason, answer.numbers) == ("clarify", problem, [])


def test_a_quarter_of_one_year_next_to_another_year_is_asked_about(ask_lane):
    # that quarter of both years, or a quarter and a full year?
    answer = ask_lane("What was Apple's revenue for Q3 of fiscal 2024 and fiscal 2025?").answer
    assert answer.status == "clarify" and "quarter" in answer.reason


@pytest.mark.parametrize("words", [
    "for the nine months ended June 28, 2025", "for Q1 and Q2", "last year", "for the first half of fiscal 2025", "for FY2024/25",
    "for the last three quarters of fiscal 2025"])
def test_a_period_that_cannot_be_read_is_never_taken_for_the_full_year(words, ask_lane):
    answer = ask_lane(f"What was Apple's revenue {words}?").answer
    assert (answer.status, answer.numbers) == ("abstained", [])


def test_golden_number_questions_read_as_before(conn):
    checked = 0
    for name in ("factual", "quant"):
        for q in load_bank(repo_root() / "golden" / f"{name}_v0.yaml", name):
            if classify(q.question, scan_entities(conn, q.question)).route == "metric":
                if "ended" not in q.question:  # those give the last day
                    assert _labels(q.question) == ([extract_period(q.question)], None), q.id
                checked += 1
    assert checked >= 18


def test_two_years_give_two_values_each_with_its_citation(add, ask_lane):
    add(REVENUE, "FY", "416161000000", "A-10K")
    add(REVENUE, "Q1", "124300000000", "A-Q1")
    question = "What was Apple's revenue for fiscal 2025 and Q1 of fiscal 2025?"
    outcome = ask_lane(question)
    answer = outcome.answer
    assert outcome.escalate is None and (answer.status, answer.reason) == ("answered", None)
    first = "AAPL's revenue for FY2025 was $416,161 million [A-10K · FY2025 · as-of 2026-03-01]."
    second = "AAPL's revenue for Q1 FY2025 was $124,300 million [A-Q1 · Q1 FY2025 · as-of 2026-03-01]."
    assert answer.text.startswith(f"{first} {second}")
    assert answer.text.count("not investment advice") == 1
    assert answer.citations == ["[A-10K · FY2025 · as-of 2026-03-01]",
                                "[A-Q1 · Q1 FY2025 · as-of 2026-03-01]"]
    assert [n.value for n in answer.numbers] == [416161000000, 124300000000]


def test_a_missing_period_is_named_with_its_reason(add, ask_lane):
    add(REVENUE, "Q1", "124300000000", "A-Q1")
    answer = ask_lane("What was Apple's revenue for Q1, Q2 and Q3 of fiscal 2025?").answer
    assert answer.status == "answered" and len(answer.numbers) == 1
    assert "$124,300 million" in answer.text
    for period in ("Q2 FY2025", "Q3 FY2025"):
        plain = f"{period}: no figure, because the data loaded from filings known as of 2026-03-01"
        assert plain in answer.text
        assert f"{period} no_data_as_of" in answer.reason


def test_no_period_with_data_abstains_and_names_each(add, ask_lane):
    answer = ask_lane("What was Apple's revenue for Q1 and Q2 of fiscal 2025?").answer
    assert (answer.status, answer.numbers, answer.citations) == ("abstained", [], [])
    assert "Q1 of fiscal 2025" in answer.text and "Q2 of fiscal 2025" in answer.text
    assert answer.reason == "Q1 FY2025 no_data_as_of; Q2 FY2025 no_data_as_of"


def test_several_companies_and_several_periods(add, ask_lane):
    add(REVENUE, "FY", "416161000000", "A-10K")
    add(REVENUE, "Q1", "124300000000", "A-Q1")
    answer = ask_lane("Compare Apple's and Microsoft's revenue for Q1 of fiscal 2025 and FY2025.",
                      ("AAPL", "MSFT")).answer
    assert "for Q1 FY2025 — AAPL $124,300 million; MSFT: no data" in answer.text
    assert "for FY2025 — AAPL $416,161 million; MSFT: no data" in answer.text


def test_a_calculation_between_periods_is_still_handed_over(ask_lane):
    for words in ("difference between Apple's revenue in", "growth in Apple's revenue between"):
        outcome = ask_lane(f"What was the {words} fiscal 2024 and fiscal 2025?")
        assert outcome.escalate == "needs_calculation" and outcome.answer.numbers == []


def test_several_periods_stay_in_the_numbers_lane_with_the_agent_on():
    for words in ("fiscal 2024 and fiscal 2025", "Q1 and Q2 of fiscal 2025"):
        question = f"What was Apple's revenue for {words}?"
        assert classify(question, ["AAPL"], multi_step=True).route == "metric"


def test_the_apple_question_on_the_real_database():
    """Read-only. Skipped where the filings are not loaded, as in CI."""
    question = "What was Apple's revenue for fiscal 2024 and fiscal 2025?"
    try:
        real = connect_ro()
    except Exception as error:
        pytest.skip(f"no loaded database: {type(error).__name__}")
    with real:
        try:
            loaded = real.execute("SELECT count(*) FROM facts").fetchone()[0]
        except Exception as error:
            pytest.skip(f"no loaded database: {type(error).__name__}")
        if not loaded:
            pytest.skip("no facts loaded")
        decision = RouteDecision("metric", 0.85, ["AAPL"])
        answer = answer_metric(real, question, decision, AS_OF).answer
    assert [str(n.value) for n in answer.numbers] == ["391035000000", "416161000000"]
    assert (answer.status, len(answer.citations)) == ("answered", 2)


# ---- several metrics in one question: only one was answered ----


@pytest.mark.parametrize("words, names", [
    ("revenue and net income", ["revenue", "net_income"]),
    ("net income and revenue", ["net_income", "revenue"]),  # the order asked
    ("total net sales, gross profit and diluted EPS", ["net_sales", "gross_profit", "diluted_eps"]),
    ("gross margin and gross profit", ["gross_margin", "gross_profit"]),
    ("total assets and liabilities", ["total_assets", "total_liabilities"]),
    ("operating and net income", ["operating_income", "net_income"]),
    ("gross, operating and net profit", ["gross_profit", "operating_income", "net_income"]),
    ("total assets and stockholders' equity", ["total_assets", "stockholders_equity"]),
    # a name inside a longer name counts once, as the longer one
    ("cost of revenue", ["cost_of_revenue"]),
    ("cost of sales and sales", ["cost_of_revenue", "sales"]),
    ("gross profit margin", ["gross_margin"]),
    ("diluted net income per share", ["diluted_eps"]),
    # two names for one metric count once; net sales and revenue are two metrics (Walmart)
    ("revenue and revenues", ["revenue"]),
    ("total net sales and revenues", ["revenue"]),  # the name of one line
    ("net sales and total revenue", ["net_sales", "revenue"]),
    ("total revenue (sales to customers)", ["revenue"]),
])
def test_every_named_metric_is_read(words, names):
    assert [key for key, _ in read_metrics(f"What were Apple's {words} for fiscal 2025?")] == names


@pytest.mark.parametrize("words, expected", [
    ("revenue and free cash flow", [("revenue", "revenue"), (None, "free cash flow")]),
    ("deferred revenue", [(None, "deferred revenue")]),
    ("revenue and profit", [("revenue", "revenue"), (None, "profit")]),
    ("net income and basic earnings per share",
     [("net_income", "net income"), (None, "basic earnings per share")]),
])
def test_a_metric_that_is_not_held_is_read_as_such(words, expected):
    assert read_metrics(f"What were Apple's {words} for fiscal 2025?") == expected


def test_words_that_only_contain_a_metric_name_are_not_metrics():
    question = "What was Apple's revenue on its income statement, in the earnings release?"
    assert read_metrics(question) == [("revenue", "revenue")]


def test_two_metrics_give_two_values_each_with_its_citation(add, ask_lane):
    add(REVENUE, "FY", "416161000000", "A-10K")
    add("NetIncomeLoss", "FY", "112010000000", "A-10K")
    outcome = ask_lane("What were Apple's revenue and net income for fiscal 2025?")
    answer, cite = outcome.answer, "[A-10K · FY2025 · as-of 2026-03-01]"
    assert outcome.escalate is None and (answer.status, answer.reason) == ("answered", None)
    assert answer.text.startswith(f"AAPL's revenue for FY2025 was $416,161 million {cite}. "
                                  f"AAPL's net income for FY2025 was $112,010 million {cite}. ")
    assert answer.citations == [cite]
    assert [n.metric_key for n in answer.numbers] == ["revenue", "net_income"]


def test_metrics_and_periods_give_every_combination_metric_by_metric(add, ask_lane):
    for concept in (REVENUE, "NetIncomeLoss"):
        for period in ("Q1", "Q2"):
            add(concept, period, "1000000000", f"A-{period}")
    answer = ask_lane("What were Apple's revenue and net income for Q1 and Q2 of fiscal 2025?").answer
    assert [(n.metric_key, n.citation.period) for n in answer.numbers] == [
        ("revenue", "Q1 FY2025"), ("revenue", "Q2 FY2025"),
        ("net_income", "Q1 FY2025"), ("net_income", "Q2 FY2025")]


def test_a_metric_without_data_is_named_with_its_reason(add, ask_lane):
    add(REVENUE, "FY", "416161000000", "A-10K")
    outcome = ask_lane("What were Apple's revenue, net income and free cash flow for fiscal 2025?")
    answer = outcome.answer
    assert answer.status == "answered" and len(answer.numbers) == 1
    assert "net income for FY2025: no figure, because the data loaded from" in answer.text
    assert "free cash flow: no figure, because it is not one of the figures" in answer.text
    assert answer.reason == "net income FY2025 no_data_as_of; free cash flow unmapped_metric"


def test_no_metric_with_data_abstains_and_names_each(add, ask_lane):
    answer = ask_lane("What were Apple's revenue and net income for fiscal 2025?").answer
    assert (answer.status, answer.numbers, answer.citations) == ("abstained", [], [])
    assert "revenue for FY2025: no figure" in answer.text
    assert "net income for FY2025: no figure" in answer.text


def test_a_metric_that_is_not_held_is_never_answered_with_another(add, ask_lane):
    add(REVENUE, "FY", "416161000000", "A-10K")
    answer = ask_lane("What was Apple's deferred revenue for fiscal 2025?").answer
    assert (answer.status, answer.reason) == ("abstained", "unmapped_metric")
    assert "deferred revenue" in answer.text and "416" not in answer.text


@pytest.mark.parametrize("words", [
    "net income as a share of revenue", "net income as a fraction of revenue",
    "revenue minus cost of revenue", "revenue less cost of revenue", "net income divided by revenue",
    "ratio of net income to revenue", "difference between revenue and net income",
    "net income margin"])
def test_a_relationship_between_metrics_is_still_a_calculation(words, ask_lane):
    outcome = ask_lane(f"What was Apple's {words} for fiscal 2025?")
    assert outcome.escalate == "needs_calculation" and outcome.answer.numbers == []


def test_golden_number_questions_name_the_same_metric_as_before(conn):
    for name in ("factual", "quant"):
        for q in load_bank(repo_root() / "golden" / f"{name}_v0.yaml", name):
            if classify(q.question, scan_entities(conn, q.question)).route == "metric":
                key = "net_sales" if q.id == "Q01" else extract_metric_key(q.question)
                assert [k for k, _ in read_metrics(q.question)] == [key], q.id


def test_several_metrics_stay_in_the_numbers_lane_with_the_agent_on():
    question = "What were Apple's revenue and net income for fiscal 2025?"
    assert classify(question, ["AAPL"], multi_step=True).route == "metric"


# ---- reasons in plain words ----

INTERNAL = ("fiscal_calendars", "U8", "U13", "_", "mapping", "company 1", "GrossProfit",
            "NetIncome", "NetCash", "abstain", "legs", "preliminary/")


@pytest.mark.parametrize("question, tickers, reason, plain", [
    ("What was Apple's revenue for fiscal 2031?", ["AAPL"], "unresolved_period",
     "fiscal 2031 is not in the loaded calendar for Apple"),
    ("What was Apple's revenue for Q4 FY2031?", ["AAPL"], "unresolved_period",
     "Q4 of fiscal 2031 is not in the loaded calendar for Apple"),
    ("What was Apple's net income for fiscal 2025?", ["AAPL"], "no_data_as_of",
     "the data loaded from filings known as of 2026-03-01 has no net income for Apple for"
     " fiscal 2025"),
    ("What was Apple's operating cash flow for Q2 FY2025?", ["AAPL"], "no_data_as_of",
     "filings known as of 2026-03-01 give Apple's operating cash flow only for 2024-09-29 to"
     " 2025-03-29, not for Q2 of fiscal 2025 alone"),
    ("What was Apple's operating cash flow for Q4 FY2025?", ["AAPL"], "insufficient_data",
     "Q4 of fiscal 2025 is not reported on its own"),
    ("What was Apple's diluted EPS for Q4 FY2025?", ["AAPL"], "non_additive",
     "cannot be computed from the other quarters"),
    ("What was Apple's gross margin for fiscal 2025?", ["AAPL"], "no_data_as_of",
     "gross margin needs both gross profit and revenue"),
    ("What was JPMorgan's gross profit for fiscal 2025?", ["JPM"], "no_comparable_mapping",
     "JPMorgan does not report a comparable gross profit"),
    ("What was Apple's operating income for fiscal 2025?", ["AAPL"], "unmapped_metric",
     "operating income is not one of the figures"),
    ("Compare Apple's and Microsoft's gross margin for fiscal 2025.", ["AAPL", "MSFT"],
     "no_data_as_of", "does not have both for Microsoft for fiscal 2025"),
    ("Compare Apple's and Microsoft's revenue for fiscal 2031.", ["AAPL", "MSFT"],
     "unresolved_period", "fiscal 2031 is not in the loaded calendar for Microsoft"),
])
def test_reasons_are_plain_and_the_original_is_kept(
        add, conn, company_id, ask_lane, question, tickers, reason, plain):
    add(CASH_FLOW, "Q2", "53887000000", "A-Q2", start=CALENDAR["FY"][0])
    conn.execute("INSERT INTO metric_mappings (metric_key, company_id, us_gaap_tag, unit,"
                 " comparable, provenance) VALUES ('gross_profit', %s, NULL, 'USD', false,"
                 " 'banks have no gross profit — abstain, never compute')", (company_id("JPM"),))
    for period, (start, end) in CALENDAR.items():
        conn.execute("INSERT INTO fiscal_calendars (company_id, fiscal_year, fiscal_period,"
                     " period_start, period_end) VALUES (%s, 2025, %s, %s, %s)"
                     " ON CONFLICT DO NOTHING", (company_id("JPM"), period, start, end))
    outcome = ask_lane(question, tickers)
    assert (outcome.answer.status, outcome.answer.reason) == ("abstained", reason)
    assert plain in outcome.answer.text
    assert not [word for word in INTERNAL if word in outcome.answer.text]
    assert outcome.missing and {m.reason for m in outcome.missing} == {reason}
    if reason == "unresolved_period":
        assert "fiscal_calendars" in outcome.missing[0].detail  # for the trace


def test_caveats_are_plain_and_a_missing_company_has_its_reason(add, conn, company_id, ask_lane):
    add(REVENUE, "FY", "416161000000", "A-10K")
    question = "Compare Apple's and Microsoft's revenue for fiscal 2025."
    answer = ask_lane(question, ("AAPL", "MSFT")).answer
    assert "MSFT: no data, because the data loaded from filings" in answer.text
    assert "not every company has a comparable figure" in answer.text
    conn.execute("INSERT INTO metric_mappings (metric_key, company_id, us_gaap_tag, unit,"
                 " comparable, provenance) VALUES ('revenue', %s, %s, 'USD', false,"
                 " 'JPM total net revenue; answer must caveat')", (company_id("AAPL"), REVENUE))
    answer = ask_lane("What was Apple's revenue for fiscal 2025?").answer
    assert "not directly comparable with other companies" in answer.text
    assert "must caveat" not in answer.text and "must caveat" in answer.reason


def test_the_routers_reasons_carry_no_internal_codes():
    for question, tickers in [
            ("What is Apple's CUSIP number?", ["AAPL"]), ("What is Apple's stock price?", ["AAPL"]),
            ("What did Apple say on its earnings call?", ["AAPL"]),
            ("What was Apple's revenue in Germany?", ["AAPL"]),
            ("What was Tesla's revenue?", []), ("Compare Apple's revenue to Tesla's.", ["AAPL"]),
            ("Which of Walmart's suppliers also supply Costco?", ["WMT", "COST"])]:
        decision = classify(question, tickers)
        assert decision.route in ("unanswerable", "clarify", "graph")
        assert not re.search(r"\bU\d|\bM\d|\blegs?\b|ingested|modeled|_", decision.reason)
