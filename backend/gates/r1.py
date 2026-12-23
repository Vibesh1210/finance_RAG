"""R1 gate: the staged pipeline on stand-in models. Needs the database with its data; no
network, no real model, and only a read-only connection.

The integration engineer adds a check for each stage version as it is finished
(R1_build_plan.md). Not part of run_all.py yet, for the same reason.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from common import run_gate

from us_rag.configurations import VERSIONS, load_configurations
from us_rag.db import connect_ro
from us_rag.models.base import ModelSet
from us_rag.models.stand_in import StandInEmbedder
from us_rag.query.ask import ask, search_only
from us_rag.query.stages.registry import REGISTRY, select_stages
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter

STORED_IDENTITY = "BAAI/bge-m3/in-process/2048/normalized"
AS_OF = date(2026, 3, 1)


def _options() -> dict:
    """Stand-in vectors under the stored vectors' identity: meaning search then returns
    arbitrary chunks, which is enough to test the machinery but says nothing about quality."""
    return {"settings": Settings(), "writer": NullTraceWriter(),
            "models": ModelSet(embedder=StandInEmbedder(identity=STORED_IDENTITY))}


def check_configurations() -> None:
    for stage, versions in REGISTRY.items():
        assert set(versions) == set(VERSIONS[stage]), f"{stage}: {set(versions)}"
    configurations = load_configurations()
    for configuration in configurations.values():
        select_stages(configuration)
    assert "today" in configurations


def check_standard_chunks_untouched() -> None:
    with connect_ro() as conn:
        total, embedded = conn.execute("SELECT count(*), count(embedding) FROM chunks").fetchone()
        registered = conn.execute("SELECT chunk_count FROM chunk_sets WHERE name = 'standard'"
                                  " AND embedder_identity = %s", (STORED_IDENTITY,)).fetchone()
    assert (total, embedded, registered) == (7037, 7037, (7037,)), (total, embedded, registered)


def check_text_question_without_llm() -> None:
    with connect_ro() as conn:
        result = ask(conn, "What risks did Apple disclose about its supply chain?", as_of=AS_OF,
                     configuration="passages_only", **_options())
    assert (result.status, result.route, result.reason) == ("answered", "narrative", "no_llm")
    assert result.citations and result.trace.outcome["status"] == "answered"


def check_no_look_ahead() -> None:
    as_of = date(2024, 5, 1)
    limit = datetime(2024, 5, 1, tzinfo=timezone.utc)
    with connect_ro() as conn:
        found = search_only(conn, "supply chain risk", as_of=as_of, strict=True, **_options())
    candidates = found.retrieved.candidates
    assert candidates and all(c.knowledge_time <= limit for c in candidates)


def check_refusal_and_clarification() -> None:
    with connect_ro() as conn:
        refused = ask(conn, "What is Apple's CUSIP number?", as_of=AS_OF, **_options())
        clarify = ask(conn, "What was Apple's Q3 2024 revenue?", as_of=AS_OF, **_options())
    assert (refused.status, clarify.status) == ("refused", "clarify")


def check_number_without_models() -> None:
    options = _options() | {"models": ModelSet()}
    with connect_ro() as conn:
        result = ask(conn, "What was Apple's total net sales for fiscal year 2025?",
                     as_of=AS_OF, **options)
    assert result.status == "answered" and "$416,161 million" in result.text, result.text
    assert result.citations


if __name__ == "__main__":
    run_gate("R1", [
        ("1. every configured version exists", check_configurations),
        ("2. the 7,037 standard chunks are complete and registered", check_standard_chunks_untouched),
        ("3. a text question works without an LLM, with citations", check_text_question_without_llm),
        ("4. nothing newer than the as-of date is found", check_no_look_ahead),
        ("5. refusal and clarification", check_refusal_and_clarification),
        ("6. an exact number needs no model at all", check_number_without_models),
    ])
