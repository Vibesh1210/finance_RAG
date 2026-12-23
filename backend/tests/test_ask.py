"""ask(): lanes, reduced modes, strict mode and the trace, on stand-in models."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date

import pytest

import us_rag.query.ask as ask_module
from us_rag.models.base import ModelSet, ModelUnavailable
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query.ask import NotReadyError, ask, missing_models, search_only
from us_rag.query.numbers import NumbersOutcome
from us_rag.query.router import RouteDecision, classify
from us_rag.query.stages.types import LaneResult
from us_rag.query.types import Answer
from us_rag.configurations import get_configuration
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter, TraceWriter

AS_OF = date(2026, 3, 1)
RISK = "What risks did Apple disclose about its supply chain?"


@pytest.fixture
def run(conn):
    def call(question=RISK, *, function=ask, llm=None, agent_enabled=False, **options):
        options.setdefault("models", ModelSet(embedder=StandInEmbedder(), llm=llm))
        options.setdefault("writer", NullTraceWriter())
        options.setdefault("configuration", "today")
        return function(conn, question, as_of=AS_OF,
                        settings=Settings(agent_enabled=agent_enabled), **options)
    return call


def test_a_text_question_without_an_llm_returns_cited_passages(run, stand_in_chunks, company_id):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk", accession="A-1")
    stand_in_chunks("MSFT", "Item 1A", "supply chain risk", accession="M-1")
    result = run()
    assert (result.status, result.route, result.reason) == ("answered", "narrative", "no_llm")
    assert result.citations == ["[A-1 · Item 1A]"]  # Apple only: the router found the company
    trace = result.trace.as_dict()
    assert trace["routing"]["tickers"] == ["AAPL"]
    assert trace["configuration"]["name"] == "today"
    assert trace["outcome"]["status"] == "answered" and trace["fallbacks"]


def test_refusal_and_clarification_need_no_model(run):
    nothing = ModelSet()
    assert run("What is Apple's CUSIP number?", models=nothing).status == "refused"
    assert run("What was Apple's Q3 2024 revenue?", models=nothing).status == "clarify"
    assert run("Which of Walmart's suppliers also supply Costco?", models=nothing).status == "refused"


def test_the_numbers_lane_needs_no_model_and_uses_the_shared_code(run, monkeypatch):
    done = Answer("answered", "metric", "text", ["[c]"], [], None)
    monkeypatch.setattr(ask_module, "answer_metric", lambda *a: NumbersOutcome(done))
    result = run("What was Apple's total net sales for fiscal year 2025?", models=ModelSet())
    assert (result.status, result.route, result.citations) == ("answered", "metric", ["[c]"])


def _agent_setup(monkeypatch, route="agent"):
    import us_rag.agent.loop as loop

    monkeypatch.setitem(ask_module.router.VERSIONS, "rules",
                        lambda ctx: RouteDecision(route, 0.8, ["AAPL"], "why + metric"))
    monkeypatch.setattr(loop, "run_agent", lambda ctx: LaneResult("answered", "from the agent"))


def test_the_agent_runs_only_with_switch_setting_and_llm(run, monkeypatch, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 7", "gross margin")
    _agent_setup(monkeypatch)
    llm = StandInLLM()
    assert run(configuration="with_agent", llm=llm, agent_enabled=True).route == "agent"
    result = run(configuration="with_agent", llm=None, agent_enabled=True)
    assert result.route == "narrative" and result.reason == "agent_unavailable; no_llm"
    # an LLM is there, but AGENT_ENABLED is false: the agent must not start
    monkeypatch.setattr("us_rag.agent.loop.run_agent",
                        lambda ctx: pytest.fail("the agent ran although it is switched off"))
    passages = replace(get_configuration("with_agent"), generate="passages")
    result = run(configuration=passages, llm=llm, agent_enabled=False)
    assert result.route == "narrative" and result.reason.startswith("agent_unavailable")
    assert llm.prompts == [] and result.trace.agent_steps == []


def test_an_llm_that_fails_during_the_agent_leads_to_the_text_lane(
        run, monkeypatch, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 7", "gross margin")
    _agent_setup(monkeypatch)
    down = ModelUnavailable("gemma", "http://localhost:1", "tunnel closed")

    def fail(ctx):
        raise down

    monkeypatch.setattr("us_rag.agent.loop.run_agent", fail)
    options = {"configuration": replace(get_configuration("with_agent"), generate="passages"),
               "llm": StandInLLM(), "agent_enabled": True}
    result = run(**options)
    assert (result.route, result.reason) == ("narrative", "agent_unavailable; passages_only")
    assert "tunnel closed" in result.trace.fallbacks[0]
    with pytest.raises(ModelUnavailable):
        run(strict=True, **options)


def test_the_numbers_lane_hands_a_calculation_to_the_agent_once(run, monkeypatch):
    _agent_setup(monkeypatch, route="metric")
    cannot = Answer("abstained", "metric", "needs a calculation", reason="needs_calculation")
    monkeypatch.setattr(ask_module, "answer_metric", lambda *a: NumbersOutcome(cannot, "growth"))
    result = run(configuration="with_agent", llm=StandInLLM(), agent_enabled=True)
    assert result.route == "agent" and result.trace.routing["escalated"] == "growth"
    result = run(configuration="today")
    assert (result.route, result.status) == ("metric", "abstained")


def test_a_failure_still_leaves_a_trace(run, tmp_path, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk")
    down = StandInEmbedder(error=ModelUnavailable("bge-m3", "http://localhost:1", "tunnel closed"))
    with pytest.raises(ModelUnavailable):
        run(models=ModelSet(embedder=down), writer=TraceWriter(tmp_path))
    (file,) = tmp_path.glob("*.jsonl")
    saved = json.loads(file.read_text())
    assert saved["outcome"]["status"] == "error" and "tunnel closed" in saved["outcome"]["reason"]


def test_strict_mode_stops_before_the_question(run):
    with pytest.raises(NotReadyError, match="LLM"):
        run(strict=True)
    with pytest.raises(NotReadyError, match="AGENT_ENABLED"):
        run(configuration="with_agent", llm=StandInLLM(), strict=True)


def test_missing_models_for_search_only():
    models = ModelSet(embedder=StandInEmbedder())
    today, rerank = get_configuration("today"), get_configuration("with_rerank")
    assert missing_models(today, Settings(), models, search_only=True) == []
    assert "reranker" in missing_models(rerank, Settings(), models, search_only=True)[0]


def test_search_only_searches_even_for_a_numbers_question(run, stand_in_chunks):
    chunk = stand_in_chunks("AAPL", "Item 7", "total net sales")
    result = run("What was Apple's total net sales for fiscal year 2025?", function=search_only,
                 strict=True)
    assert [c.chunk_id for c in result.retrieved.ranked] == [chunk]
    assert result.decision.route == "metric"
    assert result.trace.outcome["status"] == "searched"


def test_bad_input_is_refused(run, conn):
    with pytest.raises(ValueError, match="empty"):
        run("  ")
    with pytest.raises(TypeError, match="as_of"):
        ask(conn, RISK, as_of="2026-03-01", settings=Settings())


def test_routes_are_unchanged_unless_the_agent_is_on(monkeypatch):
    assert classify("Tell me about Apple", ["AAPL"]).route == "hybrid"
    monkeypatch.setattr("us_rag.query.router.multi_step_reason", lambda q, t: None)
    assert classify("Tell me about Apple", ["AAPL"], multi_step=True).route == "agent"
    monkeypatch.setattr("us_rag.query.router.multi_step_reason", lambda q, t: "why + metric")
    assert classify("Why did Apple's margin fall?", ["AAPL"]).route == "clarify"
    assert classify("Why did Apple's margin fall?", ["AAPL"], multi_step=True).route == "agent"
    assert classify("What is Apple's CUSIP?", ["AAPL"], multi_step=True).route == "unanswerable"


def test_a_configuration_object_is_accepted(run, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk")
    c = replace(get_configuration("passages_only"), name="custom")
    assert run(configuration=c).trace.configuration["name"] == "custom"
