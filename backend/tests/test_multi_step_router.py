"""R1 additions to the router: the multi-step rules and the version that asks an LLM."""

from __future__ import annotations

import json
from datetime import date

import pytest

from us_rag.env import repo_root
from us_rag.eval.golden import load_bank
from us_rag.eval.question_sets import load_question_set
from us_rag.models.base import ModelBadReply, ModelSet
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query.ask import ask
from us_rag.query.router import classify, multi_step_reason, scan_entities
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter

CUSIP = "What is Apple's CUSIP number?"

# HLD §8.2, "What counts as simple": question, companies, route with the agent on, and off
HLD_TABLE = [
    ("What was Apple's total net sales for fiscal year 2025?", ["AAPL"], "metric", "metric"),
    ("Compare Apple's and Microsoft's total revenue for fiscal year 2025.", ["AAPL", "MSFT"],
     "metric", "metric"),
    ("What risks did Microsoft disclose related to artificial intelligence?", ["MSFT"],
     "narrative", "narrative"),
    ("Why did Apple's gross margin change?", ["AAPL"], "agent", "clarify"),
    ("How fast did NVIDIA's revenue grow in fiscal 2025?", ["NVDA"], "agent", "metric"),
    ("How do NVIDIA and Microsoft each describe their exposure to AI?", ["NVDA", "MSFT"],
     "agent", "narrative"),
    ("What was Apple's Q3 2024 revenue?", ["AAPL"], "clarify", "clarify"),
    (CUSIP, ["AAPL"], "unanswerable", "unanswerable"),
]


@pytest.mark.parametrize("question, tickers, agent_on, agent_off", HLD_TABLE)
def test_the_hld_examples(question, tickers, agent_on, agent_off):
    assert classify(question, tickers, multi_step=True).route == agent_on
    assert classify(question, tickers).route == agent_off


@pytest.mark.parametrize("question, tickers", [
    ("What drove the fall in Walmart's operating income?", ["WMT"]),
    ("What caused Deere's net sales to drop in fiscal 2025?", ["DE"]),
    ("What was the difference between Apple's revenue and net income in fiscal 2025?", ["AAPL"]),
    ("What was Costco's revenue CAGR from fiscal 2023 to fiscal 2025?", ["COST"]),
    ("How much more revenue did Walmart have than Costco in fiscal 2025?", ["WMT", "COST"]),
    ("What is the ratio of Apple's net income to its revenue in fiscal 2025?", ["AAPL"]),
    ("Compare Apple's and Microsoft's approach to artificial intelligence.", ["AAPL", "MSFT"]),
    ("Compare what Walmart and Costco say about competition.", ["WMT", "COST"]),
])
def test_several_steps(question, tickers):
    assert multi_step_reason(question, tickers)


@pytest.mark.parametrize("question, tickers", [
    ("What did Walmart's management say about gross margin and comparable sales trends?", ["WMT"]),
    ("What did Microsoft say about its revenue growth?", ["MSFT"]),
    ("What risks could slow Apple's revenue growth?", ["AAPL"]),
    ("Compare Walmart's, Costco's and Apple's net income for fiscal year 2025.",
     ["WMT", "COST", "AAPL"]),
    ("Why did Apple open a new office?", ["AAPL"]),
    ("How is Caterpillar exposed to the same component suppliers as Deere?", ["CAT", "DE"]),
])
def test_one_step(question, tickers):
    assert multi_step_reason(question, tickers) is None


# "How did X compare": the numbers lane lists both figures when the agent is off
@pytest.mark.parametrize("question, tickers, agent_on, agent_off", [
    ("How did Apple's gross margin in fiscal 2025 compare with fiscal 2024?", ["AAPL"],
     "agent", "metric"),
    ("How did Apple's revenue in fiscal 2025 compare to fiscal 2024?", ["AAPL"], "agent", "metric"),
    ("How does Apple's fiscal 2025 revenue compare with the prior year?", ["AAPL"], "agent", "metric"),
    ("How did Apple's operating cash flow in Q2 of fiscal 2025 compare with Q1 of fiscal 2025?",
     ["AAPL"], "agent", "metric"),
    ("How did JPMorgan's gross margin in fiscal 2025 compare with fiscal 2024?", ["JPM"],
     "agent", "clarify"),
    # which year is meant must be asked first
    ("How did Apple's revenue in 2025 compare with 2024?", ["AAPL"], "clarify", "clarify"),
    # a word that no figure accounts for: still the filing text
    ("How did Apple's iPhone revenue in fiscal 2025 compare with fiscal 2024?", ["AAPL"],
     "narrative", "narrative"),
    ("How did Apple's risk factors in fiscal 2025 compare with fiscal 2024?", ["AAPL"],
     "narrative", "narrative"),
    ("How did Apple describe its gross margin in fiscal 2025 compared with fiscal 2024?", ["AAPL"],
     "narrative", "narrative"),
    ("How did inflation affect Walmart's gross margin in fiscal 2025 compared with fiscal 2024?",
     ["WMT"], "narrative", "narrative"),
    # a plain request for two figures is still a look-up
    ("Compare Apple's gross margin in fiscal 2025 and fiscal 2024.", ["AAPL"], "metric", "metric"),
])
def test_a_figure_compared_across_periods(question, tickers, agent_on, agent_off):
    assert classify(question, tickers, multi_step=True).route == agent_on
    assert classify(question, tickers).route == agent_off


