"""The trace record, its file, and the prompt files."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

import us_rag.prompts as prompts
from us_rag.models.base import ModelBadReply, ModelQuotaExceeded, ModelTimeout, ModelUnavailable
from us_rag.models.stand_in import StandInLLM
from us_rag.trace import Trace, TraceWriter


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
