"""A figure for one product or segment is never answered with the company's total: "Apple's iPhone
revenue" used to return $416,161 million. Such a question goes where segment questions go."""

from __future__ import annotations

import json
from datetime import date

import pytest
from small_corpus import load

from us_rag.env import repo_root
from us_rag.eval.golden import load_bank
from us_rag.models.base import ModelSet
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query.ask import ask
from us_rag.query.numbers import _LOOK_ENDS, _LOOK_PAST, answer_metric, segment_qualifier
from us_rag.query.router import classify, scan_entities
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter

IPHONE = "What was Apple's iPhone revenue for fiscal 2025?"

SEGMENTS = [
    (IPHONE, ["AAPL"], "iphone"),
    ("What was Apple's Services revenue for fiscal year 2025?", ["AAPL"], "services"),
    ("What was AWS revenue compared with Microsoft's revenue for fiscal 2025?", ["MSFT"], "aws"),
    ("What was NVIDIA's Data Center revenue for fiscal 2025?", ["NVDA"], "center"),
    ("What was Walmart's Sam's Club operating income for fiscal 2025?", ["WMT"], "club"),
    ("What were Apple's Mac and iPad net sales in fiscal 2025?", ["AAPL"], "ipad"),
    ("What was Apple's iPhone total annual revenue for FY2025?", ["AAPL"], "iphone"),
    ("What was Apple's iPhone fiscal 2025 revenue?", ["AAPL"], "iphone"),
    ("What was AAPL Wearables revenue for Q2 FY2025?", ["AAPL"], "wearables"),
    ("What was Walmart U.S. net sales for fiscal 2025?", ["WMT"], "u.s"),
    ("What was Microsoft Azure's revenue for fiscal 2025?", ["MSFT"], "azure"),
    ("What were Apple's revenue and iPhone revenue for fiscal 2025?", ["AAPL"], "iphone"),
    ("What was Apple's revenue from iPhone for fiscal 2025?", ["AAPL"], "iphone"),
    ("What was Apple's revenue for fiscal 2025 from the iPhone?", ["AAPL"], "iphone"),
    ("What was the revenue of Apple's Services business in fiscal 2025?", ["AAPL"], "services"),
    ("How much revenue did Apple's Services generate in fiscal 2025?", ["AAPL"], "services"),
    ("How much did Apple make from iPhone sales in fiscal 2025?", ["AAPL"], "iphone"),
    ("What was Caterpillar's adjusted operating income for fiscal 2025?", ["CAT"], "adjusted"),
    ("What was NVIDIA's revenue from its largest customers in fiscal 2025?", ["NVDA"],
     "customers"),
    # the product or segment comes after the metric
    ("How much of Apple's revenue in fiscal 2025 was iPhone?", ["AAPL"], "iphone"),
    ("Of Apple's fiscal 2025 revenue, how much was iPhone?", ["AAPL"], "iphone"),
    ("What share of Microsoft's fiscal 2025 revenue comes from Azure?", ["MSFT"], "azure"),
    ("What was NVIDIA's revenue for the Data Center segment in fiscal 2025?", ["NVDA"], "center"),
    ("What were Apple's sales of Services in fiscal 2025?", ["AAPL"], "services"),
    ("What was Apple's revenue by product in fiscal 2025?", ["AAPL"], "product"),
    ("What was Microsoft's revenue attributable to Azure in fiscal 2025?", ["MSFT"], "azure"),
    ("What was Microsoft's revenue within Azure for fiscal 2025?", ["MSFT"], "azure"),
    ("What was Apple's revenue (iPhone) for fiscal 2025?", ["AAPL"], "iphone"),
    ("How much of Apple's revenue did iPhone make up in fiscal 2025?", ["AAPL"], "iphone"),
    ("What was Apple's revenue in Greater China for fiscal 2025?", ["AAPL"], "china"),
    # not a product, but not the company's net income either: preferred dividends come off first
    ("What was JPMorgan's net income attributable to common shareholders for fiscal 2025?", ["JPM"],
     "common"),
    # ... or it is the subject of the question
    ("How much bigger was iPhone than Mac in Apple's fiscal 2025 revenue?", ["AAPL"], "iphone"),
    ("How much did iPhone contribute to Apple's revenue in fiscal 2025?", ["AAPL"], "iphone"),
    ("What was iPhone's share of Apple's revenue in fiscal 2025?", ["AAPL"], "iphone"),
    ("What was Azure as a percentage of Microsoft's revenue in fiscal 2025?", ["MSFT"], "azure"),
    ("What was Johnson & Johnson's net income from continuing operations in fiscal 2025?", ["JNJ"],
     "continuing"),
]

