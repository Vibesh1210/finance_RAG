"""The keyword versions `any_words` and `learned_sparse`, and how several searches are fused.
A real (test) database with the stand-in embedder."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from us_rag.configurations import get_configuration
from us_rag.models.base import Embedding, ModelBadReply, ModelSet
from us_rag.models.stand_in import StandInEmbedder
from us_rag.query.retrieve import RRF_K
from us_rag.query.stages.search import all_words_leg, any_words_leg, learned_sparse_leg, search
from us_rag.query.stages.types import QuestionContext, SearchQuery
from us_rag.settings import Settings
from us_rag.store.chunksets import ChunkSetError, load_chunk_set, sparse_literal
from us_rag.trace import Trace

QUESTION = "supply chain risk"
AS_OF = date(2026, 3, 1)
NEW_LEGS = pytest.mark.parametrize(
    "leg", [any_words_leg, learned_sparse_leg], ids=["any_words", "learned_sparse"])


@pytest.fixture
def add(conn, stand_in_chunks):
    """Like `stand_in_chunks`, but each chunk also gets its sparse vector."""
    conn.execute("UPDATE chunk_sets SET has_sparse = TRUE WHERE name = 'standard'")

    def store(ticker, text, **options):
        chunk_id = stand_in_chunks(ticker, "Item 1A", text, **options)
        weights = StandInEmbedder().embed([text], sparse=True)[0].sparse
        conn.execute("UPDATE chunks SET sparse = %s::sparsevec WHERE chunk_id = %s",
                     (sparse_literal(weights), chunk_id))
        return chunk_id

    return store


@pytest.fixture
def ctx(conn):
    def make(configuration="today", *, companies=(), as_of=AS_OF, embedder=None, **changes):
        return QuestionContext(
            conn=conn, question=QUESTION, as_of=as_of,
            configuration=replace(get_configuration(configuration), **changes),
            settings=Settings(), models=ModelSet(embedder=embedder or StandInEmbedder()),
            trace=Trace(QUESTION, as_of), company_ids=companies)
    return make


def _run(leg, context, text=QUESTION, **query):
    vector = StandInEmbedder().embed([text], sparse=True)[0]
    chunk_set = load_chunk_set(context.conn, "standard", "stand-in")
    return leg(context, chunk_set, SearchQuery(text, **query), vector)


# ---- both new legs ----


@NEW_LEGS
def test_more_matching_words_rank_higher_and_no_match_is_left_out(leg, ctx, add):
    one = add("AAPL", "risk")
    three = add("AAPL", "supply chain risk")
    two = add("AAPL", "supply risk")
    add("AAPL", "net income grew")
    assert _run(leg, ctx()) == [three, two, one]


@NEW_LEGS
def test_equal_matches_are_ordered_by_chunk_id(leg, ctx, add):
    same = [add("AAPL", "supply chain risk") for _ in range(3)]
    assert _run(leg, ctx()) == same


@NEW_LEGS
def test_the_date_filter_is_part_of_the_search(leg, ctx, add):
    valid = add("AAPL", "risk")
    future = add("AAPL", "supply chain risk", known="2026-06-01")
    # With room for one row, a filter applied afterwards would leave nothing.
    assert _run(leg, ctx(leg_k=1)) == [valid]
    assert _run(leg, ctx(leg_k=1, as_of=date(2026, 7, 1))) == [future]


@NEW_LEGS
def test_the_company_filter_is_part_of_the_search(leg, ctx, add, company_id):
    aapl, msft = company_id("AAPL"), company_id("MSFT")
    best = add("AAPL", "supply chain risk")
    weaker = add("MSFT", "risk")
    assert _run(leg, ctx(leg_k=1)) == [best]
    assert _run(leg, ctx(leg_k=1, companies=(msft,))) == [weaker]
    assert _run(leg, ctx(leg_k=1, companies=(aapl, msft)), company_ids=(msft,)) == [weaker]


# ---- any_words ----


def test_any_words_finds_what_all_words_misses(ctx, add):
    chunk = add("AAPL", "suppliers face component shortages")
    question = "Which component shortages worry Apple?"
    assert _run(all_words_leg, ctx(), question) == []
    assert _run(any_words_leg, ctx(), question) == [chunk]


def test_distinct_words_count_before_repetition(ctx, add):
    repeated = add("AAPL", "risk " * 30)
    varied = add("AAPL", "supply of parts, and in another place entirely, some risk")
    assert _run(any_words_leg, ctx()) == [varied, repeated]


def test_repetition_decides_between_equal_word_counts(ctx, add):
    once = add("AAPL", "risk")
    often = add("AAPL", "risk risk risk")
    assert _run(any_words_leg, ctx()) == [often, once]


@pytest.mark.parametrize("text", ["", "   ", "what is the", "& | !", "'", "\\", "()<->:*"])
def test_a_question_without_usable_words_finds_nothing(ctx, add, text):
    add("AAPL", "what is the supply chain risk")
    assert _run(any_words_leg, ctx(), text) == []


@pytest.mark.parametrize("text", [
    "risk & | ! supply", "risk' | 'supply", "!risk <-> supply:*", 'risk "supply', "risk\\ supply\\'",
    "'risk'':* \\' supply", "risk'); DROP TABLE chunks; -- supply", "%(as_of)s risk %s supply",
    "-risk or supply"])
def test_query_syntax_in_the_question_is_only_text(ctx, add, text):
    both = add("AAPL", "supply risk")
    one = add("AAPL", "risk")
    other = add("AAPL", "net income grew")
    found = _run(any_words_leg, ctx(), text)
    assert found == [both, one] and other not in found


@pytest.mark.parametrize("text", [
    "/usr/o'brien/x\\y", "http://example.com/a'b\\c|d&e", "a\\'b", "R&D O'Reilly's AT&T"])
def test_unusual_words_find_the_chunk_that_contains_them(ctx, add, text):
    chunk = add("AAPL", f"see {text} there")
    assert _run(any_words_leg, ctx(), text) == [chunk]


# ---- learned_sparse ----


def test_learned_sparse_weighs_words(ctx, add):
    risk, supply = add("AAPL", "risk"), add("AAPL", "supply")
    weights = {}
    for word, weight in (("risk", 0.1), ("supply", 0.9)):
        weights |= {token: weight for token in StandInEmbedder().embed([word], sparse=True)[0].sparse}
    context = ctx()
    chunk_set = load_chunk_set(context.conn, "standard", "stand-in")
    found = learned_sparse_leg(context, chunk_set, SearchQuery(QUESTION), Embedding([], weights))
    assert found == [supply, risk]


def test_learned_sparse_without_weights_or_stored_vectors_finds_nothing(ctx, add, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", QUESTION)  # its `sparse` column is empty
    assert _run(learned_sparse_leg, ctx()) == []
    add("AAPL", QUESTION)
    context = ctx()
    chunk_set = load_chunk_set(context.conn, "standard", "stand-in")
    assert learned_sparse_leg(context, chunk_set, SearchQuery(""), Embedding([], {})) == []


def test_learned_sparse_needs_a_set_with_sparse_vectors(ctx, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", QUESTION)
    with pytest.raises(ChunkSetError, match="make index SET=standard SPARSE=1"):
        search(ctx("keyword_learned_sparse"), [SearchQuery(QUESTION)])


def test_an_embedder_without_sparse_vectors_is_an_error(ctx, add):
    with pytest.raises(ModelBadReply):
        search(ctx("keyword_learned_sparse", embedder=StandInEmbedder(supports_sparse=False)),
               [SearchQuery(QUESTION)])


# ---- through search() ----


@pytest.mark.parametrize("configuration", ["keyword_any_words", "keyword_learned_sparse"])
def test_both_ranks_and_the_fused_score_are_on_each_candidate(ctx, add, configuration):
    best = add("AAPL", "supply chain risk")
    partial = add("AAPL", "supply of many other unrelated things")
    unrelated = add("AAPL", "net income grew")
    add("AAPL", "supply chain risk", known="2026-06-01")
    found = search(ctx(configuration), [SearchQuery(QUESTION)])
    assert [(c.chunk_id, c.dense_rank, c.keyword_rank) for c in found] == [
        (best, 1, 1), (partial, 2, 2), (unrelated, 3, None)]
    assert found[0].fused_score == pytest.approx(2 / (RRF_K + 1))
    assert found[2].fused_score == pytest.approx(1 / (RRF_K + 3))


def test_every_text_is_searched_and_all_lists_are_fused(ctx, add):
    first, second = add("AAPL", "alpha"), add("AAPL", "beta")
    found = search(ctx("keyword_any_words"), [SearchQuery("alpha"), SearchQuery("beta")])
    # Each chunk: 1st and 2nd by meaning, 1st by keyword in one search. Equal: lower ID first.
    assert [c.chunk_id for c in found] == [first, second]
    assert [(c.dense_rank, c.keyword_rank) for c in found] == [(1, 1), (1, 1)]
    expected = 2 / (RRF_K + 1) + 1 / (RRF_K + 2)
    assert [c.fused_score for c in found] == pytest.approx([expected, expected])


def test_one_search_per_company_keeps_both_companies_in_view(ctx, add, company_id):
    aapl, msft = company_id("AAPL"), company_id("MSFT")
    for _ in range(4):
        add("AAPL", "supply chain risk")
    add("MSFT", "supply risk among many other unrelated things")
    context = ctx("keyword_any_words", companies=(aapl, msft), search_top_k=2)
    assert {c.company_id for c in search(context, [SearchQuery(QUESTION)])} == {aapl}
    per_company = [SearchQuery(QUESTION, "per_company", (c,)) for c in (aapl, msft)]
    assert {c.company_id for c in search(context, per_company)} == {aapl, msft}


def test_a_text_used_twice_is_embedded_once(ctx, add, company_id):
    add("AAPL", QUESTION)
    embedder = StandInEmbedder()
    search(ctx(embedder=embedder),
           [SearchQuery(QUESTION, company_ids=(company_id(t),)) for t in ("AAPL", "MSFT")])
    assert embedder.calls == [[QUESTION]]
