"""Stage 3, rerank: re-read the best results with a slower, more accurate model (HLD §8.4.3).
Owner: engineer D."""

from __future__ import annotations

from collections.abc import Sequence

from us_rag.query.stages.types import Candidate, QuestionContext


def off(ctx: QuestionContext, candidates: Sequence[Candidate]) -> list[Candidate]:
    """Keep the fused order."""
    return list(candidates)


def cross_encoder(ctx: QuestionContext, candidates: Sequence[Candidate]) -> list[Candidate]:
    """Score (ctx.question, candidate.text) for ALL candidates and return ALL of them, best
    first, with rerank_score and rerank_rank filled in.

    Always the original question, never a rewritten one. Ties keep the fused order. The list
    is not shortened here: the trace needs the full order to score recall@10 fairly, and the
    context stage takes the best `passages_k`. An empty input must not call the model.
    """
    ctx.require_reranker()  # first: without a reranker the pipeline keeps the fused order
    raise NotImplementedError("engineer D: rerank cross_encoder")


VERSIONS = {"off": off, "cross_encoder": cross_encoder}
