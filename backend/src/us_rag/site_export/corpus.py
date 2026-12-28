"""corpus.json: what is loaded, counted in the database."""

from __future__ import annotations

import json

import psycopg
from psycopg import sql

from us_rag.graph.names import our_companies
from us_rag.site_export.common import DATA, Exported, ExportError, database_source, file_source, read


def corpus(conn: psycopg.Connection) -> Exported:
    universe = json.loads(read("universe.json"))
    short = {ticker: our_companies(conn)[company_id][0] for ticker, company_id in conn.execute(
        "SELECT ticker, company_id FROM tickers").fetchall()}
    if {c["ticker"] for c in universe} != set(short):
        raise ExportError("universe.json and the database name different companies")
    body = {
        "counts": _counts(conn),
        "chunk_sets": chunk_sets(conn),
        "companies": [{"ticker": c["ticker"], "name": c["name"], "short_name": short[c["ticker"]],
                       "fiscal_years": _years(conn, c["ticker"])} for c in universe]}
    return Exported(DATA / "corpus.json", "corpus", body, [
        file_source("universe.json"),
        database_source("documents, facts, chunk_sets, parent_passages, fiscal_calendars, graph")])


def _counts(conn: psycopg.Connection) -> dict:
    statements = {
        "filings_registered": "SELECT count(*) FROM documents",
        "filings_used": "SELECT count(*) FROM documents WHERE corpus",
        "facts": "SELECT count(*) FROM facts",
        "supersession_links": "SELECT count(*) FROM facts WHERE superseded_by IS NOT NULL",
        "companies": "SELECT count(*) FROM companies",
        "graph_links": "SELECT count(*) FROM graph_links",
        "graph_companies": "SELECT count(*) FROM graph_nodes",
        "graph_filings": "SELECT count(DISTINCT accession) FROM graph_links"}
    return {name: conn.execute(statement).fetchone()[0] for name, statement in statements.items()}


def chunk_sets(conn: psycopg.Connection) -> list[dict]:
    """One entry for each name. A set has a table for every embedder that built it; the newest
    complete one is shown, and one that is still being built only when there is no other."""
    found = []
    for name, table, rule, has_sparse, status in conn.execute(
            "SELECT name, table_name, chunking_rule, has_sparse, status FROM ("
            " SELECT DISTINCT ON (name) * FROM chunk_sets"
            " ORDER BY name, status = 'complete' DESC, completed_at DESC NULLS LAST, created_at DESC"
            ") newest ORDER BY chunk_count").fetchall():
        count, average, longest = conn.execute(sql.SQL(
            "SELECT count(*), round(avg(token_count), 1), max(token_count) FROM {}").format(
                sql.Identifier(table))).fetchone()
        parents = conn.execute("SELECT count(*) FROM parent_passages WHERE chunk_table = %s",
                               (table,)).fetchone()[0]
        found.append({
            "name": name, "chunks": count, "parents": parents,
            "target_tokens": rule.get("target_tokens"), "overlap_tokens": rule.get("overlap_tokens"),
            "parent_target_tokens": rule.get("parent_tokens"),
            "average_tokens": None if average is None else float(average), "longest_tokens": longest,
            "status": status, "has_word_weights": has_sparse})
    return found


def _years(conn: psycopg.Connection, ticker: str) -> list[dict]:
    return [{"label": f"FY{year}", "start": start.isoformat(), "end": end.isoformat()}
            for year, start, end in conn.execute(
                "SELECT fiscal_year, period_start, period_end FROM fiscal_calendars"
                " JOIN tickers USING (company_id) WHERE ticker = %s AND fiscal_period = 'FY'"
                " ORDER BY fiscal_year", (ticker,)).fetchall()]
