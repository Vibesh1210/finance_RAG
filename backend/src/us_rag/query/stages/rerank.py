"""Stage 3, rerank: re-read the best results with a slower, more accurate model (HLD §8.4.3).
Owner: engineer D."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace

from us_rag.models.base import ModelBadReply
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
    A reply without one usable score per candidate is a ModelBadReply, so the pipeline falls
    back to the fused order as for any other model failure.
    """
    reranker = ctx.require_reranker()  # first: without one the pipeline keeps the fused order
    if not candidates:
        return []
    scores = reranker.score(ctx.question, [c.text for c in candidates])
    if len(scores) != len(candidates) or any(math.isnan(s) for s in scores):
        raise ModelBadReply(reranker.name, "rerank stage",
                            f"expected {len(candidates)} usable scores, got {list(scores)}")
    best_first = sorted(zip(candidates, scores), key=lambda pair: -pair[1])  # stable: ties stay
    return [replace(candidate, rerank_score=score, rerank_rank=rank)
            for rank, (candidate, score) in enumerate(best_first, start=1)]


VERSIONS = {"off": off, "cross_encoder": cross_encoder}
