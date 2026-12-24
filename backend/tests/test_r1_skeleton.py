"""Small finished pieces of the agent, evaluation and API skeletons, and import safety."""

from __future__ import annotations

import subprocess
import sys
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from us_rag.agent.actions import ACTIONS, OPERATIONS, TOOL_LINES
from us_rag.agent.tools import METRICS
from us_rag.agent.types import NumberResult, ResultList, ToolError
from us_rag.eval.results import ResultRow, Score, append_row, read_rows
from us_rag.query.numbers import METRIC_KEYS
from us_rag.query.stages.types import Passage
from us_rag.serve.api import QueryRequest

NUMBER = NumberResult("AAPL revenue FY2025", Decimal("416161000000"), "USD", ("[c]",))


def _passage(chunk_id):
    return Passage("p1", "ACC", 1, "10-K", "Item 7", datetime(2025, 1, 1, tzinfo=timezone.utc),
                   "text", (chunk_id,), 5)


def test_result_ids_are_unique_over_the_whole_question():
    results = ResultList()
    assert [results.add_number(NUMBER).result_id for _ in range(2)] == ["r1", "r2"]
    assert [p.passage_id for p in results.add_passages([_passage(1), _passage(2)])] == ["p1", "p2"]
    second_search = results.add_passages([_passage(3), _passage(1)])
    assert [p.passage_id for p in second_search] == ["p3", "p1"]  # found before: same label
    assert results.number("r2").value == NUMBER.value
    with pytest.raises(ToolError, match="r9"):
        results.number("r9")


def test_the_tool_text_shown_to_the_llm_names_every_tool_and_operation():
    for name in set(ACTIONS) - {"finish", "clarify"}:
        assert f'"action": "{name}"' in TOOL_LINES
    assert all(operation in TOOL_LINES for operation in OPERATIONS)
    assert {key for _, key in METRIC_KEYS} <= set(METRICS)


def _row(**changes):
    return ResultRow(**({
        "run_id": "r", "configuration": "today", "compared_with": None,
        "question_set": "golden_text", "question_set_sha256": "0", "mode": "search_only",
        "code_version": "abc", "models": {}, "embedder_identity": "e",
        "scores": {"recall_at_10": Score(0.5, 26)}} | changes))


def test_results_table_round_trip(tmp_path):
    append_row(tmp_path, _row())
    append_row(tmp_path, _row(run_id="r2"))
    assert read_rows(tmp_path) == [_row(), _row(run_id="r2")]


def test_judge_scores_need_a_tested_judge():
    scores = {"faithfulness": Score(0.9, 20)}
    with pytest.raises(ValueError, match="test the judge"):
        _row(scores=scores)
    assert _row(scores=scores, judge_agreement="66 of 70")
    with pytest.raises(ValueError, match="unknown"):
        _row(scores={"recal": Score(1, 1)})


def test_the_api_request_requires_a_date_and_refuses_unknown_fields():
    assert QueryRequest(question="q", as_of="2026-03-01").as_of == date(2026, 3, 1)
    with pytest.raises(ValidationError):
        QueryRequest(question="q")
    with pytest.raises(ValidationError):
        QueryRequest(question="q", as_of="2026-03-01", config="today")


MODULES = ("agent.loop", "agent.tools", "eval.generate_questions", "eval.handover", "eval.check_keys", "eval.check_records",
           "eval.planted", "eval.spot_check", "eval.judge", "eval.runner",
           "eval.scoring", "graph.answer", "graph.extract", "ingest.chunksets", "models.factory",
           "query.ask", "serve.api", "serve.mcp_server")


def test_every_module_imports_without_loading_torch():
    """CI does not install the `embed` group, so torch may only be imported inside functions."""
    code = ("import sys, importlib\n"
            f"for name in {MODULES!r}: importlib.import_module('us_rag.' + name)\n"
            "heavy = {'torch', 'sentence_transformers', 'tokenizers'} & set(sys.modules)\n"
            "sys.exit(f'loaded: {heavy}' if heavy else 0)")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
