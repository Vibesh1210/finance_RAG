"""The trace record, its file, and the prompt files."""

from __future__ import annotations

import inspect
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import get_args, get_type_hints

import pytest

import us_rag.prompts as prompts
from us_rag.models.base import ModelBadReply, ModelQuotaExceeded, ModelTimeout, ModelUnavailable
from us_rag.models.stand_in import StandInLLM
from us_rag.trace import Trace, TraceWriter, _fixed_query


def test_a_trace_is_one_json_line_with_exact_decimals(tmp_path):
    trace = Trace("What — how?", date(2026, 3, 1), configuration={"name": "today"})
    with trace.stage("search", "all_words") as record:
        record.input = {"queries": 1}
        record.output = {"value": Decimal("416161000000.10")}
    trace.finish(status="answered", route="narrative", text="line one\nline two",
                 citations=["[a · b]"], reason=None)
    writer = TraceWriter(tmp_path / "new")
    path = writer.write(trace)
    writer.write(trace)
    lines = path.read_text().splitlines()
    assert len(lines) == 2
    saved = json.loads(lines[0])
    assert saved["as_of"] == "2026-03-01" and saved["trace_version"] == 1
    assert saved["stages"][0]["output"]["value"] == "416161000000.10"
    assert saved["stages"][0]["ms"] >= 0 and saved["total_ms"] >= 0
    assert saved["outcome"]["text"] == "line one\nline two"
    assert not [key for key in saved if key.startswith("_")]


def test_no_text_can_stop_a_trace_from_being_written(tmp_path):
    """Half a surrogate pair cannot be encoded, and readers split a file at U+2028."""
    odd = "a \ud800 b \x00 c \u2028 d \\\udfff — é"
    trace = Trace(odd, date(2026, 3, 1))
    prompts.run_prompt(StandInLLM([odd]), trace, "rewrite_hyde", question=odd)
    trace.finish(status="answered", route="narrative", text=odd, citations=[odd], reason=odd)
    (line,) = TraceWriter(tmp_path).write(trace).read_text(encoding="utf-8").splitlines()
    saved = json.loads(line)
    assert saved["question"] == saved["llm_calls"][0]["reply"] == saved["outcome"]["text"] == odd
    assert "\\ud800" in line and "\\u0000" in line and "— é" in line


def test_a_failing_stage_is_recorded_and_raised():
    trace = Trace("q", date(2026, 3, 1))
    with pytest.raises(RuntimeError), trace.stage("rerank", "cross_encoder"):
        raise RuntimeError("down")
    assert trace.stages[0].error == "RuntimeError: down"


VALUES = {
    "generate": {"question", "as_of", "passages", "feedback"},
    "rewrite_multi_query": {"question", "count"},
    "rewrite_hyde": {"question"},
    "check_groundedness": {"passages", "answer"},
    "route": {"question", "companies", "found"},
    "agent_step": {"question", "as_of", "companies", "metrics", "tools", "results",
                   "feedback", "steps_left"},
    "judge": {"question", "passages", "answer"},
    "write_question": {"company", "accession", "section", "period", "passage"},
    "check_key_agent": {"instructions", "count", "replies", "tasks"},
    "judge_agent": {"instructions", "count", "replies", "tasks"},
    "write_question_agent": {"instructions", "count", "replies", "tasks"},
    "extract_links": {"company", "passage"},
}


def test_every_prompt_file_is_listed_here():
    assert {p.stem for p in Path(prompts.__file__).parent.glob("*.txt")} == set(VALUES)


@pytest.mark.parametrize("name", VALUES)
def test_every_prompt_loads_and_takes_exactly_its_documented_values(name):
    prompt = prompts.load_prompt(name)
    text = prompt.render(**{value: f"<<{value}>>" for value in VALUES[name]})
    for value in VALUES[name]:
        assert f"<<{value}>>" in text
    with pytest.raises(KeyError):
        prompt.render()


def test_run_prompt_records_the_call():
    trace = Trace("q", date(2026, 3, 1))
    llm = StandInLLM(["draft"])
    reply = prompts.run_prompt(llm, trace, "rewrite_hyde", question="why?")
    assert reply.text == "draft" and "why?" in llm.prompts[0]
    call = trace.llm_calls[0]
    assert (call["purpose"], call["prompt_version"]) == ("rewrite_hyde", "rewrite_hyde.v1")
    assert call["reply"] == "draft" and call["error"] is None


