"""Rerank `cross_encoder`, and context `parent_expansion` and `dedup`. Stand-in models only."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date, datetime, timezone

import pytest

from us_rag.configurations import ConfigurationError, get_configuration, parse_configurations
from us_rag.models.base import ModelBadReply, ModelSet, ModelTimeout, ModelUnavailable
from us_rag.models.stand_in import StandInEmbedder, StandInReranker
from us_rag.query.stages import generate, rewrite
from us_rag.query.stages.context import dedup, parent_expansion, top_results
from us_rag.query.stages.pipeline import retrieve_passages
from us_rag.query.stages.registry import StageSet
from us_rag.query.stages.rerank import cross_encoder
from us_rag.query.stages.types import Candidate, QuestionContext
from us_rag.settings import Settings
from us_rag.store.chunksets import ChunkSetError
from us_rag.trace import Trace

KNOWN = datetime(2025, 1, 1, tzinfo=timezone.utc)
AS_OF = date(2026, 3, 1)
QUESTION = "supply chain risk"


class RecordingReranker(StandInReranker):
    """Keeps every call; `scores` replaces the stand-in's own scores."""

    def __init__(self, *, scores=None, error=None):
        super().__init__(error=error)
        self.scores, self.calls = scores, []

    def score(self, question, passages):
        self.calls.append((question, list(passages)))
        own = super().score(question, passages)
        return own if self.scores is None else self.scores


def _candidate(n, text="some text", *, company=1, tokens=10, parent=None):
    return Candidate(n, f"ACC-{n}", company, "10-K", "Item 1A", KNOWN, text, 1 / n, n,
                     dense_rank=n, keyword_rank=n + 1, parent_id=parent, token_count=tokens)


def _ctx(configuration="with_rerank", *, reranker=None, conn=None, strict=False, budget=6000,
         as_of=AS_OF, **changes):
    return QuestionContext(
        conn=conn, question=QUESTION, as_of=as_of,
        configuration=replace(get_configuration(configuration), **changes),
        settings=Settings(context_token_budget=budget),
        models=ModelSet(embedder=StandInEmbedder(), reranker=reranker),
        trace=Trace(QUESTION, as_of), strict=strict)


def _ids(items):
    return [c.chunk_id for c in items]


def _chunk_ids(passages):
    return [p.chunk_ids for p in passages]


# ---- rerank ----


def test_all_candidates_come_back_reordered_and_keep_their_earlier_ranks():
    before = [_candidate(1, "net income grew"), _candidate(2, "supply costs"),
              _candidate(3, "supply chain risk")]
    reranker = RecordingReranker()
    after = cross_encoder(_ctx(reranker=reranker), before)
    assert _ids(after) == [3, 2, 1]
    assert [c.rerank_rank for c in after] == [1, 2, 3]
    assert [c.rerank_score for c in after] == pytest.approx([1, 1 / 3, 0])
    assert [replace(c, rerank_rank=None, rerank_score=None) for c in after] == before[::-1]
    assert reranker.calls == [(QUESTION, [c.text for c in before])]  # one call, original question


def test_ties_keep_the_fused_order():
    reranker = RecordingReranker(scores=[0.5, 0.9, 0.5, 0.9])
    after = cross_encoder(_ctx(reranker=reranker), [_candidate(n) for n in (1, 2, 3, 4)])
    assert _ids(after) == [2, 4, 1, 3]


def test_an_empty_list_never_calls_the_model():
    reranker = RecordingReranker()
    assert cross_encoder(_ctx(reranker=reranker), []) == []
    assert reranker.calls == []


def test_without_a_reranker_the_error_says_so():
    with pytest.raises(ModelUnavailable, match="RERANK_URL"):
        cross_encoder(_ctx(), [_candidate(1)])


@pytest.mark.parametrize("scores", [[0.1], [0.1, 0.2, 0.3], [0.1, float("nan")]])
def test_unusable_scores_are_a_model_error(scores):
    with pytest.raises(ModelBadReply):
        cross_encoder(_ctx(reranker=RecordingReranker(scores=scores)),
                      [_candidate(1), _candidate(2)])


