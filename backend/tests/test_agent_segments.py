"""The agent and a product's or segment's figure: its metric tools hold company totals only, so
for such a question they are neither offered nor run. The LLM is a stand-in with fixed replies."""

from __future__ import annotations

import json

import pytest
from small_corpus import APPLE, AS_OF, act, load

from us_rag.agent import tools
from us_rag.agent.actions import ACTIONS, METRIC_TOOLS, ActionError, parse_action
from us_rag.eval.question_sets import load_question_set
from us_rag.models.base import ModelSet
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query.ask import ask
from us_rag.query.router import segment_named
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter

IPHONE = "How fast did Apple's iPhone revenue grow in fiscal 2025?"
COMPANY = "How fast did NVIDIA's revenue grow in fiscal 2025?"
CALLS = {
    "lookup_metric": act("lookup_metric", company="AAPL", metric="revenue", period="FY2025"),
    "get_series": act("get_series", company="AAPL", metric="revenue", last_n=2),
    "compare_metrics": act("compare_metrics", companies=["AAPL", "MSFT"], metric="revenue",
                           period="FY2025"),
}
SEARCH = act("search_filings", query="iPhone net sales", companies=["AAPL"])


@pytest.fixture
def run(conn):
    load(conn)

    def call(question, *replies):
        llm = StandInLLM(replies)
        result = ask(conn, question, as_of=AS_OF, configuration="with_agent", strict=True,
                     settings=Settings(agent_enabled=True), writer=NullTraceWriter(),
                     models=ModelSet(embedder=StandInEmbedder(), llm=llm))
        assert result.route == "agent"
        return result, llm

    return call


def _iphone_passage(run):
    """The label the iPhone passage gets after one search."""
    _, llm = run(IPHONE, SEARCH, act("clarify", question="Which year?"))
    shown = llm.prompts[1]
    return shown[:shown.index("iPhone net sales were")].rsplit('<passage id="', 1)[1].split('"')[0]


@pytest.mark.parametrize("tool", CALLS)
def test_a_metric_tool_is_refused_then_the_filing_text_answers(run, monkeypatch, tool):
    label = _iphone_passage(run)
    monkeypatch.setattr(tools, tool, lambda *a, **k: pytest.fail("the tool was run"))
    result, llm = run(IPHONE, CALLS[tool], SEARCH,
                      act("finish", answer=f"iPhone net sales rose 4% [{label}].", citations=[label]))
    assert result.status == "answered" and "4%" in result.text and APPLE in result.citations[0]
    assert result.numbers == [] and result.trace.routing["segment"] == "iphone"
    first, *_ = steps = result.trace.agent_steps
    assert [s["action"] for s in steps] == [tool, "search_filings", "finish"]
    assert "company totals only" in first["error"] and first["result_ids"] == []
    assert "must come from the filing text" in llm.prompts[1]


def test_an_invented_growth_rate_is_refused_twice_and_abstains(run):
    label = _iphone_passage(run)
    invented = act("finish", answer=f"iPhone revenue grew 6.4% [{label}].", citations=[label])
    result, _ = run(IPHONE, SEARCH, invented, invented)
    assert (result.status, result.reason) == ("abstained", "check_failed: number")


def test_calculate_has_nothing_to_work_on(run):
    result, _ = run(IPHONE, SEARCH, CALLS["get_series"],
                    act("calculate", operation="percent_change", inputs=["r1", "r2"]),
                    act("calculate", operation="percent_change", inputs=["p1", "p2"]),
                    act("clarify", question="Which year?"))
    errors = [s["error"] for s in result.trace.agent_steps]
    assert "no number result 'r1'" in errors[2] and "number results" in errors[3]
    with pytest.raises(ActionError):
        parse_action('{"action": "calculate", "operation": "ratio", "inputs": [209586, 201183]}')


def test_the_prompt_offers_only_what_can_be_used(run):
    _, segment = run(IPHONE, act("clarify", question="Which year?"))
    _, company = run(COMPANY, act("clarify", question="Which year?"))
    offered = [{t for t in ACTIONS if f'{{"action": "{t}"' in llm.prompts[0]}
               for llm in (segment, company)]
    assert offered == [set(ACTIONS) - METRIC_TOOLS, set(ACTIONS)]
    assert "stockholders_equity" in company.prompts[0]
    assert "stockholders_equity" not in segment.prompts[0]


def test_a_company_growth_question_still_uses_the_metric_tools(run):
    result, _ = run(COMPANY, act("get_series", company="NVDA", metric="revenue", last_n=2),
                    act("calculate", operation="percent_change", inputs=["r1", "r2"]),
                    act("finish", answer="It grew by 114.2% [r3].", citations=["r3"]))
    assert result.status == "answered" and "segment" not in result.trace.routing


# ---- which questions count: wider than for routing, since the agent may choose any metric ----


@pytest.mark.parametrize("question, word", [
    (IPHONE, "iphone"),
    ("How fast did iPhone revenue grow?", "iphone"),
    ("How fast did Azure grow in fiscal 2025?", "azure"),
    ("What drove Microsoft's Azure growth in fiscal 2025?", "azure"),
    ("Why did Microsoft's Azure profits fall?", "azure"),
    ("How much did Apple's Services margin improve in fiscal 2025?", "services"),
    ("How fast did Azure grow compared with Microsoft's revenue?", "azure"),
    ("What share of Microsoft's revenue comes from Azure?", "azure"),
    ("What was the growth of Costco's membership fee income in fiscal 2025?", "fee"),
    ("Why did revenue in NVIDIA's data center business change?", "center"),
    ("How much money did Azure bring in for Microsoft in fiscal 2025?", "azure"),
    ("Is iPhone revenue growing?", "iphone"),
    ("How fast did Walmart International grow?", "international"),
])
def test_product_and_segment_questions(question, word):
    assert segment_named(question) == word


@pytest.mark.parametrize("question", [
    COMPANY, "How fast did Microsoft grow in fiscal 2025?", "Why did Apple's gross margin change?",
    "What was Apple's year-over-year revenue growth in fiscal 2025?",
    "What was the compound annual growth rate of NVIDIA's net income from fiscal 2023 to fiscal 2025?",
    "Why did Deere's net income fall in fiscal 2025 because of lower demand?",
    "How did Apple's business grow in fiscal 2025?",
    "Which company had faster revenue growth, NVIDIA or Microsoft?",
    "What drove the increase in Apple's net income in fiscal 2025?",
    "What was the average operating margin of Microsoft over the past three years?",
])
def test_company_questions(question):
    assert segment_named(question) is None


def test_the_multi_step_question_set_keeps_its_tools():
    questions = load_question_set("multi_step")
    named = {q.id: word for q in questions if (word := segment_named(q.question))}
    assert named == {}, json.dumps(named)
    assert len(questions) >= 10
