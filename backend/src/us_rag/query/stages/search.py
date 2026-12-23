"""Stage 2, search: find candidate chunks by meaning and by words, then fuse (HLD §8.4.2).
Owner: engineer C. Meaning search and the `all_words` keyword version are complete.

The as-of date and the company filter are part of the SQL in every leg, never a filter
applied afterwards. A leg returns chunk IDs, best first.
"""

from __future__ import annotations

from collections.abc import Sequence

import psycopg
from psycopg import sql

from us_rag.models.base import Embedding
from us_rag.query.retrieve import rrf_fuse
from us_rag.query.stages.types import Candidate, QuestionContext, SearchQuery
from us_rag.store.chunksets import ChunkSet, load_chunk_set, vector_literal

# pgvector's defaults look at 40 neighbours and filter afterwards. Measured on our data with
# the index in use: a search limited to Apple then returned 0 to 5 rows instead of 50. With
# these two settings it returned all 50. (Today the planner prefers an exact scan anyway.)
HNSW_EF_SEARCH = 200
HNSW_ITERATIVE_SCAN = "strict_order"


def _filters(ctx: QuestionContext, query: SearchQuery) -> tuple[sql.SQL, dict]:
    """The WHERE conditions every leg must start with, and their values."""
    companies = query.company_ids if query.company_ids is not None else ctx.company_ids
    if companies:
        return (sql.SQL("knowledge_time <= %(as_of)s AND company_id = ANY(%(companies)s)"),
                {"as_of": ctx.as_of, "companies": list(companies)})
    return sql.SQL("knowledge_time <= %(as_of)s"), {"as_of": ctx.as_of}


def dense_leg(ctx: QuestionContext, chunk_set: ChunkSet, query: SearchQuery,
              vector: Embedding) -> list[int]:
    """Meaning search: smallest cosine distance first."""
    where, values = _filters(ctx, query)
    statement = sql.SQL(
        "SELECT chunk_id FROM {table} WHERE {where} AND embedding IS NOT NULL"
        " ORDER BY embedding <=> %(vector)s::vector, chunk_id LIMIT %(k)s"
    ).format(table=sql.Identifier(chunk_set.table_name), where=where)
    values |= {"vector": vector_literal(vector.dense), "k": ctx.configuration.leg_k}
    with ctx.conn.transaction():  # the two settings last until this transaction ends
        ctx.conn.execute("SELECT set_config('hnsw.ef_search', %s, true),"
                         " set_config('hnsw.iterative_scan', %s, true)",
                         (str(HNSW_EF_SEARCH), HNSW_ITERATIVE_SCAN))
        return _ids(ctx.conn, statement, values)


def all_words_leg(ctx: QuestionContext, chunk_set: ChunkSet, query: SearchQuery,
                  vector: Embedding) -> list[int]:
    """Keyword search as before R1: a chunk must contain every word of the query."""
    where, values = _filters(ctx, query)
    statement = sql.SQL(
        "SELECT chunk_id FROM {table} WHERE {where}"
        " AND tsv @@ websearch_to_tsquery('english', %(text)s)"
        " ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', %(text)s)) DESC, chunk_id"
        " LIMIT %(k)s"
    ).format(table=sql.Identifier(chunk_set.table_name), where=where)
    return _ids(ctx.conn, statement, values | {"text": query.text, "k": ctx.configuration.leg_k})


def any_words_leg(ctx: QuestionContext, chunk_set: ChunkSet, query: SearchQuery,
                  vector: Embedding) -> list[int]:
    """Keyword search where a chunk may match on some words and ranks higher on more.

    Build the query in SQL from the text's own lexemes joined with OR, so user text never
    reaches to_tsquery as syntax. Order by the number of distinct query words present, then
    ts_rank_cd, then chunk_id. No usable word (only stop words): return [].
    """
    raise NotImplementedError("engineer C: search any_words")


def learned_sparse_leg(ctx: QuestionContext, chunk_set: ChunkSet, query: SearchQuery,
                       vector: Embedding) -> list[int]:
    """Keyword search with bge-m3's learned word weights.

    Uses vector.sparse (search() asks the embedder for it) and `sparse <#> %s::sparsevec`,
    pgvector's NEGATIVE inner product, ascending, keeping only rows below 0 (at least one
    shared token). Raise ChunkSetError if not chunk_set.has_sparse, naming the command
    `make index SET=<name> SPARSE=1`. Use store.chunksets.sparse_literal.
    """
    raise NotImplementedError("engineer C: search learned_sparse")


VERSIONS = {"off": None, "all_words": all_words_leg, "any_words": any_words_leg,
            "learned_sparse": learned_sparse_leg}


def _ids(conn: psycopg.Connection, statement: sql.Composed, values: dict) -> list[int]:
    return [row[0] for row in conn.execute(statement, values).fetchall()]


def search(ctx: QuestionContext, queries: Sequence[SearchQuery]) -> list[Candidate]:
    """Run the switched-on legs for every query, fuse all lists with reciprocal rank fusion
    and return the best `search_top_k` chunks with their text and source."""
    configuration = ctx.configuration
    embedder = ctx.require_embedder()
    chunk_set = load_chunk_set(ctx.conn, configuration.chunk_set, embedder.identity)
    ctx.trace.chunk_set = {"name": chunk_set.name, "table_name": chunk_set.table_name,
                           "embedder_identity": chunk_set.embedder_identity}
    keyword_leg = VERSIONS[configuration.keyword]
    wants_sparse = configuration.keyword == "learned_sparse"
    vectors: list[Embedding] = [Embedding([])] * len(queries)
    if configuration.meaning or wants_sparse:
        vectors = embedder.embed([q.text for q in queries], sparse=wants_sparse)

    dense_lists, keyword_lists = [], []
    for query, vector in zip(queries, vectors):
        if configuration.meaning:
            dense_lists.append(dense_leg(ctx, chunk_set, query, vector))
        if keyword_leg and (query.keyword or not configuration.meaning):
            keyword_lists.append(keyword_leg(ctx, chunk_set, query, vector))

    fused = rrf_fuse([*dense_lists, *keyword_lists], top_k=configuration.search_top_k)
    return _hydrate(ctx.conn, chunk_set, fused, _best_ranks(dense_lists), _best_ranks(keyword_lists))


def _best_ranks(lists: Sequence[Sequence[int]]) -> dict[int, int]:
    best: dict[int, int] = {}
    for ranking in lists:
        for rank, chunk_id in enumerate(ranking, start=1):
            best[chunk_id] = min(rank, best.get(chunk_id, rank))
    return best


def _hydrate(conn: psycopg.Connection, chunk_set: ChunkSet, fused: list[tuple[int, float]],
             dense: dict[int, int], keyword: dict[int, int]) -> list[Candidate]:
    statement = sql.SQL(
        "SELECT chunk_id, accession, company_id, doc_type, section, knowledge_time, text,"
        " parent_id, token_count FROM {} WHERE chunk_id = ANY(%(ids)s)"
    ).format(sql.Identifier(chunk_set.table_name))
    rows = {r[0]: r for r in conn.execute(statement, {"ids": [i for i, _ in fused]}).fetchall()}
    return [
        Candidate(*rows[chunk_id][:7], fused_score=score, fused_rank=rank,
                  dense_rank=dense.get(chunk_id), keyword_rank=keyword.get(chunk_id),
                  parent_id=rows[chunk_id][7], token_count=rows[chunk_id][8])
        for rank, (chunk_id, score) in enumerate(fused, start=1)
    ]
