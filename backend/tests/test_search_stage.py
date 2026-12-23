"""The search stage on a real (test) database with the stand-in embedder."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from us_rag.configurations import get_configuration
from us_rag.eval import harness
from us_rag.eval.golden import Question
from us_rag.models.base import ModelSet
from us_rag.models.stand_in import StandInEmbedder
from us_rag.query import retrieve as old
from us_rag.query.stages.search import _hydrate, search
from us_rag.query.stages.types import QuestionContext, SearchQuery
from us_rag.settings import Settings
from us_rag.store.chunksets import ChunkSetError, load_chunk_set
from us_rag.trace import Trace

QUESTION = "supply chain risk"


@pytest.fixture
def corpus(stand_in_chunks):
    return {
        "aapl": stand_in_chunks("AAPL", "Item 1A", "supply chain risk and supplier risk"),
        "aapl_far": stand_in_chunks("AAPL", "Item 7", "net income grew", token_count=7),
        "msft": stand_in_chunks("MSFT", "Item 1A", "supply chain risk in data centers"),
        "future": stand_in_chunks("AAPL", "Item 1A", "supply chain risk", known="2026-06-01"),
    }


@pytest.fixture
def ctx(conn):
    def make(configuration="today", *, companies=(), as_of=date(2026, 3, 1), identity="stand-in",
             **changes):
        return QuestionContext(
            conn=conn, question=QUESTION, as_of=as_of,
            configuration=replace(get_configuration(configuration), **changes),
            settings=Settings(), models=ModelSet(embedder=StandInEmbedder(identity=identity)),
            trace=Trace(QUESTION, as_of), company_ids=companies)
    return make


def _ids(candidates):
    return [c.chunk_id for c in candidates]


@pytest.mark.parametrize("configuration", ["today", "meaning_only"])
def test_a_future_chunk_is_never_returned_even_when_it_matches_best(ctx, corpus, configuration):
    found = _ids(search(ctx(configuration), [SearchQuery(QUESTION)]))
    assert corpus["future"] not in found and corpus["aapl"] in found
    later = _ids(search(ctx(configuration, as_of=date(2026, 7, 1)), [SearchQuery(QUESTION)]))
    assert corpus["future"] in later[:2]  # so the filter, not the ranking, kept it out


def test_a_future_chunk_is_not_returned_even_when_its_id_is_passed_in(ctx, conn, corpus, monkeypatch):
    chunk_set = load_chunk_set(conn, "standard", "stand-in")
    fused = [(corpus["future"], 0.9), (corpus["aapl"], 0.5)]
    (found,) = _hydrate(ctx(), chunk_set, fused, {corpus["future"]: 1, corpus["aapl"]: 2}, {})
    assert (found.chunk_id, found.fused_rank, found.dense_rank) == (corpus["aapl"], 1, 2)
    assert len(_hydrate(ctx(as_of=date(2026, 7, 1)), chunk_set, fused, {}, {})) == 2
    # the retriever from before R1, with legs that forget the date
    monkeypatch.setattr(old, "embed_query", lambda text: [0.0])
    for leg in ("dense_leg", "sparse_leg"):
        monkeypatch.setattr(old, leg, lambda *a, **k: [corpus["future"], corpus["aapl"]])
    assert [h.chunk_id for h in old.retrieve(conn, QUESTION, as_of=date(2026, 3, 1))] == [corpus["aapl"]]
    assert len(old.retrieve(conn, QUESTION, as_of=date(2026, 7, 1))) == 2


def test_the_first_evaluation_reads_no_future_chunk_by_its_id(conn, corpus, monkeypatch):
    ids = [corpus["future"], corpus["aapl"]]
    assert harness._keys_for(conn, ids, date(2026, 3, 1)) == [("AAPL-2025-01-01", "Item 1A")]
    assert len(harness._keys_for(conn, ids, date(2026, 7, 1))) == 2
    # through the two retrievers, with legs that forget the date
    monkeypatch.setattr(harness, "embed_query", lambda text: [0.0])
    question = Question(id="F1", question=QUESTION, kind="factual", category="narrative",
                        as_of=date(2026, 3, 1), company="AAPL", gold=[])
    for leg, retriever in (("dense_leg", harness.dense_retriever),
                           ("sparse_leg", harness.sparse_retriever)):
        monkeypatch.setattr(harness, leg, lambda *a, **k: ids)
        assert retriever(conn)(question) == [("AAPL-2025-01-01", "Item 1A")]


def test_company_filter_from_the_context_or_from_the_query(ctx, corpus, company_id):
    aapl, msft = company_id("AAPL"), company_id("MSFT")
    found = search(ctx(companies=(aapl,)), [SearchQuery(QUESTION)])
    assert {c.company_id for c in found} == {aapl}
    found = search(ctx(companies=(aapl, msft)), [SearchQuery(QUESTION, company_ids=(msft,))])
    assert {c.company_id for c in found} == {msft}


def test_same_result_as_the_retriever_before_r1(ctx, conn, corpus, monkeypatch):
    monkeypatch.setattr(old, "embed_query", lambda text: StandInEmbedder().embed([text])[0].dense)
    before = old.retrieve(conn, QUESTION, as_of=date(2026, 3, 1))
    after = search(ctx(), [SearchQuery(QUESTION)])
    assert [(h.chunk_id, h.rrf_score, h.dense_rank, h.sparse_rank) for h in before] == [
        (c.chunk_id, c.fused_score, c.dense_rank, c.keyword_rank) for c in after]


def test_ranks_limits_and_optional_columns(ctx, corpus):
    found = search(ctx(), [SearchQuery(QUESTION)])
    assert [c.fused_rank for c in found] == [1, 2, 3]
    far = next(c for c in found if c.chunk_id == corpus["aapl_far"])
    assert far.keyword_rank is None and far.dense_rank == 3 and far.token_count == 7
    assert len(search(ctx(search_top_k=1), [SearchQuery(QUESTION)])) == 1


def test_an_imagined_answer_skips_keyword_search(ctx, corpus):
    found = search(ctx(), [SearchQuery(QUESTION, kind="hypothetical", keyword=False)])
    assert all(c.keyword_rank is None for c in found)


def test_vectors_from_another_embedder_are_refused(ctx, corpus):
    with pytest.raises(ChunkSetError, match="some-server"):
        search(ctx(identity="some-server"), [SearchQuery(QUESTION)])


def test_the_trace_names_the_chunk_set(ctx, corpus):
    context = ctx()
    search(context, [SearchQuery(QUESTION)])
    assert context.trace.chunk_set["name"] == "standard"
