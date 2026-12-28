"""The text-lane runner: order, retry, fallbacks, strict mode and what the trace keeps.
Pure: every stage is a stand-in, there is no database and no model."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone

import pytest

from us_rag.configurations import VERSIONS, get_configuration
from us_rag.models.base import ModelSet, ModelTimeout
from us_rag.query.stages import context, generate, rerank, rewrite
from us_rag.query.stages.pipeline import render_citations, retrieve_passages, run_text_lane
from us_rag.query.stages.registry import REGISTRY, StageSet, select_stages
from us_rag.query.stages.types import (
    Candidate,
    CheckFailure,
    CheckResult,
    Draft,
    QuestionContext,
)
from us_rag.query.types import POSTURE
from us_rag.settings import Settings
from us_rag.trace import Trace

KNOWN = datetime(2025, 1, 1, tzinfo=timezone.utc)
PASS = CheckResult(ok=True, numbers_checked=1)
FAIL = CheckResult(ok=False, failures=(CheckFailure("number", "999 is in no cited passage"),))
DOWN = ModelTimeout("m", "http://localhost:1", "no reply")


def _candidate(n, *, text="some text", tokens=10):
    return Candidate(n, f"ACC-{n}", 1, "10-K", "Item 1A", KNOWN, text, 1 / n, n, token_count=tokens)


def _ctx(configuration="today", *, strict=False, **settings):
    configuration = get_configuration(configuration)
    return QuestionContext(
        conn=None, question="What risks?", as_of=date(2026, 3, 1), configuration=configuration,
        settings=Settings(**settings), models=ModelSet(),
        trace=Trace("What risks?", date(2026, 3, 1)), strict=strict)


def _raise(*args):
    raise DOWN


def _stages(*, drafts=(), checks=(), **overrides):
    """Three candidates, then the given drafts and check results, one per attempt."""
    drafts, checks, seen = list(drafts), list(checks), []

    def written(ctx, passages, feedback):
        seen.append(feedback)
        return drafts.pop(0)

    stages = StageSet(
        rewrite=rewrite.off, search=lambda ctx, queries: [_candidate(n) for n in (1, 2, 3)],
        rerank=rerank.off, context=context.top_results, generate=written,
        check=lambda ctx, draft, passages: checks.pop(0))
    return replace(stages, **overrides), seen


def test_the_registry_implements_exactly_the_allowed_versions():
    for stage, versions in REGISTRY.items():
        assert set(versions) == set(VERSIONS[stage]), stage


def test_every_configuration_selects_six_stages():
    from us_rag.configurations import load_configurations

    for configuration in load_configurations().values():
        assert all(callable(f) for f in vars(select_stages(configuration)).values())


def test_a_good_draft_is_returned_with_real_citations():
    ctx = _ctx()
    stages, _ = _stages(drafts=[Draft("Supply is tight [p2].", "written", ("p2",))], checks=[PASS])
    result = run_text_lane(ctx, stages)
    assert result.status == "answered" and result.reason is None
    assert result.text == f"Supply is tight [ACC-2 · Item 1A].\n\n{POSTURE}"
    assert result.citations == ["[ACC-2 · Item 1A]"]
    assert [s.stage for s in ctx.trace.stages] == [
        "rewrite", "search", "rerank", "context", "generate", "check"]
    assert ctx.trace.stages[1].version == "meaning+all_words"
    assert ctx.trace.stages[2].output["candidates"][0]["accession"] == "ACC-1"


def test_a_failed_check_gets_one_retry_with_the_reason():
    ctx = _ctx()
    stages, seen = _stages(drafts=[Draft("999", "written"), Draft("ok [p1]", "written", ("p1",))],
                           checks=[FAIL, PASS])
    assert run_text_lane(ctx, stages).status == "answered"
    assert seen == [None, "- 999 is in no cited passage"]
    assert [c["ok"] for c in ctx.trace.checks] == [False, True]


def test_two_failed_checks_abstain_and_never_show_the_draft():
    stages, _ = _stages(drafts=[Draft("999", "written")] * 2, checks=[FAIL, FAIL])
    result = run_text_lane(_ctx(), stages)
    assert (result.status, result.reason) == ("abstained", "check_failed: number")
    assert "999" not in result.text and result.citations == []


def test_no_passages_and_no_answer_abstain():
    stages, _ = _stages(search=lambda ctx, queries: [])
    assert run_text_lane(_ctx(), stages).reason == "no_passages"
    stages, _ = _stages(drafts=[Draft("NOT_IN_SOURCES", "written", no_answer=True)])
    assert run_text_lane(_ctx(), stages).reason == "not_in_sources"


def test_without_an_llm_the_passages_are_the_answer():
    ctx = _ctx()
    stages, _ = _stages(generate=_raise)
    result = run_text_lane(ctx, stages)
    assert (result.status, result.reason) == ("answered", "no_llm")
    assert len(result.citations) == generate.PASSAGES_SHOWN
    assert "[ACC-1 · Item 1A] some text" in result.text
    assert ctx.trace.fallbacks == [f"generate: written -> passages ({DOWN})"]


def test_passages_chosen_by_the_configuration_are_not_blamed_on_a_missing_llm():
    ctx = _ctx("passages_only")
    stages, _ = _stages(generate=generate.passages)
    result = run_text_lane(ctx, stages)
    assert (result.status, result.reason) == ("answered", "passages_only")
    assert ctx.trace.fallbacks == []


def test_rewrite_and_rerank_fall_back_and_say_so():
    ctx = _ctx("with_rerank")
    stages, _ = _stages(rewrite=_raise, rerank=_raise)
    found = retrieve_passages(ctx, stages)
    assert [c.chunk_id for c in found.ranked] == [1, 2, 3]
    assert [q.text for q in found.queries] == ["What risks?"]
    assert len(ctx.trace.fallbacks) == 2


@pytest.mark.parametrize("stage", ["rewrite", "rerank", "generate"])
def test_strict_mode_never_falls_back(stage):
    stages, _ = _stages(**{stage: _raise})
    with pytest.raises(ModelTimeout):
        run_text_lane(_ctx(strict=True), stages)


def test_search_never_falls_back():
    stages, _ = _stages(search=_raise)
    with pytest.raises(ModelTimeout):
        run_text_lane(_ctx(), stages)


def test_unfinished_code_is_never_hidden_by_a_fallback():
    def unfinished(ctx, candidates):
        raise NotImplementedError

    stages, _ = _stages(rerank=unfinished)
    with pytest.raises(NotImplementedError):
        retrieve_passages(_ctx(), stages)


def test_budget_keeps_whole_passages_best_first():
    ctx = _ctx(context_token_budget=100)
    chunks = [_candidate(1, tokens=60), _candidate(2, tokens=50), _candidate(3, tokens=40)]
    kept = context.top_results(ctx, chunks)
    assert [(p.passage_id, p.chunk_ids) for p in kept] == [("p1", (1,)), ("p2", (3,))]


def test_render_citations():
    by_id = {p.passage_id: p for p in context.top_results(_ctx(), [_candidate(1), _candidate(2)])}
    one, two = "[ACC-1 · Item 1A]", "[ACC-2 · Item 1A]"
    assert render_citations("a [p1] b [p1, p2]", by_id) == f"a {one} b {one} {two}"
    assert render_citations("a [p9]", by_id) == "a [p9]"