@pytest.mark.parametrize("error", [ModelTimeout, ModelUnavailable, ModelQuotaExceeded, ModelBadReply])
def test_a_failed_call_is_recorded_too_with_its_kind(error):
    trace = Trace("q", date(2026, 3, 1))
    llm = StandInLLM([error("gemma", "http://x", "HTTP 500: SECRET words of the server")])
    with pytest.raises(error):
        prompts.run_prompt(llm, trace, "rewrite_hyde", question="why?")
    (call,) = trace.llm_calls
    assert (call["purpose"], call["prompt_version"], call["model"], call["error"]) == (
        "rewrite_hyde", "rewrite_hyde.v1", "stand-in-llm", error.__name__)
    assert (call["prompt_tokens"], call["completion_tokens"], call["reply"]) == (0, 0, None)
    assert call["ms"] >= 0 and "SECRET" not in str(call)


def _result_types():
    """Every type a figure can have, read from the functions that make them, so that a new
    function in the numbers lane or a new tool is in this list by itself."""
    from us_rag.agent import tools
    from us_rag.query import metrics, numbers

    looked_up = [getattr(metrics, name) for name in numbers._figure.__code__.co_names
                 if inspect.isfunction(getattr(metrics, name, None))]
    looked_up = [f for f in looked_up if metrics.Abstention in get_args(get_type_hints(f)["return"])]
    assert len(looked_up) >= 3
    found = {t for f in looked_up for t in get_args(get_type_hints(f)["return"])}
    return found - {metrics.Abstention} | {get_type_hints(tools.lookup_metric)["return"]}


def test_every_type_of_figure_has_its_fixed_query():
    from us_rag.agent.types import NumberResult
    from us_rag.query.metrics import Citation, DerivedResult, MetricResult, Q4Result

    day, cited = date(2025, 9, 27), Citation("A", "FY2025", date(2026, 3, 1))
    metric = MetricResult("revenue", "AAPL", Decimal(1), "USD", True, day, cited)
    samples = [
        metric,
        Q4Result("AAPL", "revenue", 2025, Decimal(1), "USD", "derived", False, True, cited, None),
        DerivedResult("margin", "AAPL", "gross_margin FY2025", Decimal(1), "ratio", "", [metric, metric]),
        NumberResult("AAPL revenue FY2025", Decimal(1), "USD", ("[c]",), "AAPL", "revenue", "FY2025"),
        NumberResult("ratio", Decimal(1), "ratio", ("[c]",), computation="1 / 1"),
    ]
    assert {type(s) for s in samples} == _result_types(), "a new type needs a case in _fixed_query"
    templates = [_fixed_query(s, date(2026, 3, 1))["template"] for s in samples]
    assert templates == ["metric_value", "q4_value", "derived_margin", "lookup_metric", "calculate"]


def test_a_type_without_a_fixed_query_is_named_and_not_hidden():
    from us_rag.query.metrics import DerivedResult

    class NewResult:
        pass

    trace = Trace("q", date(2026, 3, 1))
    growth = DerivedResult("YoY", "AAPL", "revenue YoY FY2025", Decimal(1), "ratio", "", [])
    trace.numbers = [{"type": "NewResult", "result": NewResult()}, {"type": "x", "result": growth}]
    trace.finish(status="answered", route="metric", text="", citations=[], reason=None)
    assert [n["query"] for n in trace.numbers] == [
        {"template": "unknown", "parameters": {"type": "NewResult"}},
        {"template": "unknown", "parameters": {"type": "DerivedResult", "kind": "YoY"}}]


def test_a_number_carries_the_fixed_query_behind_it(conn):
    import small_corpus

    from us_rag.models.base import ModelSet
    from us_rag.query.ask import ask
    from us_rag.settings import Settings
    from us_rag.trace import NullTraceWriter

    small_corpus.load(conn)

    def queries(question):
        result = ask(conn, question, as_of=small_corpus.AS_OF, configuration="today",
                     settings=Settings(), models=ModelSet(), writer=NullTraceWriter())
        assert result.status == "answered", result.text
        return [n["query"] for n in result.trace.as_dict()["numbers"]]

    def query(template, **parameters):
        return {"template": template, "parameters": parameters | {"as_of": "2026-03-01"}}

    assert queries("What was Apple's total net sales for fiscal year 2025?") == [
        query("metric_value", ticker="AAPL", metric_key="revenue", period="FY2025")]
    assert queries("What was Apple's gross margin for fiscal year 2025?") == [
        query("derived_margin", ticker="AAPL", period="FY2025")]
    assert queries("What was the revenue of Apple and Microsoft for fiscal year 2025?") == [
        query("metric_value", ticker=t, metric_key="revenue", period="FY2025")
        for t in ("AAPL", "MSFT")]