def _stages(count, **overrides):
    """The real rerank and context stages behind a fixed search result; last chunk is best."""
    found = [_candidate(n, QUESTION if n == count else "other words") for n in range(1, count + 1)]
    return StageSet(**({"rewrite": rewrite.off, "search": lambda ctx, queries: found,
                        "rerank": cross_encoder, "context": top_results,
                        "generate": generate.passages, "check": None} | overrides))


def test_the_trace_has_the_full_list_and_the_cut_to_eight_comes_after():
    ctx = _ctx(reranker=RecordingReranker())
    found = retrieve_passages(ctx, _stages(20))
    assert len(found.ranked) == 20 and len(found.passages) == 8
    assert found.passages[0].chunk_ids == (20,)
    record = next(s for s in ctx.trace.stages if s.stage == "rerank")
    traced = record.output["candidates"]
    assert [c["chunk_id"] for c in traced] == [20, *range(1, 20)]
    assert [c["rerank_rank"] for c in traced] == list(range(1, 21))
    assert traced[0]["fused_rank"] == 20 and traced[0]["rerank_score"] == 1
    assert ctx.trace.fallbacks == []


FAILURES = [
    RecordingReranker(error=ModelTimeout("reranker", "http://localhost:1", "no reply")),
    RecordingReranker(error=ModelUnavailable("reranker", "http://localhost:1", "closed")),
    RecordingReranker(scores=[0.5]),
    None,
]


@pytest.mark.parametrize("reranker", FAILURES, ids=["timeout", "down", "bad reply", "missing"])
def test_a_failed_reranker_leaves_the_fused_order_and_a_note(reranker):
    ctx = _ctx(reranker=reranker)
    found = retrieve_passages(ctx, _stages(3))
    assert _ids(found.ranked) == [1, 2, 3]
    assert all(c.rerank_score is None and c.rerank_rank is None for c in found.ranked)
    assert len(ctx.trace.fallbacks) == 1
    assert ctx.trace.fallbacks[0].startswith("rerank: cross_encoder -> off (")


@pytest.mark.parametrize("reranker", FAILURES, ids=["timeout", "down", "bad reply", "missing"])
def test_a_failed_reranker_stops_a_strict_run(reranker):
    with pytest.raises((ModelTimeout, ModelUnavailable, ModelBadReply)):
        retrieve_passages(_ctx(reranker=reranker, strict=True), _stages(3))


# ---- context: parent_expansion ----


@pytest.fixture
def add_parent(conn, stand_in_chunks, company_id):
    """`add_parent(text)` stores one parent passage and returns its parent_id."""
    stand_in_chunks("AAPL", "Item 1A", "a child", accession="ACC-P")  # creates the filing

    def add(text, *, tokens=100, known="2025-01-01"):
        return conn.execute(
            "INSERT INTO parent_passages (chunk_table, accession, company_id, doc_type, section,"
            " knowledge_time, text, token_count)"
            " VALUES ('chunks_test', 'ACC-P', %s, '10-K', 'Item 1A', %s, %s, %s)"
            " RETURNING parent_id",
            (company_id("AAPL"), datetime.fromisoformat(known).replace(tzinfo=timezone.utc),
             text, tokens)).fetchone()[0]

    return add


def test_children_of_one_parent_become_one_passage_at_the_best_position(conn, add_parent):
    first, second = add_parent("first parent"), add_parent("second parent", tokens=70)
    children = [_candidate(1, parent=second), _candidate(2, parent=first),
                _candidate(3, parent=second)]
    passages = parent_expansion(_ctx("parent_child", conn=conn), children)
    assert [(p.passage_id, p.parent_id, p.text, p.chunk_ids, p.token_count) for p in passages] == [
        ("p1", second, "second parent", (1, 3), 70), ("p2", first, "first parent", (2,), 100)]
    assert passages[0].citation == "[ACC-P · Item 1A]"