# ... and across companies, for one period
@pytest.mark.parametrize("question, tickers, agent_on, agent_off", [
    ("How did Apple's revenue compare with Microsoft's in fiscal 2025?", ["AAPL", "MSFT"],
     "agent", "metric"),
    ("How did Walmart's net sales in fiscal 2025 compare to Costco's?", ["WMT", "COST"],
     "agent", "metric"),
    ("How did the revenue of Apple, Microsoft and NVIDIA compare in fiscal 2025?",
     ["AAPL", "MSFT", "NVDA"], "agent", "metric"),
    ("How does JPMorgan's gross margin compare with Apple's in fiscal 2025?", ["JPM", "AAPL"],
     "agent", "clarify"),
    # a bare year must be asked back first
    ("How did Apple's revenue compare with Microsoft's in 2025?", ["AAPL", "MSFT"], "clarify", "clarify"),
    # a product, a company that is not covered, and what filings say: as before
    ("How did Apple's iPhone revenue compare with Microsoft's revenue in fiscal 2025?",
     ["AAPL", "MSFT"], "narrative", "narrative"),
    ("How did Apple's revenue compare with Netflix's in fiscal 2025?", ["AAPL"], "clarify", "clarify"),
    ("How did Apple's risk factors compare with Microsoft's in fiscal 2025?", ["AAPL", "MSFT"],
     "agent", "narrative"),
    # a plain request for the figures is still a look-up
    ("Compare Apple's and Microsoft's revenue for fiscal 2025.", ["AAPL", "MSFT"], "metric", "metric"),
])
def test_a_figure_compared_across_companies(question, tickers, agent_on, agent_off):
    assert classify(question, tickers, multi_step=True).route == agent_on
    assert classify(question, tickers).route == agent_off


def test_every_multi_step_question_goes_to_the_agent(conn):
    for q in load_question_set("multi_step"):
        assert classify(q.question, scan_entities(conn, q.question), multi_step=True).route == q.route, q.id


def test_the_agent_moves_only_f20_in_the_question_bank(conn):
    bank = [q for name in ("factual", "quant")
            for q in load_bank(repo_root() / "golden" / f"{name}_v0.yaml", name)]
    assert len(bank) == 60
    moved = {}
    for q in bank:
        tickers = scan_entities(conn, q.question)
        off, on = (classify(q.question, tickers, multi_step=m).route for m in (False, True))
        if off != on:
            moved[q.id] = (off, on)
    assert moved == {"F20": ("narrative", "agent")}


# ---- the version that asks an LLM ----


def _reply(**changes):
    return json.dumps({"route": "unanswerable", "confidence": 0.7, "reason": "because"} | changes)


@pytest.fixture
def run(conn, stand_in_chunks):
    def call(question, reply, **options):
        llm = StandInLLM([reply])
        result = ask(conn, question, as_of=date(2026, 3, 1), configuration="with_model_router",
                     settings=Settings(), models=ModelSet(embedder=StandInEmbedder(), llm=llm),
                     writer=NullTraceWriter(), **options)
        return result, llm
    return call


def test_the_model_names_the_lane_and_the_code_finds_the_companies(run):
    result, llm = run("What is Apple's CUSIP number?", _reply())
    assert result.status == "refused" and result.trace.fallbacks == []
    routing = result.trace.routing
    assert (routing["version"], routing["route"]) == ("model", "unanswerable")
    assert (routing["confidence"], routing["tickers"]) == (0.7, ["AAPL"])
    assert "(AAPL)" in llm.prompts[0] and "(XOM)" in llm.prompts[0]
    assert "Companies found in the question: AAPL" in llm.prompts[0]
    assert result.trace.llm_calls[0]["purpose"] == "route"


def test_the_models_own_words_are_never_shown_as_an_answer(run):
    for route in ("clarify", "unanswerable", "graph"):
        result, _ = run("What was Apple's revenue?",
                        _reply(route=route, reason="Apple's revenue was $999 billion"))
        assert result.route == route
        assert "999" not in result.text and "999" not in result.reason


def test_with_the_agent_off_an_agent_reply_becomes_hybrid(conn):
    from us_rag.configurations import get_configuration
    from us_rag.query.router import model
    from us_rag.query.stages.types import QuestionContext
    from us_rag.trace import Trace

    def decide(name):
        c = get_configuration(name)
        ctx = QuestionContext(
            conn=conn, question="Why did Apple's margin fall?", as_of=date(2026, 3, 1),
            configuration=c, settings=Settings(),
            models=ModelSet(llm=StandInLLM([_reply(route="agent")])),
            trace=Trace("q", date(2026, 3, 1), configuration=c.as_dict(), models={}), strict=False)
        return model(ctx).route

    assert decide("with_model_router") == "hybrid"
    assert decide("with_agent") == "agent"


@pytest.mark.parametrize("reply", [
    "The lane is metric.", "", '{"route": "metric"', "[]", "null",
    _reply(route="hybrid"), _reply(route="poetry"), _reply(route=["metric"]), "{}",
    _reply(confidence="high"), _reply(confidence=7), _reply(confidence=True),
    '{"route": "metric", "confidence": NaN, "reason": ""}',
])
def test_an_invalid_reply_falls_back_to_the_rules_and_says_so(run, reply):
    result, _ = run(CUSIP, reply)
    assert result.status == "refused" and "CUSIP" in result.reason  # the rules' own reason
    assert result.trace.routing["version"] == "rules"
    (note,) = result.trace.fallbacks
    assert note.startswith("router: model -> rules (")


def test_strict_mode_does_not_fall_back(run):
    with pytest.raises(ModelBadReply):
        run(CUSIP, "The lane is metric.", strict=True)
