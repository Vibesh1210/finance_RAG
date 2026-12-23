"""Fill graph_nodes and graph_links from filing passages. Owner: engineer J."""

from __future__ import annotations

from collections.abc import Sequence

import psycopg

from us_rag.models.base import LLM


def extract_links(conn: psycopg.Connection, llm: LLM, tickers: Sequence[str]) -> int:
    """STUB. Prompt "extract_links" over business and risk sections of the `standard` set;
    returns how many links were stored. A link is stored only if its quote appears word for
    word in the passage and names the other company. Safe to run again (unique constraint)."""
    raise NotImplementedError("engineer J: extract_links")
