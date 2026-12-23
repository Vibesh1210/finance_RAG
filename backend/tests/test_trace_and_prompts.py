"""The trace record, its file, and the prompt files."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

import us_rag.prompts as prompts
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
    assert call["reply"] == "draft"
