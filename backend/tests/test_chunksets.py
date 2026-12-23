"""The chunk-set register and migration 004."""

from __future__ import annotations

import psycopg
import pytest

from us_rag.models.in_process_embedder import InProcessEmbedder
from us_rag.store.chunksets import (
    ChunkSetError,
    load_chunk_set,
    register_chunk_set,
    sparse_literal,
    table_name_for,
    vector_literal,
)

RULE = {"target_tokens": 400, "overlap_tokens": 50, "token_counter": "bge-m3"}


def test_literals():
    assert vector_literal([1, 0.5]) == "[1.0000000,0.5000000]"
    assert sparse_literal({7: 0.5, 0: 1.0, 3: 0.0}) == "{1:1.0000000,8:0.5000000}/250002"


def test_table_names_differ_by_embedder():
    assert table_name_for("small", "a") != table_name_for("small", "b")
    assert table_name_for("small", "a").startswith("chunks_small_")


def test_existing_chunks_are_the_standard_set_of_the_in_process_embedder(conn):
    found = load_chunk_set(conn, "standard", InProcessEmbedder().identity)
    assert (found.table_name, found.status, found.has_sparse) == ("chunks", "complete", False)


def test_another_embedder_is_refused(conn):
    """The command in the message must select the embedder that is missing the set: plain
    `make index` may select the one that has it."""
    with pytest.raises(ChunkSetError, match="EMBED_PROVIDER=http EMBED_URL=.* make index SET=standard"):
        load_chunk_set(conn, "standard", "BAAI/bge-m3/http/2048/normalized")
    with pytest.raises(ChunkSetError, match="`make index SET=small`"):
        load_chunk_set(conn, "small", InProcessEmbedder().identity)


def test_register_creates_a_table_and_resumes(conn):
    first = register_chunk_set(conn, "small", "stand-in", RULE)
    assert first.status == "building"
    assert register_chunk_set(conn, "small", "stand-in", RULE) == first
    with pytest.raises(ChunkSetError, match="still being built"):
        load_chunk_set(conn, "small", "stand-in")
    with pytest.raises(ChunkSetError, match="exists with rule"):
        register_chunk_set(conn, "small", "stand-in", {**RULE, "target_tokens": 1})


def test_a_new_chunk_table_has_its_own_indexes_and_shared_ids(conn, company_id, stand_in_chunks):
    made = register_chunk_set(conn, "small", "stand-in", RULE)
    conn.execute("UPDATE chunk_sets SET status = 'complete' WHERE name = 'small'")
    indexes = " ".join(r[0] for r in conn.execute(
        "SELECT indexdef FROM pg_indexes WHERE tablename = %s", (made.table_name,)))
    assert "hnsw" in indexes and "gin" in indexes
    first = stand_in_chunks("AAPL", "Item 1A", "supply risk")
    second = stand_in_chunks("AAPL", "Item 1A", "supply risk", chunk_set="small")
    assert second > first  # one sequence: IDs are unique across sets
    assert conn.execute("SELECT count(*) FROM chunks").fetchone()[0] == 1


def test_sparse_vectors_store_and_compare(conn, stand_in_chunks):
    chunk = stand_in_chunks("AAPL", "Item 1A", "supply risk")
    conn.execute("UPDATE chunks SET sparse = %s::sparsevec WHERE chunk_id = %s",
                 (sparse_literal({0: 2.0, 250001: 1.0}), chunk))
    score = conn.execute("SELECT -(sparse <#> %s::sparsevec) FROM chunks WHERE chunk_id = %s",
                         (sparse_literal({0: 3.0}), chunk)).fetchone()[0]
    assert score == 6.0


def test_bad_table_names_are_refused(conn):
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("SELECT create_chunk_table('facts')")
