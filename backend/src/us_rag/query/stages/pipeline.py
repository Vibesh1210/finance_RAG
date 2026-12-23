"""The text lane: runs the six stages in order, records each one, retries once after a failed
check, and falls back where the HLD allows it (§17). Complete; no engineer owns it.

    retrieve_passages(ctx)  stages 1-4   also used by the agent's search tool
    run_text_lane(ctx)      stages 1-6

When a model fails: rewrite -> the plain question; rerank -> the fused order; written answer
-> the passages themselves; groundedness -> the code checks alone, and the reason of the answer
says `groundedness_not_checked`. Search has no fallback: without the embedder the ModelError
reaches the caller. In strict mode nothing falls back.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from us_rag.models.base import ModelError
from us_rag.query.stages import check as check_stage
from us_rag.query.stages import generate as generate_stage
from us_rag.query.stages import rerank as rerank_stage
from us_rag.query.stages import rewrite as rewrite_stage
from us_rag.query.stages.registry import StageSet, select_stages
from us_rag.query.stages.types import (
    Candidate,
    CheckResult,
    Draft,
    LaneResult,
    Passage,
    QuestionContext,
    SearchQuery,
)
from us_rag.query.types import POSTURE


GROUNDEDNESS_NOT_CHECKED = "groundedness_not_checked"  # the reason of an otherwise good answer


@dataclass(frozen=True)
class Retrieved:
    queries: list[SearchQuery]
    candidates: list[Candidate]  # after search, fused order
    ranked: list[Candidate]      # after rerank, all of them
    passages: list[Passage]


def _run(ctx: QuestionContext, stage: str, version: str, function: Callable,
         fallback: tuple[str, Callable] | None, *args, attempt: int = 1,
         describe_input: dict | None = None, describe_output: Callable):
    """Run one stage under the trace; on a model failure run its fallback, if it has one."""
    try:
        with ctx.trace.stage(stage, version, attempt=attempt) as record:
            record.input = describe_input or {}
            result = function(ctx, *args)
            record.output = describe_output(result)
            return result
    except ModelError as error:
        if ctx.strict or fallback is None or fallback[1] is function:
            raise
        name, instead = fallback
        ctx.fallback(f"{stage}: {version} -> {name} ({error})")
        with ctx.trace.stage(stage, name, attempt=attempt) as record:
            record.input = describe_input or {}
            result = instead(ctx, *args)
            record.output = describe_output(result)
            return result


def retrieve_passages(ctx: QuestionContext, stages: StageSet | None = None) -> Retrieved:
    c = ctx.configuration
    stages = stages or select_stages(c)
    queries = _run(ctx, "rewrite", c.rewrite, stages.rewrite, ("off", rewrite_stage.off),
                   describe_output=lambda qs: {"queries": [_describe_query(q) for q in qs]})
    search_version = "+".join(
        name for name in ("meaning" if c.meaning else "", c.keyword) if name not in ("", "off"))
    candidates = _run(ctx, "search", search_version, stages.search, None, queries,
                      describe_input={"queries": len(queries), "companies": ctx.company_ids,
                                      "leg_k": c.leg_k, "top_k": c.search_top_k},
                      describe_output=_describe_candidates)
    ranked = _run(ctx, "rerank", c.rerank, stages.rerank, ("off", rerank_stage.off), candidates,
                  describe_input={"chunk_ids": [x.chunk_id for x in candidates]},
                  describe_output=_describe_candidates)
    passages = _run(ctx, "context", c.context, stages.context, None, ranked,
                    describe_input={"passages_k": c.passages_k,
                                    "token_budget": ctx.settings.context_token_budget},
                    describe_output=_describe_passages)
    return Retrieved(queries, candidates, ranked, passages)


def run_text_lane(ctx: QuestionContext, stages: StageSet | None = None) -> LaneResult:
    c = ctx.configuration
    stages = stages or select_stages(c)
    passages = retrieve_passages(ctx, stages).passages
    if not passages:
        return LaneResult("abstained", "No relevant passages were found as of that date.",
                          reason="no_passages")

    feedback: str | None = None
    result = CheckResult(ok=False)
    for attempt in (1, 2):
        draft = _run(ctx, "generate", c.generate, stages.generate,
                     ("passages", generate_stage.passages), passages, feedback, attempt=attempt,
                     describe_input={"passage_ids": [p.passage_id for p in passages],
                                     "feedback": feedback},
                     describe_output=_describe_draft)
        if draft.mode == "passages":
            asked_for = c.generate == "passages"  # otherwise it is what is left without an LLM
            return _finished(draft, passages, reason="passages_only" if asked_for else "no_llm")
        if draft.no_answer:
            return LaneResult("abstained", "The filings found do not contain the answer.",
                              reason="not_in_sources")
        result = _run(ctx, "check", c.check, stages.check, ("standard", check_stage.standard),
                      draft, passages, attempt=attempt, describe_output=_describe_check)
        ctx.trace.checks.append({"lane": "text", "attempt": attempt, **_describe_check(result)})
        if result.ok:
            weaker = not _check_ran_as_asked(ctx, attempt)
            return _finished(draft, passages, reason=GROUNDEDNESS_NOT_CHECKED if weaker else None)
        feedback = result.feedback()
    kinds = ", ".join(sorted({f.kind for f in result.failures}))
    return LaneResult("abstained",
                      "I found relevant passages, but could not write an answer that they support.",
                      reason=f"check_failed: {kinds}")


def _check_ran_as_asked(ctx: QuestionContext, attempt: int) -> bool:
    """False if this attempt's draft got the code checks in place of the configured check. A
    check that failed is in the trace with its error, so it does not count as run."""
    return any(s.stage == "check" and s.attempt == attempt and s.error is None
               and s.version == ctx.configuration.check for s in ctx.trace.stages)


def _finished(draft: Draft, passages: Sequence[Passage], reason: str | None) -> LaneResult:
    by_id = {p.passage_id: p for p in passages}
    citations = list(dict.fromkeys(by_id[label].citation for label in draft.cited))
    return LaneResult("answered", f"{render_citations(draft.text, by_id)}\n\n{POSTURE}",
                      citations, reason)


def render_citations(text: str, passages: dict[str, Passage]) -> str:
    """[p2] -> [accession · section]; "[p1, p2]" -> two citations. Unknown labels are left."""

    def replace(match: re.Match) -> str:
        labels = re.findall(r"p\d+", match.group())
        if not all(label in passages for label in labels):
            return match.group()
        return " ".join(dict.fromkeys(passages[label].citation for label in labels))

    return re.sub(r"\[\s*p\d+(?:\s*,\s*p\d+)*\s*\]", replace, text)


# ---- what each stage leaves in the trace: IDs and scores, plus the filing and section ----


def _describe_query(q: SearchQuery) -> dict:
    return {"text": q.text, "kind": q.kind, "company_ids": q.company_ids, "keyword": q.keyword}


def _describe_candidates(candidates: Sequence[Candidate]) -> dict:
    return {"candidates": [
        {"chunk_id": c.chunk_id, "accession": c.accession, "section": c.section,
         "fused_rank": c.fused_rank, "fused_score": round(c.fused_score, 6),
         "dense_rank": c.dense_rank, "keyword_rank": c.keyword_rank,
         "rerank_rank": c.rerank_rank, "rerank_score": c.rerank_score}
        for c in candidates]}


def _describe_passages(passages: Sequence[Passage]) -> dict:
    return {"passages": [
        {"passage_id": p.passage_id, "accession": p.accession, "section": p.section,
         "chunk_ids": p.chunk_ids, "parent_id": p.parent_id, "tokens": p.token_count}
        for p in passages]}


def _describe_draft(draft: Draft) -> dict:
    return {"mode": draft.mode, "cited": draft.cited, "no_answer": draft.no_answer,
            "prompt_version": draft.prompt_version,
            "text": draft.text if draft.mode == "written" else None}


def _describe_check(result: CheckResult) -> dict:
    return {"ok": result.ok, "numbers_checked": result.numbers_checked,
            "numbers_excused": result.numbers_excused,
            "failures": [{"kind": f.kind, "detail": f.detail} for f in result.failures]}
