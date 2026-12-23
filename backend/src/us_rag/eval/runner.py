"""Run configurations over a question set and add rows to the results table (R1_lld.md §14).
Owner: engineer H.

    make eval CONFIG="today with_rerank" SET=golden_text MODE=search_only
"""

from __future__ import annotations

import sys
from collections.abc import Sequence

import psycopg

from us_rag.eval.results import ResultRow
from us_rag.models.base import ModelSet
from us_rag.settings import Settings


def run(conn: psycopg.Connection, configurations: Sequence[str], question_set: str, *,
        mode: str = "search_only", settings: Settings | None = None,
        models: ModelSet | None = None, limit: int | None = None,
        resume: str | None = None) -> list[ResultRow]:
    """STUB. One ResultRow per configuration, always strict.

    Before the first question: ask.missing_models, then health() of each model used, so that a
    problem stops the run at once. `search_only` uses ask.search_only and needs no answering
    LLM; `full` uses ask.ask. Traces go to runs/<run_id>/traces.jsonl (TraceWriter(file=...))
    and per-question scores to runs/<run_id>/questions.jsonl, one line as soon as a question is
    done. `resume` is a run_id: finished questions are skipped. `limit` is for trying things
    out: such a run writes no row to the results table.
    """
    raise NotImplementedError("engineer H: run")


def main(argv: Sequence[str] | None = None) -> int:
    """STUB. Arguments: --config NAME..., --set NAME, --mode search_only|full, --limit N,
    --resume RUN_ID, --report (print the table and the slowest stages; run nothing)."""
    raise NotImplementedError("engineer H: runner main")


if __name__ == "__main__":
    sys.exit(main())
