"""The numbers lane answers only when it can account for every word of the question.

Each question here was once answered with a wrong or silently partial figure, or stands beside
one that was. The figures are the companies' own, in millions of dollars; the metric registry is
the reviewed file (fixtures/metric_mappings.yaml), loaded as it is."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
import small_corpus

from us_rag.models.base import ModelBadReply, ModelSet
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query import router
from us_rag.query.ask import ask
from us_rag.query.metrics import resolve_mapping, seed_metric_mappings
from us_rag.query.numbers import answer_metric, read_question
from us_rag.query.router import RouteDecision, classify, scan_entities
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter

AS_OF = date(2026, 3, 1)
CALENDAR = {
    ("AAPL", "FY2024"): ("2023-10-01", "2024-09-28"), ("AAPL", "FY2025"): ("2024-09-29", "2025-09-27"),
    ("AAPL", "Q1 FY2025"): ("2024-09-29", "2024-12-28"),
    ("AAPL", "Q2 FY2025"): ("2024-12-29", "2025-03-29"),
    ("AAPL", "Q3 FY2025"): ("2025-03-30", "2025-06-28"),
    ("AAPL", "Q4 FY2025"): ("2025-06-29", "2025-09-27"),
    ("MSFT", "FY2024"): ("2023-07-01", "2024-06-30"), ("MSFT", "FY2025"): ("2024-07-01", "2025-06-30"),
    ("MSFT", "Q1 FY2025"): ("2024-07-01", "2024-09-30"),
    ("MSFT", "Q2 FY2025"): ("2024-10-01", "2024-12-31"),
    ("MSFT", "Q3 FY2025"): ("2025-01-01", "2025-03-31"),
    ("MSFT", "Q4 FY2025"): ("2025-04-01", "2025-06-30"),
    ("NVDA", "FY2024"): ("2023-01-30", "2024-01-28"), ("NVDA", "FY2025"): ("2024-01-29", "2025-01-26"),
    ("WMT", "FY2024"): ("2023-02-01", "2024-01-31"), ("WMT", "FY2025"): ("2024-02-01", "2025-01-31"),
    ("COST", "FY2024"): ("2023-09-04", "2024-09-01"), ("COST", "FY2025"): ("2024-09-02", "2025-08-31"),
    ("DE", "FY2025"): ("2024-10-28", "2025-11-02"), ("CAT", "FY2025"): ("2025-01-01", "2025-12-31"),
    ("XOM", "FY2024"): ("2024-01-01", "2024-12-31"), ("JNJ", "FY2025"): ("2024-12-30", "2025-12-28"),
    ("JPM", "FY2024"): ("2024-01-01", "2024-12-31"),
}
FACTS = {
    ("AAPL", "revenue"): {"FY2024": 391_035, "FY2025": 416_161, "Q1 FY2025": 124_300,
                          "Q2 FY2025": 95_359, "Q3 FY2025": 94_036},
    ("AAPL", "net_income"): {"FY2024": 93_736, "FY2025": 112_010, "Q3 FY2025": 23_434},
    ("AAPL", "total_assets"): {"FY2025": 359_241, "Q3 FY2025": 331_495},
    ("AAPL", "gross_profit"): {"FY2025": 195_201},
    ("MSFT", "revenue"): {"FY2024": 245_122, "FY2025": 281_724, "Q1 FY2025": 65_585,
                          "Q2 FY2025": 69_632, "Q3 FY2025": 70_066},
    ("NVDA", "revenue"): {"FY2024": 60_922, "FY2025": 130_497},
    ("NVDA", "net_income"): {"FY2025": 72_880}, ("NVDA", "gross_profit"): {"FY2025": 97_858},
    ("WMT", "revenue"): {"FY2024": 648_125, "FY2025": 680_985},
    ("WMT", "net_sales"): {"FY2024": 642_637, "FY2025": 674_538},
    ("COST", "revenue"): {"FY2024": 254_453, "FY2025": 275_235},
    ("DE", "revenue"): {"FY2025": 45_684}, ("CAT", "revenue"): {"FY2025": 67_589},
    ("XOM", "revenue"): {"FY2024": 349_585}, ("JNJ", "revenue"): {"FY2025": 94_193},
    ("JPM", "net_income"): {"FY2024": 58_471},
}


@pytest.fixture
def lane(conn, company_id):
    """lane(question) -> (route, outcome): the rules of the router, then the numbers lane. The
    outcome is None when the question goes elsewhere."""
    seed_metric_mappings(conn, commit=False)
    known = datetime(2026, 2, 1, tzinfo=timezone.utc)
    for (ticker, label), (first, last) in CALENDAR.items():
        conn.execute(
            "INSERT INTO fiscal_calendars (company_id, fiscal_year, fiscal_period, period_start,"
            " period_end) VALUES (%s, %s, %s, %s, %s)"
            " ON CONFLICT (company_id, fiscal_year, fiscal_period) DO UPDATE"
            " SET period_start = EXCLUDED.period_start, period_end = EXCLUDED.period_end",
            (company_id(ticker), int(label[-4:]), label.split()[0][:2], first, last))
    for (ticker, metric), values in FACTS.items():
        conn.execute(
            "INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime)"
            " VALUES (%s, %s, '10-K', %s, %s) ON CONFLICT DO NOTHING",
            (f"{ticker}-FILING", company_id(ticker), known.date(), known))
        tag = resolve_mapping(conn, metric, company_id(ticker), AS_OF).us_gaap_tag
        for label, millions in values.items():
            first, last = CALENDAR[ticker, label]
            instant = metric == "total_assets"
            conn.execute(
                "INSERT INTO facts (company_id, concept, value, unit, period_start, period_end,"
                " period_kind, knowledge_time, accession, source)"
                " VALUES (%s, %s, %s, 'USD', %s, %s, %s, %s, %s, '10-K')",
                (company_id(ticker), tag, Decimal(millions) * 1_000_000, None if instant else first,
                 last, "instant" if instant else "duration", known, f"{ticker}-FILING"))

    def run(question):
        decision = classify(question, scan_entities(conn, question))
        outcome = answer_metric(conn, question, decision, AS_OF) if decision.route == "metric" else None
        return decision, outcome

    return run


def _millions(answer):
    return [int(n.value / 1_000_000) for n in answer.numbers]


# ---- 1. what is answered: the figure, and the period it is for ----

ANSWERED = [
    # periods given by their last day
    ("What was Apple's net income for the 13 weeks ended June 28, 2025?", [23_434], ["Q3 FY2025"]),
    ("What was Apple's revenue for the period ended June 28, 2025?", [94_036], ["Q3 FY2025"]),
    ("What was Apple's revenue for the three months ended June 28, 2025?", [94_036], ["Q3 FY2025"]),
    ("What was Apple's total assets for the period ended June 28, 2025?", [331_495], ["Q3 FY2025"]),
    ("In the fiscal year ended September 27, 2025, what was Apple's revenue?", [416_161], ["FY2025"]),
    ("What was JPMorgan's net income for the year ended December 31, 2024?", [58_471], ["FY2024"]),
    # every period of the list
    ("What was Apple's revenue in fiscal 2025 and the prior year?", [416_161, 391_035],
     ["FY2025", "FY2024"]),
    ("What was Apple's revenue in fiscal 2025 and the year before?", [416_161, 391_035],
     ["FY2025", "FY2024"]),
    ("What was Apple's revenue in fiscal 2025 compared with the previous year?", [416_161, 391_035],
     ["FY2025", "FY2024"]),
    ("What was Apple's revenue the year before fiscal 2025?", [391_035], ["FY2024"]),
    ("What was Apple's revenue over the last three years ending with fiscal 2025?",
     [391_035, 416_161], ["FY2024", "FY2025", "FY2023"]),
    ("What was Microsoft's revenue in the past two years to fiscal 2025?", [245_122, 281_724],
     ["FY2024", "FY2025"]),
    # each name has its own figure
    ("What were Walmart's net sales for fiscal 2025?", [674_538], ["net sales for FY2025"]),
    ("What were Walmart's sales for fiscal 2025?", [674_538], ["sales for FY2025"]),
    ("What was Walmart's total revenue for fiscal 2025?", [680_985], ["revenue for FY2025"]),
    ("What were Walmart's net sales and total revenue for fiscal 2025?", [674_538, 680_985],
     ["net sales", "revenue"]),
    ("What were Apple's net sales for fiscal 2025?", [416_161], ["net sales for FY2025"]),
    ("What were Johnson & Johnson's sales for fiscal 2025?", [94_193], ["sales for FY2025"]),
    ("What were Johnson and Johnson's sales for fiscal 2025?", [94_193], ["sales for FY2025"]),
    ("What were Deere's net sales and revenues for fiscal 2025?", [45_684], ["revenue for FY2025"]),
    ("What were Caterpillar's total sales and revenues for fiscal 2025?", [67_589],
     ["revenue for FY2025"]),
    ("What was ExxonMobil's total revenue for fiscal 2024?", [349_585], ["FY2024"]),
    # two companies side by side
    ("Compare Apple and Microsoft revenue for Q4 FY2025", [102_466, 76_441], ["AAPL", "MSFT"]),
    ("Did Apple make more revenue than Microsoft in fiscal 2025?", [416_161, 281_724],
     ["AAPL", "MSFT"]),
    # a sentence in capitals has no meaningful capitals
    ("WHAT WAS APPLE'S REVENUE FOR FISCAL 2025?", [416_161], ["FY2025"]),
]


@pytest.mark.parametrize("question, millions, shows", ANSWERED)
def test_a_question_understood_in_full_is_answered(lane, question, millions, shows):
    decision, outcome = lane(question)
    assert decision.route == "metric", decision.reason
    assert (outcome.answer.status, _millions(outcome.answer)) == ("answered", millions)
    assert all(part in outcome.answer.text for part in shows), outcome.answer.text


def test_a_year_that_is_not_held_is_named_in_the_answer(lane):
    _, outcome = lane("What was Apple's revenue over the last three years ending with fiscal 2025?")
    assert [m.reason for m in outcome.missing] == ["unresolved_period"]
    assert "FY2023: no figure, because" in outcome.answer.text


def test_gross_margins_of_two_companies_side_by_side(lane):
    _, outcome = lane("Compare Apple and NVIDIA gross margin for fiscal 2025")
    assert outcome.answer.status == "answered"
    assert "AAPL 46.9%; NVDA 75.0%" in outcome.answer.text
    assert len(outcome.answer.citations) >= 2


# ---- 2. a metric that is not held is named beside one that is ----


@pytest.mark.parametrize("question, millions, absent", [
    ("What was Apple's revenue and headcount in fiscal 2025?", [416_161], "headcount"),
    ("What was Apple's revenue and share buybacks in fiscal 2025?", [416_161], "share buybacks"),
    ("What was Apple's net income and depreciation for fiscal 2025?", [112_010], "depreciation"),
    ("What was Apple's revenue, net income, and cash in fiscal 2025?", [416_161, 112_010], "cash"),
])
def test_what_is_not_held_is_said_beside_what_is(lane, question, millions, absent):
    _, outcome = lane(question)
    assert (outcome.answer.status, _millions(outcome.answer)) == ("answered", millions)
    assert f"{absent}: no figure, because" in outcome.answer.text
    assert [m.reason for m in outcome.missing] == ["unmapped_metric"]


def test_both_kinds_of_eps_are_two_metrics():
    read = read_question("What was Apple's EPS, basic and diluted, for fiscal 2025?")
    assert [key for key, _ in read.metrics] == [None, "diluted_eps"]


# ---- 3. a period that cannot be resolved ----


@pytest.mark.parametrize("words, named", [
    ("for the six-month period ended March 29, 2025", "6 months"),
    ("for the month ended September 27, 2025", "1 month"),
    ("for the week ended September 27, 2025", "1 week"),
    ("for 9M FY2025", "9M"), ("for 1H FY2025", "1H"), ("for 6M FY2025", "6M"),
    ("for H1 FY2025", "H1"), ("for the nine months of fiscal 2025", "nine months"),
    ("for the year ended December 31, 2024", "2024-12-31"),
    ("in fiscal 2025 versus last year", "last year"), ("before fiscal 2025", "before"),
    ("since fiscal 2025", "since"), ("through Q3 of fiscal 2025", "through"),
    ("for the period ended September 27, 2025", "2025-09-27"),  # the quarter and the year end then
])
def test_a_period_that_is_not_understood_is_named_and_nothing_is_answered(lane, words, named):
    decision, outcome = lane(f"What was Apple's revenue {words}?")
    assert decision.route == "metric", decision.reason
    assert (outcome.answer.status, outcome.answer.reason) == ("abstained", "unresolved_period")
    assert outcome.answer.numbers == [] and named in outcome.answer.text


@pytest.mark.parametrize("company", ["Microsoft", "NVIDIA", "Apple", "Walmart", "Costco"])
def test_a_calendar_year_is_not_the_fiscal_year_nearest_to_it(lane, company):
    _, outcome = lane(f"What was {company}'s revenue for the year ended December 31, 2024?")
    assert (outcome.answer.status, outcome.answer.reason) == ("abstained", "unresolved_period")
    assert "the nearest are fiscal" in outcome.answer.text and not outcome.answer.numbers


# ---- 3b. questions that once ended with "couldn't pin down the metric, period, or company" ----


@pytest.mark.parametrize("question, figures, label", [
    ("What was Apple's revenue for the quarter ended June 28, 2025 in fiscal 2025?", [94_036], "Q3 FY2025"),
    ("What was Apple's revenue for the third quarter ended June 28, 2025 of fiscal 2025?", [94_036],
     "Q3 FY2025"),
    ("What was Apple's revenue for the year ended September 27, 2025, fiscal 2025?", [416_161], "FY2025"),
    # the calendar decides: this quarter ended in 2024 and lies in fiscal 2025
    ("What was Microsoft's revenue for the quarter ended December 31, 2024 in fiscal 2025?", [69_632],
     "Q2 FY2025"),
])
def test_a_period_named_twice_is_one_period(lane, question, figures, label):
    decision, outcome = lane(question)
    assert decision.route == "metric", decision.reason
    assert outcome.answer.status == "answered", outcome.answer.text
    assert _millions(outcome.answer) == figures and f"for {label} was" in outcome.answer.text


@pytest.mark.parametrize("question, asks", [
    ("What was Apple's revenue for the quarter ended June 28, 2025 in fiscal 2024?",
     ("the period ended 2025-06-28", "fiscal 2024")),
    # the last day is in 2024, but not in Microsoft's fiscal 2024
    ("What was Microsoft's revenue for the quarter ended December 31, 2024 in fiscal 2024?",
     ("the period ended 2024-12-31", "fiscal 2024")),
    ("What was Apple's revenue for the quarters ended June 29, 2024 and June 28, 2025 in fiscal 2024?",
     ("fiscal 2024",)),
    ("What was Apple's revenue for the quarter ended June 28, 2025 in fiscal 2025 and 2024?",
     ("that quarter of both years",)),
    ("How much money did Apple make in fiscal 2025?", ("revenue", "net income")),
    ("How much did Apple earn in fiscal 2025?", ("revenue", "net income")),
    ("How much money did Apple and Microsoft make in Q2 FY2025?", ("revenue", "net income")),
])
def test_a_question_with_two_readings_is_asked_back(lane, question, asks):
    decision, outcome = lane(question)
    assert decision.route == "metric", decision.reason
    assert (outcome.answer.status, outcome.answer.numbers) == ("clarify", [])
    assert all(words in outcome.answer.text for words in asks), outcome.answer.text


@pytest.mark.parametrize("question, reason, says", [
    ("How much money did Apple spend in fiscal 2025?", "unmapped_metric", "names no figure"),
    ("How much money did Apple make from iPhone in fiscal 2025?", "unmapped_metric", "names no figure"),
    ("What was Apple's Q3 revenue and fiscal 2025 net income?", "unresolved_period", "which period"),
])
def test_what_could_not_be_read_is_named(lane, question, reason, says):
    _, outcome = lane(question)
    assert (outcome.answer.status, outcome.answer.reason) == ("abstained", reason)
    assert says in outcome.answer.text and outcome.answer.numbers == []


def test_two_years_compared_give_both_figures(lane):
    _, outcome = lane("How did Apple's revenue in fiscal 2025 compare with the prior year?")
    assert _millions(outcome.answer) == [416_161, 391_035]


# ---- 4. a company that is not covered ----


@pytest.mark.parametrize("question, name", [
    ("Compare Broadcom and NVIDIA revenue for fiscal 2025", "Broadcom"),
    ("Compare revenue for NVIDIA and Broadcom in fiscal 2025", "Broadcom"),
    ("Compare the fiscal 2025 revenue of Walmart, Target and Costco", "Target"),
    ("What was the revenue of Apple and Netflix in fiscal 2025?", "Netflix"),
    ("What was Apple's revenue in fiscal 2025 and Netflix's in fiscal 2025?", "Netflix"),
    ("Compare apple and netflix revenue for fiscal 2025", "netflix"),
    ("Give me revenue for AAPL, NFLX and MSFT for FY2025", "NFLX"),
    ("What was the revenue of Exxon, Shell, and BP in fiscal 2024?", "Shell"),
    ("What was the revenue of Exxon, Shell, and BP in fiscal 2024?", "BP"),
])
def test_a_company_nobody_wrote_down_is_never_dropped(lane, question, name):
    decision, outcome = lane(question)
    assert (decision.route, outcome) == ("clarify", None)
    assert name in decision.reason and "not one of the companies covered" in decision.reason


# ---- 5. a calculation ----


@pytest.mark.parametrize("question", [
    "How much did Apple's revenue climb in fiscal 2025?",
    "How much did Apple's revenue jump in fiscal 2025?",
    "By how much was Apple's revenue up in fiscal 2025?",
    "How much did NVIDIA's revenue surge in fiscal 2025?",
    "How much did NVIDIA's revenue expand in fiscal 2025?",
    "How much did NVIDIA's net income gain in fiscal 2025?",
    "What was NVIDIA's net income gain in fiscal 2025?",
    "What was the dip in Apple's net income in fiscal 2024?",
    "How much did NVIDIA's revenue zigzag in fiscal 2025?",  # a verb that no list can hold
    "What was the combined revenue of Apple and Microsoft in fiscal 2025?",
    "What was the sum of Apple's Q1 and Q2 FY2025 revenue?",
    "What was Apple's cumulative revenue over fiscal 2024 and fiscal 2025?",
    "How much of Apple's revenue was net income in fiscal 2025?",
])
def test_a_calculation_is_never_answered_with_the_plain_figure(conn, lane, question):
    decision, outcome = lane(question)
    assert decision.route == "metric", decision.reason
    assert (outcome.answer.status, outcome.answer.numbers) == ("abstained", [])
    assert outcome.escalate == "needs_calculation"
    assert classify(question, decision.tickers, multi_step=True).route == "agent"


# ---- 6. words that change what is measured ----


@pytest.mark.parametrize("question", [
    "What was Apple's revenue excluding iPhone in fiscal 2025?",
    "What was Apple's revenue without services in fiscal 2025?",
    "What was Apple's revenue on iPhones in fiscal 2025?",
    "What was Apple's revenue for fiscal 2025, iPhone only?",
    "What was Microsoft's revenue, just Azure, in FY2025?",
    "What was Apple's fiscal 2025 revenue outside the United States?",
    "What was Apple's net income excluding one-time charges for fiscal 2025?",
    "What was Apple's net income on a non-GAAP basis for fiscal 2025?",
    "What was Apple's revenue guidance for fiscal 2025?",
    "What was Apple's revenue target for fiscal 2025?",
    "How many iPhones made up Apple's revenue in fiscal 2025?",
    "What was NVIDIA's revenue sold to Microsoft in fiscal 2025?",
    "How much revenue did NVIDIA record for Microsoft in fiscal 2025?",
    "What was Apple's gross margin in dollars for fiscal 2025?",
    "What was Walmart's US revenue in fiscal 2025?",  # "us" is harmless, "US" is not
    "What was Apple's IT revenue in fiscal 2025?",
    "What was Apple's frobnicated revenue in fiscal 2025?",  # any word at all
])
def test_a_word_that_changes_the_figure_goes_to_the_filing_text(lane, question):
    decision, outcome = lane(question)
    assert (decision.route, outcome) == ("narrative", None)


def test_the_lane_refuses_by_itself_whatever_the_router_said(conn, lane):
    question = "What was Apple's revenue excluding iPhone in fiscal 2025?"
    outcome = answer_metric(conn, question, RouteDecision("metric", 0.9, ["AAPL"]), AS_OF)
    assert (outcome.answer.status, outcome.answer.reason) == ("abstained", "not_a_company_total")
    assert "excluding iPhone" in outcome.answer.text and outcome.answer.numbers == []


# ---- 7. net sales where the filing's figure is not held ----


@pytest.mark.parametrize("company, words, year", [
    ("Costco", "net sales", 2025), ("Deere", "net sales", 2025), ("Caterpillar", "sales", 2025),
    ("ExxonMobil", "sales", 2024), ("Microsoft", "net sales", 2025), ("NVIDIA", "sales", 2025),
    ("JPMorgan", "sales", 2024), ("Johnson & Johnson", "net sales", 2025)])
def test_total_revenue_is_never_given_as_net_sales(lane, company, words, year):
    _, outcome = lane(f"What were {company}'s {words} for fiscal {year}?")
    assert (outcome.answer.status, outcome.answer.reason) == ("abstained", "no_comparable_mapping")
    assert outcome.answer.numbers == [] and "revenue" in outcome.answer.text


# ---- 8. the router's model reply, and what the trace says about the route ----


def test_a_reply_nested_too_deeply_is_a_bad_reply():
    with pytest.raises(ModelBadReply):
        router._read_reply("m", "[" * 200_000)


def _routing(conn, question, *, agent):
    result = ask(conn, question, as_of=AS_OF, configuration="with_agent" if agent else "today",
                 settings=Settings(agent_enabled=agent), writer=NullTraceWriter(),
                 models=ModelSet(embedder=StandInEmbedder(),
                                 llm=StandInLLM(["not JSON"] * 9) if agent else None))
    return result.trace.as_dict()["routing"]


def test_the_trace_has_the_first_choice_the_final_lane_and_the_time(conn, monkeypatch):
    small_corpus.load(conn)
    plain = _routing(conn, "What was Apple's revenue for fiscal 2025?", agent=False)
    assert (plain["first_route"], plain["route"]) == ("metric", "metric") and plain["ms"] >= 0

    monkeypatch.setitem(router.VERSIONS, "rules", lambda ctx: RouteDecision("metric", 0.9, ["AAPL"]))
    moved = _routing(conn, "How much did Apple's revenue climb in fiscal 2025?", agent=True)
    assert (moved["first_route"], moved["route"], moved["escalated"]) == (
        "metric", "agent", "needs_calculation")
