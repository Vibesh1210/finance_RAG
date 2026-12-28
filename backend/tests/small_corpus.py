"""A very small copy of the real data: enough for one question of every kind, on stand-in models.
Used by test_end_to_end.py and by the R1 gate's checks that need no loaded data (gates/r1.py).

The figures and filing IDs are real; the passages are written for the tests. The filing LEAK is
dated after AS_OF and is the best match for several questions, so any leak shows at once.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal

import psycopg
from psycopg import sql

from us_rag.models.stand_in import StandInEmbedder
from us_rag.query.metrics import seed_metric_mappings
from us_rag.store.chunksets import register_chunk_set, sparse_literal, vector_literal

AS_OF = date(2026, 3, 1)
APPLE, MICROSOFT, NVIDIA = "0000320193-25-000079", "0000950170-25-100235", "0001045810-25-000023"
LEAK = "9999999999-27-000001"
FILINGS = [  # ticker, accession, form, public since
    ("AAPL", APPLE, "10-K", "2025-10-31"), ("MSFT", MICROSOFT, "10-K", "2025-07-30"),
    ("NVDA", NVIDIA, "10-K", "2025-02-26"), ("AAPL", LEAK, "10-K", "2027-01-05")]
YEARS = [  # ticker, fiscal year, first day, last day
    ("AAPL", 2024, "2023-10-01", "2024-09-28"), ("AAPL", 2025, "2024-09-29", "2025-09-27"),
    ("MSFT", 2025, "2024-07-01", "2025-06-30"),
    ("NVDA", 2024, "2023-01-30", "2024-01-28"), ("NVDA", 2025, "2024-01-29", "2025-01-26")]
SALES = "RevenueFromContractWithCustomerExcludingAssessedTax"
FACTS = [  # ticker, fiscal year, tag, value, accession
    ("AAPL", 2025, SALES, 416_161_000_000, APPLE), ("AAPL", 2024, SALES, 391_035_000_000, APPLE),
    ("AAPL", 2025, "GrossProfit", 195_201_000_000, APPLE),
    ("AAPL", 2024, "GrossProfit", 180_683_000_000, APPLE),
    ("MSFT", 2025, SALES, 281_724_000_000, MICROSOFT),
    ("NVDA", 2025, "Revenues", 130_497_000_000, NVIDIA),
    ("NVDA", 2024, "Revenues", 60_922_000_000, NVIDIA),
    ("AAPL", 2025, SALES, 999_999_000_000, LEAK)]
CHUNKS = [  # ticker, accession, section, text
    ("AAPL", APPLE, "Item 1A", "Risks to the supply chain: Apple depends on outside partners in a"
     " few countries, and a disruption there could delay products."),
    ("AAPL", APPLE, "Item 7", "Gross margin percentage was 46.9% in 2025 and 46.2% in 2024. The"
     " change was due to a different mix of products and to cost savings."),
    ("AAPL", APPLE, "Item 7", "iPhone net sales were $209,586 million in 2025, up 4% from 2024."),
    ("MSFT", MICROSOFT, "Item 1A", "Risks related to artificial intelligence: Microsoft may face"
     " harm to its reputation and new regulation of AI."),
    ("NVDA", NVIDIA, "Item 1A", "Exposure to AI: demand for data center products depends on AI"
     " spending by a small number of customers of NVIDIA."),
    ("AAPL", LEAK, "Item 1A", "Risks to the supply chain Apple disclosed: SECRET-FROM-THE-FUTURE"
     " gross margin change, supply chain, supply chain."),
]

LINKS = [("Microsoft", APPLE), ("NVIDIA", LEAK)]  # who Apple names as a competitor, and where


def load(conn: psycopg.Connection) -> None:
    """Fills a database that has the migrations and seeds. Does not commit.

    Three chunk sets are built as the stand-in embedder would build them: `standard`, `small`
    (the same texts) and `parent_child` (each text twice: a child points to the longer parent)."""
    embedder = StandInEmbedder()
    ids = dict(conn.execute("SELECT ticker, company_id FROM tickers").fetchall())
    seed_metric_mappings(conn, commit=False)
    known = {}
    for ticker, accession, form, day in FILINGS:
        known[accession] = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
        conn.execute("INSERT INTO documents (accession, company_id, form, filed_date,"
                     " acceptance_datetime) VALUES (%s, %s, %s, %s, %s)",
                     (accession, ids[ticker], form, day, known[accession]))
    periods = {}
    for ticker, year, first, last in YEARS:
        periods[ticker, year] = (first, last)
        conn.execute("INSERT INTO fiscal_calendars (company_id, fiscal_year, fiscal_period,"
                     " period_start, period_end) VALUES (%s, %s, 'FY', %s, %s)"
                     " ON CONFLICT DO NOTHING", (ids[ticker], year, first, last))
    for ticker, year, tag, value, accession in FACTS:
        conn.execute("INSERT INTO facts (company_id, concept, value, unit, period_start, period_end,"
                     " period_kind, knowledge_time, accession, source)"
                     " VALUES (%s, %s, %s, 'USD', %s, %s, 'duration', %s, %s, '10-K')",
                     (ids[ticker], tag, Decimal(value), *periods[ticker, year], known[accession],
                      accession))

    conn.execute("UPDATE chunk_sets SET embedder_identity = %s WHERE name = 'standard'",
                 (embedder.identity,))
    tables = {"standard": "chunks"}
    for name in ("small", "parent_child"):
        tables[name] = register_chunk_set(conn, name, embedder.identity, {"test": name}).table_name
    for name, table in tables.items():
        for ticker, accession, section, text in CHUNKS:
            source = (accession, ids[ticker], "10-K", section, known[accession])
            parent = None
            if name == "parent_child":
                parent = conn.execute(
                    "INSERT INTO parent_passages (chunk_table, accession, company_id, doc_type,"
                    " section, knowledge_time, text, token_count)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, 60) RETURNING parent_id",
                    (table, *source, f"PARENT. {text}")).fetchone()[0]
            vector = embedder.embed([text], sparse=True)[0]
            conn.execute(
                sql.SQL("INSERT INTO {} (accession, company_id, doc_type, section, knowledge_time,"
                        " text, embedding, sparse, parent_id, token_count)"
                        " VALUES (%s, %s, %s, %s, %s, %s, %s::vector, %s::sparsevec, %s, 40)")
                .format(sql.Identifier(table)),
                (*source, text, vector_literal(vector.dense), sparse_literal(vector.sparse), parent))
        conn.execute("UPDATE chunk_sets SET status = 'complete', has_sparse = TRUE,"
                     " chunk_count = %s WHERE table_name = %s", (len(CHUNKS), table))

    nodes = {name: conn.execute(
        "INSERT INTO graph_nodes (name, normalized_name, company_id) VALUES (%s, %s, %s)"
        " RETURNING node_id", (name, name.lower(), ids[ticker])).fetchone()[0]
        for name, ticker in (("Apple", "AAPL"), ("Microsoft", "MSFT"), ("NVIDIA", "NVDA"))}
    for competitor, accession in LINKS:
        conn.execute("INSERT INTO graph_links (source_node, relation, target_node, quote,"
                     " accession, section, knowledge_time, extracted_by)"
                     " VALUES (%s, 'competitor_of', %s, %s, %s, 'Item 1', %s, 'test')",
                     (nodes[competitor], nodes["Apple"], f"We compete with {competitor}.",
                      accession, known[accession]))


def act(action: str, **arguments) -> str:
    """One reply of a stand-in agent LLM."""
    return json.dumps({"action": action, **arguments})
