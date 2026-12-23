"""Stage 4, context: decide exactly what text the answer may use (HLD §8.4.4).
Owner: engineer D."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from us_rag.query.stages.types import Candidate, Passage, QuestionContext
from us_rag.tokens import estimate_tokens


def to_passage(candidate: Candidate) -> Passage:
    """A chunk as a passage. The label is given later, by fit_budget."""
    return Passage(
        passage_id="", accession=candidate.accession, company_id=candidate.company_id,
        doc_type=candidate.doc_type, section=candidate.section,
        knowledge_time=candidate.knowledge_time, text=candidate.text,
        chunk_ids=(candidate.chunk_id,),
        token_count=candidate.token_count or estimate_tokens(candidate.text),
        parent_id=candidate.parent_id,
    )


def fit_budget(passages: Sequence[Passage], budget: int) -> list[Passage]:
    """Whole passages, best first, while they fit; one that does not fit is skipped and the
    next is tried. Labels p1, p2, ... are given to the ones kept. Every version ends here."""
    kept: list[Passage] = []
    spent = 0
    for passage in passages:
        if spent + passage.token_count <= budget:
            kept.append(replace(passage, passage_id=f"p{len(kept) + 1}"))
            spent += passage.token_count
    return kept


def top_results(ctx: QuestionContext, candidates: Sequence[Candidate]) -> list[Passage]:
    """The best chunks as they are."""
    best = candidates[: ctx.configuration.passages_k]
    return fit_budget([to_passage(c) for c in best], ctx.settings.context_token_budget)


def parent_expansion(ctx: QuestionContext, candidates: Sequence[Candidate]) -> list[Passage]:
    """Swap each of the best `passages_k` child chunks for its parent passage.

    Read parent_passages by parent_id, with `knowledge_time <= ctx.as_of` in the SQL. Several
    children of one parent become ONE passage at the best child's position, with all their
    chunk_ids. A child without a parent raises ChunkSetError. Then fit_budget.
    """
    raise NotImplementedError("engineer D: context parent_expansion")


def dedup(ctx: QuestionContext, candidates: Sequence[Candidate]) -> list[Passage]:
    """Drop a chunk that largely repeats a better-ranked one, then keep the best `passages_k`.

    Walk ALL candidates in order, so a dropped one is replaced by the next. Measure: the share
    of the smaller chunk's 5-word sequences (lower case) also in the other; drop at 0.8 or
    more. Never compare across companies. Then fit_budget.
    """
    raise NotImplementedError("engineer D: context dedup")


VERSIONS = {"top_results": top_results, "parent_expansion": parent_expansion, "dedup": dedup}
