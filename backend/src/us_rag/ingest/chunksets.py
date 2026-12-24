"""Build a chunk set: cut every filing a certain way, embed it, register it (R1_lld.md §7).

    make index SET=small              build or continue a set
    make index SET=standard           for an embedder without it: copy the chunks, new vectors
    make index SET=standard SPARSE=1  add sparse vectors to an existing set, or build a new one
                                      with both kinds. Over HTTP this needs `make serve-models`
    make token-counts                 store the exact token count of every `standard` chunk

Two steps, each saved as it goes, so a run can be stopped at any moment and started again:
1. cut: the text of one filing at a time (no model, a few minutes in all); `standard` is
   copied from the original table `chunks` instead, so its chunks are the same for every embedder;
2. embed: vectors for BATCH chunks at a time, for every chunk that still lacks them.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

import psycopg
from psycopg import sql

from us_rag.db import connect
from us_rag.env import repo_root
from us_rag.ingest.backfill import load_cached_submissions
from us_rag.ingest.narrative import _fiscal_context, sections_for_document
from us_rag.models.base import Embedder, ModelBadReply, ModelError
from us_rag.store.chunksets import (
    ChunkSet,
    ChunkSetError,
    find_chunk_set,
    register_chunk_set,
    sparse_literal,
    table_name_for,
    vector_literal,
)
from us_rag.tokens import count_tokens

BATCH = 16  # chunks embedded and saved together: at most this much work is lost by stopping
ORIGINAL_TABLE = "chunks"  # the first `standard`, built before R1. Its text and vectors never change
PROGRESS_SECONDS = 10


@dataclass(frozen=True)
class ChunkingRule:
    """Saved as chunk_sets.chunking_rule. Tokens are counted by the bge-m3 tokenizer
    (`tokens.count_tokens`), except in the old set `standard`, which estimated them."""

    target_tokens: int
    overlap_tokens: int
    parent_tokens: int | None = None  # set: chunks are children of parents this large

    def as_saved(self) -> dict:
        rule = {k: v for k, v in asdict(self).items() if v is not None}
        return {**rule, "token_counter": "bge-m3"}


RULES = {  # `standard` is not here: its 7,037 chunks exist and are copied, never cut again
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


# ---------- cutting ----------
# A chunk is always one unbroken stretch of the section text, so a quote from the filing is
# found in it word for word.

_SENTENCE_GAP = re.compile(r"(?<=[.!?])\s+")
_SENTENCE_START = re.compile(r"(?<=[.!?])\s+|\n")
_WORD_START = re.compile(r"\s+")


@dataclass(frozen=True)
class _Piece:
    """A paragraph, or one sentence of a paragraph longer than the target."""

    start: int
    end: int
    tokens: int


def _pieces(paragraphs: Sequence[str], target: int) -> Iterator[_Piece]:
    """Positions refer to the paragraphs joined by line breaks."""
    start = 0
    for paragraph in paragraphs:
        tokens = count_tokens(paragraph)
        if tokens <= target:
            yield _Piece(start, start + len(paragraph), tokens)
        else:
            begin = 0
            for gap in _SENTENCE_GAP.finditer(paragraph):
                sentence = paragraph[begin:gap.start()]
                yield _Piece(start + begin, start + gap.start(), count_tokens(sentence))
                begin = gap.end()
            yield _Piece(start + begin, start + len(paragraph), count_tokens(paragraph[begin:]))
        start += len(paragraph) + 1


def _overlap(chunk: str, room: int) -> str:
    """The end of `chunk`, at most `room` tokens: whole sentences if one fits, else words."""
    if room <= 0:
        return ""
    for boundary in (_SENTENCE_START, _WORD_START):
        best = ""
        for start in reversed([gap.end() for gap in boundary.finditer(chunk)]):
            if count_tokens(chunk[start:]) > room:
                break
            best = chunk[start:]
        if best:
            return best
    return ""


def _cut(paragraphs: Sequence[str], target: int, overlap: int) -> list[ChunkDraft]:
    paragraphs = [p.strip() for p in paragraphs if p.strip()]
    text = "\n".join(paragraphs)
    chunks: list[ChunkDraft] = []

    def finish(start: int, end: int) -> None:
        tokens = count_tokens(text[start:end])
        if tokens:  # nothing but invisible characters: not a chunk
            chunks.append(ChunkDraft(text[start:end], tokens))

    start = end = None
    used = 0
    for piece in _pieces(paragraphs, target):
        if start is None:
            start = piece.start
        elif used + piece.tokens > target:
            finish(start, end)
            # the repeated part gives way when the next piece nearly fills a chunk by itself
            repeated = _overlap(text[start:end], min(overlap, target - piece.tokens))
            used = count_tokens(repeated) if repeated else 0
            start = end - len(repeated) if repeated else piece.start
        end = piece.end
        used += piece.tokens
    if start is not None:
        finish(start, end)
    return chunks


def cut_section(paragraphs: Sequence[str], rule: ChunkingRule) -> list[ChunkDraft]:
    """Whole paragraphs up to target_tokens, with overlap_tokens repeated from the chunk
    before; a longer paragraph is cut at sentence ends. Only one sentence longer than the
    target may exceed it. Never crosses a section."""
    return _cut(paragraphs, rule.target_tokens, rule.overlap_tokens)


def cut_section_with_parents(paragraphs: Sequence[str], rule: ChunkingRule) -> list[ParentDraft]:
    """Parents without overlap, each cut into children. Every child's text lies inside
    its own parent."""
    if rule.parent_tokens is None:
        raise ValueError("this chunking rule has no parents")
    return [ParentDraft(parent.text, parent.token_count, cut_section(parent.text.split("\n"), rule))
            for parent in _cut(paragraphs, rule.parent_tokens, 0)]


# ---------- step 1: cut the filings ----------


def _missing_raw_files(form: str, primary: Path) -> list[str]:
    """Raw files this filing needs that are not on disk (sections_for_document would skip a
    missing exhibit without a word). An 8-K without exhibits is not a problem: it has no text."""
    if form.startswith(("10-K", "10-Q")):
        return [] if primary.exists() else [primary.name]
    manifest = primary.parent / "_manifest.json"
    if not manifest.exists():
        return [manifest.name]
    return [name for name in json.loads(manifest.read_text())["exhibits"]
            if not (primary.parent / name).exists()]


def _insert_filing(conn: psycopg.Connection, table: str, rule: ChunkingRule,
                   sections: dict[str, list[str]], shared: tuple) -> int:
    """All chunks of one filing, without vectors. `shared`: accession, company_id, doc_type,
    fiscal_context, knowledge_time."""
    insert_chunk = sql.SQL(
        "INSERT INTO {} (accession, company_id, doc_type, fiscal_context, knowledge_time,"
        " section, text, token_count, parent_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
    ).format(sql.Identifier(table))
    count = 0
    for section, paragraphs in sections.items():
        if rule.parent_tokens is None:
            groups = [(None, cut_section(paragraphs, rule))]
        else:
            groups = []
            for parent in cut_section_with_parents(paragraphs, rule):
                parent_id = conn.execute(
                    "INSERT INTO parent_passages (accession, company_id, doc_type, fiscal_context,"
                    " knowledge_time, section, text, token_count, chunk_table)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING parent_id",
                    (*shared, section, parent.text, parent.token_count, table)).fetchone()[0]
                groups.append((parent_id, parent.children))
        for parent_id, chunks in groups:
            for chunk in chunks:
                conn.execute(insert_chunk,
                             (*shared, section, chunk.text, chunk.token_count, parent_id))
                count += 1
    return count


def _cut_filings(conn: psycopg.Connection, made: ChunkSet, rule: ChunkingRule,
                 company_ids: list[int]) -> list[str]:
    """Store the text of every filing not yet in the table; one commit per filing. Returns
    the problems, one line each; those filings are left out and tried again next time."""
    table = sql.Identifier(made.table_name)
    already = {row[0] for row in conn.execute(
        sql.SQL("SELECT DISTINCT accession FROM {}").format(table))}
    filings = [row for row in conn.execute(
        "SELECT accession, company_id, cik, form, acceptance_datetime, blob_path, status"
        " FROM documents JOIN companies USING (company_id)"
        " WHERE corpus AND company_id = ANY(%s) ORDER BY company_id, acceptance_datetime",
        (company_ids,)) if row[0] not in already]
    conn.commit()
    problems: list[str] = []
    report_dates: dict[str, dict] = {}
    added = empty = 0
    last_print = time.monotonic()
    for number, (accession, company_id, cik, form, known, blob, status) in enumerate(filings, 1):
        if status != "fetched" or not blob:
            problems.append(f"{accession} ({form}): never fetched")
            continue
        primary = repo_root() / blob
        if missing := _missing_raw_files(form, primary):
            problems.append(f"{accession} ({form}): raw file missing: {', '.join(missing)}")
            continue
        sections = sections_for_document(form, primary.parent, primary)
        if not sections:
            if form.startswith(("10-K", "10-Q")):
                problems.append(f"{accession} ({form}): no section found")
            empty += 1
            continue
        if cik not in report_dates:
            report_dates[cik] = {f.accession: f.report_date for f in load_cached_submissions(cik)}
        fiscal = _fiscal_context(conn, company_id, form, report_dates[cik].get(accession))
        added += _insert_filing(conn, made.table_name, rule, sections,
                                (accession, company_id, form, fiscal, known))
        _reopen(conn, made)
        conn.commit()
        if time.monotonic() - last_print >= PROGRESS_SECONDS:
            last_print = time.monotonic()
            print(f"cut {number} / {len(filings)} filings, {added} chunks", flush=True)
    print(f"cutting done: {len(already)} filings were in already, {len(filings)} looked at,"
          f" {added} chunks added, {empty} filings have no text to index", flush=True)
    return problems


def _copy_original(conn: psycopg.Connection, made: ChunkSet, company_ids: list[int]) -> None:
    """The chunks of every filing not yet in the new table, exactly as the original has them:
    same text, same knowledge_time. One statement and one commit, so a filing is never half in."""
    added = conn.execute(sql.SQL(
        "INSERT INTO {new} (accession, company_id, doc_type, section, fiscal_context,"
        " knowledge_time, text, token_count)"
        " SELECT accession, company_id, doc_type, section, fiscal_context, knowledge_time, text,"
        " token_count FROM {original} WHERE company_id = ANY(%s)"
        " AND accession NOT IN (SELECT accession FROM {new}) ORDER BY chunk_id"
    ).format(new=sql.Identifier(made.table_name), original=sql.Identifier(ORIGINAL_TABLE)),
        (company_ids,)).rowcount
    if added:
        _reopen(conn, made)
    conn.commit()
    print(f"copying done: {added} chunks added from the original set", flush=True)


def _reopen(conn: psycopg.Connection, made: ChunkSet) -> None:
    """A finished set that receives a new filing is unfinished again."""
    conn.execute("UPDATE chunk_sets SET status = 'building', completed_at = NULL,"
                 " has_sparse = FALSE WHERE table_name = %s AND status = 'complete'",
                 (made.table_name,))


# ---------- step 2: vectors ----------


def _duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d} min"


def _embed_missing(conn: psycopg.Connection, made: ChunkSet, embedder: Embedder,
                   company_ids: list[int], *, sparse: bool) -> None:
    """Fill the empty vector columns; one commit per batch. A vector that exists is never
    written again, and for the original table the dense column is not even mentioned."""
    table = sql.Identifier(made.table_name)
    dense = made.table_name != ORIGINAL_TABLE
    empty = " OR ".join([*(["embedding IS NULL"] if dense else []),
                         *(["sparse IS NULL"] if sparse else [])])
    if not empty:
        return
    pending = [row[0] for row in conn.execute(
        sql.SQL("SELECT chunk_id FROM {} WHERE company_id = ANY(%s) AND ({}) ORDER BY chunk_id")
        .format(table, sql.SQL(empty)), (company_ids,))]
    total = conn.execute(sql.SQL("SELECT count(*) FROM {} WHERE company_id = ANY(%s)")
                         .format(table), (company_ids,)).fetchone()[0]
    conn.commit()
    had = total - len(pending)
    print(f"embedding: {had} of {total} chunks done, {len(pending)} to go", flush=True)
    if not pending:
        return
    print("loading the model (waits here while another process holds one)", flush=True)

    select = sql.SQL("SELECT chunk_id, text, embedding IS NULL FROM {} WHERE chunk_id = ANY(%s)"
                     " ORDER BY chunk_id").format(table)
    set_dense = sql.SQL("UPDATE {} SET embedding = %s::vector"
                        " WHERE chunk_id = %s AND embedding IS NULL").format(table)
    set_sparse = sql.SQL("UPDATE {} SET sparse = %s::sparsevec"
                         " WHERE chunk_id = %s AND sparse IS NULL").format(table)
    clock = last_print = None  # started after the first batch, which includes loading the model
    for begin in range(0, len(pending), BATCH):
        rows = conn.execute(select, (pending[begin:begin + BATCH],)).fetchall()
        conn.commit()  # no transaction stays open while the model works
        vectors = embedder.embed([text for _, text, _ in rows], sparse=sparse)
        if len(vectors) != len(rows):
            raise ModelBadReply(embedder.name, "indexing", "wrong number of vectors")
        for (chunk_id, _, needs_dense), vector in zip(rows, vectors):
            numbers = [*vector.dense, *(vector.sparse or {}).values()]
            if not all(math.isfinite(v) for v in numbers) or (sparse and vector.sparse is None):
                raise ModelBadReply(embedder.name, "indexing", f"unusable vector, chunk {chunk_id}")
            if dense and needs_dense:
                conn.execute(set_dense, (vector_literal(vector.dense), chunk_id))
            if sparse:
                conn.execute(set_sparse, (sparse_literal(vector.sparse), chunk_id))
        conn.commit()
        done, now = begin + len(rows), time.monotonic()
        if clock is None:
            clock = last_print = now
            print(f"{had + done} / {total} chunks, model loaded", flush=True)
        elif now - last_print >= PROGRESS_SECONDS or done == len(pending):
            last_print = now
            rate = (done - BATCH) / max(now - clock, 1e-6)
            print(f"{had + done} / {total} chunks, {rate:.2f} chunks/s,"
                  f" {_duration((len(pending) - done) / rate)} left", flush=True)


# ---------- the whole build ----------


def _company_ids(conn: psycopg.Connection, tickers: Sequence[str] | None) -> list[int]:
    if tickers is None:
        return [row[0] for row in conn.execute("SELECT company_id FROM companies ORDER BY 1")]
    found = dict(conn.execute("SELECT ticker, company_id FROM tickers WHERE ticker = ANY(%s)",
                              (list(tickers),)).fetchall())
    if unknown := sorted(set(tickers) - set(found)):
        raise ChunkSetError(f"unknown ticker: {', '.join(unknown)}")
    return sorted(set(found.values()))


def _finish(conn: psycopg.Connection, made: ChunkSet, *, every_filing_in: bool) -> None:
    """Mark the set complete, and has_sparse, if and only if that is true of the whole table."""
    count, dense, sparse = conn.execute(
        sql.SQL("SELECT count(*), count(embedding), count(sparse) FROM {}")
        .format(sql.Identifier(made.table_name))).fetchone()
    complete = made.status == "complete" or (every_filing_in and 0 < count == dense)
    if complete and made.status != "complete":
        conn.execute("UPDATE chunk_sets SET status = 'complete', chunk_count = %s,"
                     " completed_at = now() WHERE table_name = %s", (count, made.table_name))
    if complete and not made.has_sparse and 0 < count == sparse:
        conn.execute("UPDATE chunk_sets SET has_sparse = TRUE WHERE table_name = %s",
                     (made.table_name,))
    conn.commit()


def build_chunk_set(conn: psycopg.Connection, name: str, embedder: Embedder, *,
                    sparse: bool = False, tickers: Sequence[str] | None = None) -> ChunkSet:
    """register_chunk_set, then each document: sections_for_document (ingest/narrative.py),
    cut, insert, commit; then vectors for every chunk without one, in small committed batches.
    knowledge_time, doc_type and fiscal_context come from the document, exactly as in
    chunk_company.

    Safe to stop and run again: documents already in the table are skipped, and so are chunks
    that have their vectors. Marked complete (chunk_count, completed_at) only when every
    document of all ten companies is in and every chunk has its vector; with `tickers` it
    therefore stays `building`. `sparse=True` also fills `sparse` for all chunks, then sets
    has_sparse.

    `standard` is not cut again. For an embedder that has none, the original's chunks are copied
    to a table of its own and get new vectors. The original table itself only ever gains sparse
    vectors here; its embedding column is never written.

    Commits. A second run on the same set is refused until this connection is closed.
    """
    if sparse:
        embedder.check_sparse()  # now, not after the filings are cut
    if name != "standard" and name not in RULES:
        raise ChunkSetError(f"unknown chunk set {name!r}; known: standard, {', '.join(RULES)}")
    made = find_chunk_set(conn, name, embedder.identity)
    is_original = made is not None and made.table_name == ORIGINAL_TABLE
    if is_original and not sparse:
        raise ChunkSetError(
            f"the set 'standard' of {embedder.identity} is complete and never rebuilt; the only "
            "thing to add is sparse vectors: `make index SET=standard SPARSE=1`. To build it for "
            "another embedder, select that one: `EMBED_PROVIDER=http EMBED_URL=<the model server> "
            "make index SET=standard`")
    company_ids = _company_ids(conn, tickers)
    table_name = made.table_name if made else table_name_for(name, embedder.identity)
    if not conn.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (table_name,)).fetchone()[0]:
        raise ChunkSetError(f"another run is already working on chunk set {name!r}")

    problems: list[str] = []
    if name in RULES:
        made = register_chunk_set(conn, name, embedder.identity, RULES[name].as_saved())
        conn.commit()
        problems = _cut_filings(conn, made, RULES[name], company_ids)
    elif not is_original:
        made = register_chunk_set(conn, name, embedder.identity, _original_rule(conn))
        conn.commit()
        _copy_original(conn, made, company_ids)
    _embed_missing(conn, made, embedder, company_ids, sparse=sparse)
    made = find_chunk_set(conn, name, embedder.identity)
    _finish(conn, made, every_filing_in=tickers is None and not problems)
    if problems:
        print(f"{len(problems)} filings could not be indexed, so the set stays unfinished"
              " (nothing is downloaded):", flush=True)
        for problem in problems:
            print(f"  {problem}", flush=True)
    return find_chunk_set(conn, name, embedder.identity)


def _original_rule(conn: psycopg.Connection) -> dict:
    row = conn.execute("SELECT chunking_rule FROM chunk_sets WHERE table_name = %s",
                       (ORIGINAL_TABLE,)).fetchone()
    if row is None:
        raise ChunkSetError(f"the original set 'standard' (table {ORIGINAL_TABLE}) is not registered")
    return row[0]


# ---------- exact token counts for `standard` ----------

COUNT_BATCH = 200


def fill_token_counts(conn: psycopg.Connection) -> int:
    """`token_count` for every `standard` chunk without one, in the original table and in the
    copies for other embedders, counted as for the other sets. No other column is touched, and
    the register is not either. Loads the tokenizer only, never the embedding model. Commits
    after every batch, so it can be stopped and run again. Returns how many were filled."""
    filled = 0
    tables = [row[0] for row in conn.execute(
        "SELECT table_name FROM chunk_sets WHERE name = 'standard' ORDER BY created_at, table_name")]
    for name in tables:
        table = sql.Identifier(name)
        while rows := conn.execute(sql.SQL(
                "SELECT chunk_id, text FROM {} WHERE token_count IS NULL ORDER BY chunk_id LIMIT %s")
                .format(table), (COUNT_BATCH,)).fetchall():
            conn.commit()  # no transaction stays open while counting
            counts = [count_tokens(text) for _, text in rows]
            conn.execute(sql.SQL(
                "UPDATE {} SET token_count = new.tokens"
                " FROM unnest(%s::bigint[], %s::int[]) AS new (id, tokens)"
                " WHERE chunk_id = new.id AND token_count IS NULL").format(table),
                ([chunk_id for chunk_id, _ in rows], counts))
            conn.commit()
            filled += len(rows)
        print(f"{name}: every chunk has its token count ({filled} filled so far)", flush=True)
    return filled


def main(argv: Sequence[str] | None = None) -> int:
    """Arguments: SET name, --sparse, --tickers AAPL,MSFT, or `standard --token-counts`. Prints
    progress and the time left, because a full in-process run takes hours on the laptop."""
    parser = argparse.ArgumentParser(description="Build or continue a chunk set")
    parser.add_argument("name", metavar="SET", help="standard | " + " | ".join(RULES))
    parser.add_argument("--sparse", action="store_true", help="also store sparse vectors")
    parser.add_argument("--tickers", help="only these companies, for example AAPL,MSFT")
    parser.add_argument("--token-counts", action="store_true",
                        help="only store the missing token counts of `standard`; loads no model")
    args = parser.parse_args(argv)
    if args.token_counts:
        if args.name != "standard" or args.sparse or args.tickers:
            parser.error("--token-counts is for the whole set `standard`: the others have theirs")
        with connect() as conn:
            print(f"{fill_token_counts(conn)} token counts stored")
        return 0
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()] if args.tickers else None

    from us_rag.models.factory import build_embedder
    from us_rag.settings import load_settings

    try:
        embedder = build_embedder(load_settings())
        with connect() as conn:
            made = build_chunk_set(conn, args.name, embedder, sparse=args.sparse, tickers=tickers)
    except KeyboardInterrupt:
        print("stopped; run the same command again to continue", file=sys.stderr)
        return 130
    except (ChunkSetError, ModelError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"chunk set {made.name}: {made.status}, table {made.table_name},"
          f" chunks {made.chunk_count if made.status == 'complete' else 'not final'},"
          f" sparse {'yes' if made.has_sparse else 'no'}", flush=True)
    return 0 if made.status == "complete" or tickers else 1


if __name__ == "__main__":
    sys.exit(main())