def test_only_the_best_children_are_expanded(conn, add_parent):
    parents = [add_parent(f"parent {n}") for n in range(3)]
    children = [_candidate(n, parent=p) for n, p in enumerate(parents, start=1)]
    passages = parent_expansion(_ctx("parent_child", conn=conn, passages_k=2), children)
    assert _chunk_ids(passages) == [(1,), (2,)]


def test_a_parent_from_the_future_is_never_returned(conn, add_parent):
    child = _candidate(1, parent=add_parent("tomorrow's news", known="2026-06-01"))
    with pytest.raises(ChunkSetError, match="as of"):
        parent_expansion(_ctx("parent_child", conn=conn), [child])
    later = parent_expansion(_ctx("parent_child", conn=conn, as_of=date(2026, 7, 1)), [child])
    assert [p.text for p in later] == ["tomorrow's news"]  # so the date kept it out


def test_a_child_without_a_parent_is_an_error(conn, add_parent):
    children = [_candidate(1, parent=add_parent("a parent")), _candidate(2)]
    with pytest.raises(ChunkSetError, match="chunk 2"):
        parent_expansion(_ctx("parent_child", conn=conn), children)


def test_a_parent_that_does_not_fit_is_skipped_whole_and_the_next_is_tried(conn, add_parent):
    sizes = {"big": 80, "too big": 50, "small": 20}
    children = [_candidate(n, parent=add_parent(text, tokens=size))
                for n, (text, size) in enumerate(sizes.items(), start=1)]
    passages = parent_expansion(_ctx("parent_child", conn=conn, budget=100), children)
    assert [(p.passage_id, p.text) for p in passages] == [("p1", "big"), ("p2", "small")]


def test_no_candidates_need_no_query():
    assert parent_expansion(_ctx("parent_child", conn=None), []) == []


@pytest.mark.parametrize("chunk_set", ["standard", "small"])
def test_parent_expansion_is_refused_for_a_set_without_parents(chunk_set):
    text = f"""
base:
  router: rules
  rewrite: off
  search: {{meaning: on, keyword: all_words}}
  rerank: off
  context: parent_expansion
  generate: written
  check: standard
  chunk_set: {chunk_set}
  agent: off
  graph: off
  limits: {{leg_k: 50, search_top_k: 20, passages_k: 8}}
"""
    with pytest.raises(ConfigurationError, match="parent_child"):
        parse_configurations(text)
    allowed = parse_configurations(re.sub(r"chunk_set: \w+", "chunk_set: parent_child", text))
    assert allowed["base"].context == "parent_expansion"


# ---- context: dedup ----


def _words(start, stop):
    return " ".join(f"w{n}" for n in range(start, stop))


FOURTEEN = _words(0, 14)  # 14 words make 10 five-word sequences


@pytest.mark.parametrize(("shared_words", "kept"), [(12, [(1,)]), (11, [(1,), (2,)])],
                         ids=["8 of 10 shared: dropped", "7 of 10 shared: kept"])
def test_the_boundary_is_eight_tenths(shared_words, kept):
    other = _words(0, shared_words) + " " + _words(100, 114 - shared_words)
    chunks = [_candidate(1, FOURTEEN), _candidate(2, other)]
    assert _chunk_ids(dedup(_ctx("with_dedup"), chunks)) == kept


def test_the_smaller_chunk_decides_and_the_better_ranked_one_stays():
    small, large = FOURTEEN, _words(0, 60)
    ctx = _ctx("with_dedup")
    assert _chunk_ids(dedup(ctx, [_candidate(1, large), _candidate(2, small)])) == [(1,)]
    assert _chunk_ids(dedup(ctx, [_candidate(1, small), _candidate(2, large)])) == [(1,)]


def test_case_and_line_breaks_do_not_matter():
    chunks = [_candidate(1, FOURTEEN), _candidate(2, FOURTEEN.upper().replace(" ", "\n"))]
    assert _chunk_ids(dedup(_ctx("with_dedup"), chunks)) == [(1,)]


