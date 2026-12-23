"""Build a chunk set: cut every filing a certain way, embed it, register it (R1_lld.md §7).
Owner: engineer B.

    make index SET=small            build or continue a set
    make index SET=standard SPARSE=1  add sparse vectors to an existing set
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass, field

import psycopg

from us_rag.models.base import Embedder
from us_rag.store.chunksets import ChunkSet


@dataclass(frozen=True)
class ChunkingRule:
    """Saved as chunk_sets.chunking_rule. Tokens are counted by the bge-m3 tokenizer
    (`tokens.count_tokens`), except in the old set `standard`, which estimated them."""

    target_tokens: int
    overlap_tokens: int
    parent_tokens: int | None = None  # set: chunks are children of parents this large


RULES = {  # `standard` is not here: its 7,037 chunks exist and are never rebuilt
    "small": ChunkingRule(target_tokens=400, overlap_tokens=50),
    "parent_child": ChunkingRule(target_tokens=200, overlap_tokens=25, parent_tokens=1000),
}


@dataclass(frozen=True)
class ChunkDraft:
    text: str
    token_count: int


@dataclass(frozen=True)
class ParentDraft:
    text: str
    token_count: int
    children: list[ChunkDraft] = field(default_factory=list)


def cut_section(paragraphs: Sequence[str], rule: ChunkingRule) -> list[ChunkDraft]:
    """STUB. Whole paragraphs up to target_tokens, with overlap_tokens repeated from the chunk
    before; a longer paragraph is cut at sentence ends. Only one sentence longer than the
    target may exceed it. Never crosses a section."""
    raise NotImplementedError("engineer B: cut_section")


def cut_section_with_parents(paragraphs: Sequence[str], rule: ChunkingRule) -> list[ParentDraft]:
    """STUB. Parents without overlap, each cut into children. Every child's text lies inside
    its own parent."""
    raise NotImplementedError("engineer B: cut_section_with_parents")


def build_chunk_set(conn: psycopg.Connection, name: str, embedder: Embedder, *,
                    sparse: bool = False, tickers: Sequence[str] | None = None) -> ChunkSet:
    """STUB. register_chunk_set, then each document: sections_for_document (ingest/narrative.py),
    cut, embed, insert, commit. knowledge_time, doc_type and fiscal_context come from the
    document, exactly as in chunk_company.

    Safe to stop and run again: documents already in the table are skipped. Marked complete
    (chunk_count, completed_at) only when every document of all ten companies is in and every
    chunk has its vector; with `tickers` it therefore stays `building`. `sparse=True` also
    fills `sparse` for all chunks, then sets has_sparse; for `standard` that is the only change
    allowed, and its embedding column is never written.
    """
    raise NotImplementedError("engineer B: build_chunk_set")


def main(argv: Sequence[str] | None = None) -> int:
    """STUB. Arguments: SET name, --sparse, --tickers AAPL,MSFT. Prints progress and the time
    left, because a full in-process run takes hours on the laptop."""
    raise NotImplementedError("engineer B: chunksets main")


if __name__ == "__main__":
    sys.exit(main())
