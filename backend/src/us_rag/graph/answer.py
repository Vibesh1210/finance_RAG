"""Answer a relationship question from the stored links. Owner: engineer J."""

from __future__ import annotations

from us_rag.query.stages.types import LaneResult, QuestionContext


def run_graph(ctx: QuestionContext) -> LaneResult:
    """STUB. Called for route "graph" when the configuration has `graph: on`. No LLM.

    Reads graph_links with `knowledge_time <= ctx.as_of` in the SQL. Handles "suppliers /
    customers / competitors of X" and "shared by X and Y". Each line of the answer carries the
    link's quote and [accession · section]. No link found: abstained, reason "no_links".
    """
    raise NotImplementedError("engineer J: run_graph")
