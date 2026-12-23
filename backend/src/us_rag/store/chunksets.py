"""The register of chunk sets (R1_lld.md §7). A chunk set is one complete way of cutting the
filings into passages, embedded by one embedder. It is identified by (name, embedder
identity) and owns one table shaped like `chunks`.

A search asks for a set by name AND by the identity of the embedder it is about to use. A
set built by a different embedder is therefore never found by mistake (HLD §8.8), and moving
the embedder to a server needs a new indexing run but no code or configuration change.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import psycopg

from us_rag.models.base import SPARSE_DIMENSIONS


class ChunkSetError(LookupError):
    """The chunk set does not exist for this embedder, or is not complete."""


@dataclass(frozen=True)
class ChunkSet:
    name: str
    embedder_identity: str
    table_name: str
    chunking_rule: dict
    has_sparse: bool
    status: str  # building | complete
    chunk_count: int | None


_COLUMNS = ("name, embedder_identity, table_name, chunking_rule, has_sparse, status, chunk_count")


def find_chunk_set(conn: psycopg.Connection, name: str, embedder_identity: str) -> ChunkSet | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM chunk_sets WHERE name = %s AND embedder_identity = %s",
        (name, embedder_identity)).fetchone()
    return ChunkSet(*row) if row else None


def load_chunk_set(conn: psycopg.Connection, name: str, embedder_identity: str) -> ChunkSet:
    """The set to search. Raises ChunkSetError unless it exists and is complete."""
    found = find_chunk_set(conn, name, embedder_identity)
    if found is None:
        raise ChunkSetError(
            f"no chunk set {name!r} built with embedder {embedder_identity!r}; "
            f"build it with {_build_command(name, embedder_identity)}")
    if found.status != "complete":
        raise ChunkSetError(f"chunk set {name!r} is still being built; "
                            f"resume with {_build_command(name, embedder_identity)}")
    return found


def _build_command(name: str, embedder_identity: str) -> str:
    """`make index` builds for the embedder its own settings select. That may be another one
    than the caller's (the API container has its own), so a served one is named."""
    if "/http/" in embedder_identity:
        return (f"`EMBED_PROVIDER=http EMBED_URL=<the model server> make index SET={name}`"
                " (on the machine with the filings)")
    return f"`make index SET={name}`"


def table_name_for(name: str, embedder_identity: str) -> str:
    digest = hashlib.sha256(embedder_identity.encode()).hexdigest()[:8]
    return f"chunks_{name}_{digest}"


def register_chunk_set(conn: psycopg.Connection, name: str, embedder_identity: str,
                       chunking_rule: Mapping) -> ChunkSet:
    """The register row, created with its empty table if needed (status `building`). Calling
    it again returns the existing row, so a stopped run can resume; a different chunking rule
    under the same name is refused. Needs the owner connection. Does not commit."""
    found = find_chunk_set(conn, name, embedder_identity)
    if found is not None:
        if found.chunking_rule != dict(chunking_rule):
            raise ChunkSetError(f"chunk set {name!r} exists with rule {found.chunking_rule}, "
                                f"not {dict(chunking_rule)}")
        return found
    table = table_name_for(name, embedder_identity)
    conn.execute("SELECT create_chunk_table(%s)", (table,))
    conn.execute(
        "INSERT INTO chunk_sets (name, embedder_identity, table_name, chunking_rule)"
        " VALUES (%s, %s, %s, %s)",
        (name, embedder_identity, table, json.dumps(dict(chunking_rule))))
    return find_chunk_set(conn, name, embedder_identity)


# ---- vectors as SQL text (no extra driver package needed) ----


def vector_literal(values: Sequence[float]) -> str:
    """For `%s::vector`. Seven decimals, exactly as the stored chunks were written."""
    return "[" + ",".join(f"{v:.7f}" for v in values) + "]"


def sparse_literal(weights: Mapping[int, float]) -> str:
    """For `%s::sparsevec`. Token IDs count from 0; pgvector positions count from 1."""
    entries = ",".join(f"{i + 1}:{w:.7f}" for i, w in sorted(weights.items()) if w > 0)
    return "{" + entries + "}/" + str(SPARSE_DIMENSIONS)