COMPANY_TOTALS = [
    ("What was Apple's total revenue for fiscal 2025?", ["AAPL"]),
    ("What was Apple's net income for fiscal 2025?", ["AAPL"]),
    ("What was Apple's quarterly revenue for Q1 FY2025?", ["AAPL"]),
    ("What was Apple Inc.'s company-wide annual revenue for fiscal 2025?", ["AAPL"]),
    ("Apple revenue fiscal 2025", ["AAPL"]),
    ("AAPL FY2025 revenue", ["AAPL"]),
    ("What was Johnson & Johnson's third-quarter revenue for fiscal 2025?", ["JNJ"]),
    ("What was Deere & Company's fiscal 2025 net income?", ["DE"]),
    ("What was Exxon Mobil Corporation's reported net income for fiscal 2024?", ["XOM"]),
    ("How much revenue did Walmart generate in its fiscal year 2025?", ["WMT"]),
    ("How much revenue did the company report for the year ended January 31, 2025? (Walmart)", ["WMT"]),
    ("What's the net income of Costco for fiscal 2024 in millions of dollars?", ["COST"]),
    ("Show me Apple's and Microsoft's diluted EPS for fiscal 2025.", ["AAPL", "MSFT"]),
    ("What were NVIDIA's revenue, cost of revenue and gross profit in fiscal 2025?", ["NVDA"]),
    ("What were Apple's operating and net income for each of fiscal 2024 and fiscal 2025?", ["AAPL"]),
    ("What GAAP net income did Microsoft post in its annual report for fiscal 2025?", ["MSFT"]),
    ("Which had the largest revenue in fiscal 2025, Apple or Microsoft?", ["AAPL", "MSFT"]),
    ("Which had the biggest revenue in fiscal 2025, Apple or Microsoft?", ["AAPL", "MSFT"]),
    ("What was Apple's net income attributable to shareholders in fiscal 2025?", ["AAPL"]),
    ("How much revenue was reported by Apple for fiscal 2025?", ["AAPL"]),
    ("What was Walmart's revenue as reported in the 10-K for fiscal 2025?", ["WMT"]),
    ("What was Apple's EPS (diluted) for fiscal 2025?", ["AAPL"]),
    ("What was Johnson & Johnson's total revenue (sales to customers) for fiscal year 2025?", ["JNJ"]),
    ("What was the revenue that Apple reported for fiscal 2025?", ["AAPL"]),
]


@pytest.mark.parametrize("question, tickers, qualifier", SEGMENTS)
def test_a_product_or_segment_figure_goes_to_the_filing_text(question, tickers, qualifier):
    assert segment_qualifier(question) == qualifier
    assert classify(question, tickers).route == "narrative"


@pytest.mark.parametrize("question, tickers", COMPANY_TOTALS)
def test_a_plain_metric_question_still_goes_to_the_numbers_lane(question, tickers):
    assert segment_qualifier(question) is None
    assert classify(question, tickers).route == "metric"


@pytest.mark.parametrize("span", [
    "for the nine months of fiscal 2025", "for the twelve months through March of fiscal 2025",
    "for the half year ended March 29, 2025", "since fiscal 2025"])
def test_another_span_of_time_is_never_answered_with_one_fiscal_year(conn, span):
    load(conn)
    r = ask(conn, f"What was Apple's revenue {span}?", as_of=date(2026, 3, 1), configuration="today",
            settings=Settings(), models=ModelSet(embedder=StandInEmbedder()), writer=NullTraceWriter())
    assert (r.status, r.reason) == ("abstained", "unresolved_period")
    assert "$416,161 million" not in r.text and ("which period" in r.text or "long" in r.text)


def test_words_that_were_harmless_once_and_are_no_longer(conn):
    """Each is a plain total in most questions, and something else in some: 'net income from
    operations', 'cash flow left after capital expenditure'."""
    question = "What was Apple's revenue from operations in fiscal 2025?"
    assert classify(question, ["AAPL"]).route == "narrative"
    question = ("How much operating cash flow did Microsoft have left after capital expenditure"
                " in fiscal 2025?")
    decision = classify(question, ["MSFT"])
    assert classify(question, ["MSFT"], multi_step=True).route == "agent"
    assert answer_metric(conn, question, decision, date(2026, 3, 1)).escalate == "needs_calculation"


def test_the_two_word_lists_do_not_contradict_each_other():
    assert not _LOOK_ENDS & _LOOK_PAST


def test_the_question_bank_has_no_false_alarm(conn):
    for name in ("factual", "quant"):
        for q in load_bank(repo_root() / "golden" / f"{name}_v0.yaml", name):
            decision = classify(q.question, scan_entities(conn, q.question))
            assert "reported total" not in decision.reason, q.id
            if q.kind == "quant" and q.expected == "answer":
                assert decision.route == "metric", q.id


def _ask(conn, stand_in_chunks, configuration, llm=None):
    stand_in_chunks("AAPL", "Item 7", "iPhone net sales were $209,586 million.", accession="A-1")
    return ask(conn, IPHONE, as_of=date(2026, 3, 1), configuration=configuration,
               settings=Settings(), models=ModelSet(embedder=StandInEmbedder(), llm=llm),
               writer=NullTraceWriter())


def test_the_answer_is_the_filing_text_not_the_total(conn, stand_in_chunks):
    result = _ask(conn, stand_in_chunks, "passages_only")
    assert (result.status, result.route) == ("answered", "narrative")
    assert "209,586" in result.text and result.numbers == []


def test_the_model_router_cannot_send_it_to_the_numbers_lane(conn, stand_in_chunks):
    llm = StandInLLM([json.dumps({"route": "metric", "confidence": 0.9, "reason": "a figure"}),
                      "iPhone net sales were $209,586 million [p1]."])
    result = _ask(conn, stand_in_chunks, "with_model_router", llm)
    assert (result.status, result.route) == ("answered", "narrative")
