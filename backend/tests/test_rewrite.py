"""The rewrite versions. Pure: a stand-in LLM, no database."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from us_rag.configurations import get_configuration
from us_rag.models.base import ModelBadReply, ModelQuotaExceeded, ModelSet, ModelTimeout, ModelUnavailable
from us_rag.models.stand_in import StandInLLM
from us_rag.query.stages import rerank, rewrite
from us_rag.query.stages.context import top_results
from us_rag.query.stages.pipeline import retrieve_passages
from us_rag.query.stages.registry import select_stages
from us_rag.query.stages.types import QuestionContext, SearchQuery, StrictModeError
from us_rag.settings import Settings
from us_rag.trace import Trace

QUESTION = "Does Apple have trouble getting parts?"
ORIGINAL = SearchQuery(QUESTION)
LLM_VERSIONS = pytest.mark.parametrize("version", ["multi_query", "hyde"])


def _ctx(*replies, configuration="today", llm=True, companies=(), strict=False):
    return QuestionContext(
        conn=None, question=QUESTION, as_of=date(2026, 3, 1),
        configuration=get_configuration(configuration), settings=Settings(),
        models=ModelSet(llm=StandInLLM(replies) if llm else None),
        trace=Trace(QUESTION, date(2026, 3, 1)), company_ids=companies, strict=strict)


# ---- multi_query ----


def test_multi_query_searches_the_question_and_its_paraphrases():
    ctx = _ctx("Apple supply constraints\nApple component shortages\nApple sourcing risk")
    queries = rewrite.multi_query(ctx)
    assert queries[0] == ORIGINAL
    assert [q.text for q in queries[1:]] == [
        "Apple supply constraints", "Apple component shortages", "Apple sourcing risk"]
    assert all(q.kind == "paraphrase" and q.keyword for q in queries[1:])
    assert QUESTION in ctx.models.llm.prompts[0]
    assert ctx.trace.llm_calls[0]["purpose"] == "rewrite_multi_query"
    assert ctx.trace.fallbacks == []


@pytest.mark.parametrize("reply, kept", [
    ("1. one a\n2) two b\n(3) three c", ["one a", "two b", "three c"]),
    ("- one a\n* two b\n• three c", ["one a", "two b", "three c"]),
    ("\n  one a  \n\n\ntwo b\n", ["one a", "two b"]),
    ("one a\nONE A\n1. One a", ["one a"]),
    (f"{QUESTION.upper()}\none a", ["one a"]),
    ('"one a"\n1. "two b"', ["one a", "two b"]),
    ("Here are 3 phrasings:\none a", ["one a"]),
    ("```\none a\n```", ["one a"]),
    ("a1\na2\na3\na4\na5", ["a1", "a2", "a3"]),
    ("10-K supply risks\n3.5% growth reasons\n2024 parts", ["10-K supply risks", "3.5% growth reasons",
                                                            "2024 parts"]),
])
def test_multi_query_cleans_the_reply(reply, kept):
    assert [q.text for q in rewrite.multi_query(_ctx(reply))] == [QUESTION, *kept]


# ---- hyde ----


def test_hyde_adds_an_imagined_answer_for_meaning_search_only():
    ctx = _ctx("  We depend on\nsingle-source suppliers.  ")
    assert rewrite.hyde(ctx) == [
        ORIGINAL, SearchQuery("We depend on single-source suppliers.", "hypothetical", keyword=False)]
    assert ctx.trace.llm_calls[0]["purpose"] == "rewrite_hyde"


# ---- decompose ----


def test_decompose_makes_one_search_per_company_without_an_llm():
    assert rewrite.decompose(_ctx(llm=False, companies=(3, 7))) == [
        SearchQuery(QUESTION, "per_company", (3,)), SearchQuery(QUESTION, "per_company", (7,))]


@pytest.mark.parametrize("companies", [(), (3,), (3, 3)])
def test_decompose_with_fewer_than_two_companies_is_the_plain_question(companies):
    assert rewrite.decompose(_ctx(llm=False, companies=companies)) == [ORIGINAL]


# ---- when the LLM is missing or fails, through the real runner ----


def _retrieve(ctx):
    stages = replace(select_stages(ctx.configuration), search=lambda ctx, queries: [],
                     rerank=rerank.off, context=top_results)
    return retrieve_passages(ctx, stages)


@LLM_VERSIONS
def test_without_an_llm_the_plain_question_is_searched_and_noted(version):
    ctx = _ctx(llm=False, configuration=f"with_{version}")
    assert _retrieve(ctx).queries == [ORIGINAL]
    assert ctx.trace.fallbacks[0].startswith(f"rewrite: {version} -> off")
    assert [s.version for s in ctx.trace.stages if s.stage == "rewrite"] == [version, "off"]


@LLM_VERSIONS
@pytest.mark.parametrize("error", [ModelUnavailable, ModelTimeout, ModelQuotaExceeded, ModelBadReply])
def test_a_failing_llm_leaves_the_plain_question(version, error):
    ctx = _ctx(error("m", "http://localhost:1", "broken"), configuration=f"with_{version}")
    assert _retrieve(ctx).queries == [ORIGINAL]
    assert "broken" in ctx.trace.fallbacks[0]


UNUSABLE = pytest.mark.parametrize("reply", ["", "  \n\n ", "---\n***\n1.\n```", "..."])


@LLM_VERSIONS
@UNUSABLE
def test_an_unusable_reply_leaves_the_question_and_says_so(version, reply):
    ctx = _ctx(reply, configuration=f"with_{version}")
    assert _retrieve(ctx).queries == [ORIGINAL]
    (note,) = ctx.trace.fallbacks
    assert note.startswith(f"rewrite: {version} -> off")
    assert [s.version for s in ctx.trace.stages if s.stage == "rewrite"] == [version, "off"]


@pytest.mark.parametrize("version", rewrite.VERSIONS)
@UNUSABLE
def test_strict_mode_never_searches_the_plain_question_under_another_name(version, reply):
    """An evaluation row would hold the baseline's results. The two versions without an LLM
    have no reply to misread."""
    configuration = "today" if version == "off" else f"with_{version}"
    ctx = _ctx(reply, configuration=configuration, strict=True, companies=(3, 7))
    if version in ("off", "decompose"):
        assert _retrieve(ctx).queries and ctx.models.llm.prompts == []
    else:
        with pytest.raises(ModelBadReply, match=f"rewrite_{version}"):
            _retrieve(ctx)
    assert ctx.trace.fallbacks == []


def test_in_strict_mode_a_fallback_can_never_be_recorded():
    """The last guard, for a stage or lane that forgets to ask `ctx.strict` first."""
    ctx = _ctx(strict=True)
    with pytest.raises(StrictModeError, match="did less"):
        ctx.fallback("agent: did less -> text lane")
    assert ctx.trace.fallbacks == []


@LLM_VERSIONS
def test_strict_mode_stops_instead(version):
    with pytest.raises(ModelUnavailable):
        _retrieve(_ctx(llm=False, configuration=f"with_{version}", strict=True))
    with pytest.raises(ModelTimeout):
        _retrieve(_ctx(ModelTimeout("m", "a", "slow"), configuration=f"with_{version}", strict=True))


def test_the_trace_lists_every_search_text():
    ctx = _ctx("Apple supply constraints", configuration="with_multi_query")
    _retrieve(ctx)
    texts = [q["text"] for q in ctx.trace.stages[0].output["queries"]]
    assert texts == [QUESTION, "Apple supply constraints"]