TABLE = f"{FOURTEEN} {_words(20, 40)} net sales were $416,161 million and margin 46.9%"


def _kept_of(*texts):
    chunks = [_candidate(n, text) for n, text in enumerate(texts, start=1)]
    return [chunk_id for (chunk_id,) in _chunk_ids(dedup(_ctx("with_dedup"), chunks))]


def test_a_repeat_with_the_same_figures_is_dropped():
    assert _kept_of(TABLE, TABLE.replace("were", "was")) == [1]
    assert _kept_of(TABLE, TABLE.replace("416,161", "416161")) == [1]  # the same number


@pytest.mark.parametrize(("old", "new"), [("416,161", "391,035"), ("46.9%", "46.2%"),
                                          ("$416,161 million", "$416,161 billion")])
def test_a_repeat_with_one_figure_changed_is_kept(old, new):
    assert _kept_of(TABLE, TABLE.replace(old, new)) == [1, 2]


def test_figures_are_checked_in_the_candidate_not_in_the_better_one():
    longer = f"{TABLE} and {_words(50, 90)} capital spending 12,715"
    assert _kept_of(longer, TABLE) == [1]     # every figure of the short one is in the long one
    assert _kept_of(TABLE, longer) == [1, 2]  # 12,715 would have been lost
    assert _kept_of(FOURTEEN, f"{FOURTEEN} 12,715") == [1, 2]  # no figures in the better one


def test_one_kept_chunk_must_hold_all_the_figures():
    base = _words(0, 40)
    assert _kept_of(f"{base} 111", f"{base} 222", f"{base} 111 222") == [1, 2, 3]
    assert _kept_of(f"{base} 111", f"{base} 222", f"{base} 222") == [1, 2]  # repeats the second


def test_the_same_figures_in_other_words_are_not_a_repeat():
    assert _kept_of(f"{_words(0, 20)} 416,161", f"{_words(50, 70)} 416,161") == [1, 2]


def test_two_companies_are_never_compared():
    chunks = [_candidate(1, FOURTEEN), _candidate(2, FOURTEEN, company=2)]
    assert _chunk_ids(dedup(_ctx("with_dedup"), chunks)) == [(1,), (2,)]


def test_a_chunk_is_only_compared_with_chunks_that_were_kept():
    # 2 repeats 1 and is dropped; 3 repeats 2 but shares only 6 of 10 sequences with 1.
    chunks = [_candidate(1, _words(0, 14)), _candidate(2, _words(2, 16)),
              _candidate(3, _words(4, 18))]
    assert _chunk_ids(dedup(_ctx("with_dedup"), chunks)) == [(1,), (3,)]


def test_a_dropped_chunk_is_replaced_by_the_next():
    chunks = [_candidate(1, FOURTEEN), _candidate(2, FOURTEEN), _candidate(3, _words(20, 34)),
              _candidate(4, _words(40, 54))]
    passages = dedup(_ctx("with_dedup", passages_k=2), chunks)
    assert [(p.passage_id, p.chunk_ids) for p in passages] == [("p1", (1,)), ("p2", (3,))]


def test_very_short_chunks():
    texts = ["Total revenue", "total revenue", "Net income", "", ""]
    chunks = [_candidate(n, text) for n, text in enumerate(texts, start=1)]
    kept = _chunk_ids(dedup(_ctx("with_dedup"), chunks))
    assert kept == [(1,), (3,), (4,), (5,)]  # no words: nothing to compare


def test_dedup_respects_the_budget():
    chunks = [_candidate(1, _words(0, 14), tokens=60), _candidate(2, _words(20, 34), tokens=50),
              _candidate(3, _words(40, 54), tokens=40)]
    passages = dedup(_ctx("with_dedup", budget=100), chunks)
    assert _chunk_ids(passages) == [(1,), (3,)]
    assert passages[1].text == _words(40, 54)  # whole
