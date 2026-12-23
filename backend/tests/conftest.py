"""Test DB: dropped and rebuilt from migrations + seeds each session — every pytest
run is also a from-scratch migration test. Tests never commit; the function-scoped
`conn` rolls back, so tests are isolated without violating the append-only trigger.

Each pytest process gets its own database (named after its process ID), so several people
or agents can run the tests at the same time without dropping each other's."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import psycopg
import pytest
from psycopg import sql

from us_rag.db import database_url
from us_rag.models.stand_in import StandInEmbedder
from us_rag.store.chunksets import load_chunk_set, vector_literal
from us_rag.store.migrate import migrate
from us_rag.store.seed import seed_fiscal_calendars, seed_security_master

TEST_DB = f"usrag_test_{os.getpid()}"
_SETUP_LOCK = 7_037_001  # migrations touch roles, which all databases share: one at a time

# A test that forgets to pass stand-in models must not reach a real one through .env.dev.
os.environ.update(LLM_PROVIDER="none", RERANK_PROVIDER="none", AGENT_ENABLED="false")


@pytest.fixture(scope="session")
def db_url():
    base = database_url()
    url = base.rsplit("/", 1)[0] + f"/{TEST_DB}"
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute("SELECT pg_advisory_lock(%s)", (_SETUP_LOCK,))
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DB}")
        migrate(url)
        seed_security_master(url)
        seed_fiscal_calendars(url)
    yield url
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")


@pytest.fixture
def conn(db_url: str):
    connection = psycopg.connect(db_url)
    yield connection
    connection.rollback()
    connection.close()


@pytest.fixture
def company_id(conn):
    """company_id lookup helper: company_id('NVDA')."""

    def lookup(ticker: str) -> int:
        row = conn.execute(
            "SELECT company_id FROM tickers WHERE ticker = %s", (ticker,)
        ).fetchone()
        assert row, f"ticker {ticker} not seeded"
        return row[0]

    return lookup


@pytest.fixture
def stand_in_chunks(conn, company_id):
    """A small searchable corpus: `add(ticker, section, text, known="2025-01-01", ...)` stores
    one chunk, embedded by the stand-in embedder, and returns its chunk_id. The `standard`
    set is re-labelled as built by the stand-in, so a search with it is accepted."""
    embedder = StandInEmbedder()
    conn.execute("UPDATE chunk_sets SET embedder_identity = %s WHERE name = 'standard'",
                 (embedder.identity,))

    def add(ticker: str, section: str, text: str, *, known: str = "2025-01-01",
            accession: str | None = None, doc_type: str = "10-K", chunk_set: str = "standard",
            parent_id: int | None = None, token_count: int | None = None) -> int:
        table = load_chunk_set(conn, chunk_set, embedder.identity).table_name
        accession = accession or f"{ticker}-{known}"
        known_at = datetime.fromisoformat(known).replace(tzinfo=timezone.utc)
        conn.execute(
            "INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime)"
            " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (accession) DO NOTHING",
            (accession, company_id(ticker), doc_type, known_at.date(), known_at))
        vector = embedder.embed([text])[0].dense
        return conn.execute(
            sql.SQL("INSERT INTO {} (accession, company_id, doc_type, section, knowledge_time,"
                    " text, embedding, parent_id, token_count)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s::vector, %s, %s) RETURNING chunk_id"
                    ).format(sql.Identifier(table)),
            (accession, company_id(ticker), doc_type, section, known_at, text,
             vector_literal(vector), parent_id, token_count)).fetchone()[0]

    return add


def pytest_collection_modifyitems(config, items):
    """A test that touches the database — directly via `db_url`, or through `conn` /
    `company_id`, which depend on it — is an *integration* test; everything else is a
    *unit* test that runs with no services. Marking by fixture keeps the split automatic:
    a new DB test is classified correctly without anyone remembering a marker."""
    for item in items:
        if "db_url" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.integration)
