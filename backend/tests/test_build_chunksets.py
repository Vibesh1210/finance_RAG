"""Cutting filings and building chunk sets (R1_lld.md §7). One word counts as one token here:
the real tokenizer needs a download. `build_chunk_set` commits, so the database tests replace
commit with a savepoint; the test database stays clean and a crash can still be simulated."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from us_rag.ingest import chunksets
from us_rag.ingest.chunksets import (
    RULES,
    ChunkingRule,
    build_chunk_set,
    cut_section,
    cut_section_with_parents,
)
from us_rag.models.base import ModelBadReply, ModelUnavailable
from us_rag.models.stand_in import StandInEmbedder
from us_rag.store.chunksets import ChunkSetError, find_chunk_set, load_chunk_set


@pytest.fixture(autouse=True)
def one_word_is_one_token(monkeypatch):
    monkeypatch.setattr(chunksets, "count_tokens", lambda text: len(text.split()))


def words(prefix: str, n: int) -> str:
    """One sentence of n different words."""
    return " ".join(f"{prefix}{i}" for i in range(n - 1)) + f" {prefix}end."


# ---- cutting ----

RULE = ChunkingRule(target_tokens=20, overlap_tokens=5)


def test_short_paragraphs_are_packed_whole():
    chunks = cut_section([words("a", 8), words("b", 8), words("c", 8)], RULE)
    assert chunks[0].text == words("a", 8) + "\n" + words("b", 8)
    assert chunks[1].text.endswith(words("c", 8))
    assert [c.token_count for c in chunks] == [16, 13]


def test_the_end_of_a_chunk_is_repeated_at_the_start_of_the_next():
    """Whole sentences where they fit, otherwise the last words."""
    fits = cut_section([words("a", 14) + " " + words("b", 4), words("c", 10)], RULE)
    assert fits[1].text == words("b", 4) + "\n" + words("c", 10)
    too_long = cut_section([words("a", 18), words("c", 10)], RULE)
    assert too_long[1].text == "a13 a14 a15 a16 aend.\n" + words("c", 10)


def test_the_overlap_shrinks_when_the_next_paragraph_nearly_fills_a_chunk():
    chunks = cut_section([words("a", 18), words("b", 18), words("c", 20)], RULE)
    assert [c.token_count for c in chunks] == [18, 20, 20]
    assert chunks[2].text == words("c", 20)


def test_a_long_paragraph_is_cut_at_sentence_ends():
    paragraph = " ".join(words(p, 8) for p in "abcde")
    chunks = cut_section([paragraph], RULE)
    assert all(c.token_count <= 20 and c.text.endswith("end.") for c in chunks)
    assert all(c.text in paragraph for c in chunks)
    for p in "abcde":
        assert any(words(p, 8) in c.text for c in chunks)


def test_only_a_single_long_sentence_exceeds_the_target():
    chunks = cut_section([words("a", 6), words("b", 50), words("c", 6)], RULE)
    assert [c.token_count for c in chunks] == [6, 50, 11]
    assert chunks[1].text == words("b", 50)


def test_no_text_gives_no_chunks():
    assert cut_section([], RULE) == []
    assert cut_section(["", "  "], RULE) == []
    assert cut_section_with_parents([], RULES["parent_child"]) == []


def test_children_lie_inside_their_parent_and_cover_it():
    rule = ChunkingRule(target_tokens=20, overlap_tokens=5, parent_tokens=60)
    paragraphs = [words(p, 9) + " " + words(p.upper(), 6) for p in "abcdefghijk"]
    parents = cut_section_with_parents(paragraphs, rule)
    assert len(parents) > 1
    assert "\n".join(p.text for p in parents) == "\n".join(paragraphs)  # no overlap, no loss
    for parent in parents:
        assert parent.token_count <= 60 and len(parent.children) > 1
        assert all(c.text in parent.text and c.token_count <= 20 for c in parent.children)
        assert set(parent.text.split()) == {w for c in parent.children for w in c.text.split()}


# ---- building ----


class Stop(Exception):
    pass


class StopsAfter(StandInEmbedder):
    """Works for a number of calls, then the process "dies"."""

    def __init__(self, calls: int):
        super().__init__()
        self.left = calls

    def embed(self, texts, *, sparse=False):
        if self.left == 0:
            raise Stop
        self.left -= 1
        return super().embed(texts, sparse=sparse)


@pytest.fixture
def saved(conn, monkeypatch):
    """commit -> savepoint. Call `saved()` to lose everything since the last commit."""
    def commit():
        conn.execute("SAVEPOINT last_commit")

    commit()
    monkeypatch.setattr(conn, "commit", commit)
    monkeypatch.setattr(chunksets, "BATCH", 2)
    return lambda: conn.execute("ROLLBACK TO SAVEPOINT last_commit")


@pytest.fixture
def filings(conn, company_id, tmp_path, monkeypatch):
    """Three filings: two for AAPL (one is an 8-K without exhibits), one for MSFT."""
    monkeypatch.setattr(chunksets, "load_cached_submissions", lambda cik: [])

    def add(ticker, accession, form, body=None, exhibits=None):
        folder = tmp_path / accession
        folder.mkdir()
        (folder / "main.htm").write_text(f"<html><body>{body or '<p>cover</p>'}</body></html>")
        for name in exhibits or {}:
            (folder / name).write_text(f"<p>{words('x', 60)}</p>")
        (folder / "_manifest.json").write_text(json.dumps({"exhibits": exhibits or {}}))
        known = datetime(2024, 5, 1, tzinfo=timezone.utc)
        conn.execute(
            "INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime,"
            " blob_path, status, corpus) VALUES (%s, %s, %s, %s, %s, %s, 'fetched', true)",
            (accession, company_id(ticker), form, known.date(), known, str(folder / "main.htm")))
        return folder

    risks = "".join(f"<p>{words(f'r{i}x', 150)}</p>" for i in range(12))
    add("AAPL", "a-10k", "10-K", f"<p>Item 1A. Risk Factors</p>{risks}<p>Item 1B. None</p>")
    add("AAPL", "a-8k", "8-K")
    add("MSFT", "m-8k", "8-K", exhibits={"ex99.htm": "EX-99.1"})
    conn.execute("SAVEPOINT last_commit")
    return add


def table_rows(conn, made, columns="accession, section, text"):
    return conn.execute(f"SELECT {columns} FROM {made.table_name} ORDER BY chunk_id").fetchall()


def test_a_full_build_is_complete(conn, saved, filings):
    made = build_chunk_set(conn, "small", StandInEmbedder())
    assert made.status == "complete" and not made.has_sparse
    assert load_chunk_set(conn, "small", "stand-in").chunk_count == made.chunk_count
    rows = table_rows(conn, made, "accession, doc_type, section, knowledge_time, token_count,"
                                  " embedding IS NOT NULL, sparse IS NULL")
    assert len(rows) == made.chunk_count > 2
    assert {r[:3] for r in rows} == {("a-10k", "10-K", "Item 1A"), ("m-8k", "8-K", "EX-99.1")}
    assert all(r[3] == datetime(2024, 5, 1, tzinfo=timezone.utc) for r in rows)
    assert all(0 < r[4] <= 400 and r[5] and r[6] for r in rows)


def test_a_build_for_some_companies_stays_unfinished(conn, saved, filings):
    made = build_chunk_set(conn, "small", StandInEmbedder(), tickers=["MSFT"])
    assert made.status == "building"
    assert {r[0] for r in table_rows(conn, made)} == {"m-8k"}
    assert build_chunk_set(conn, "small", StandInEmbedder()).status == "complete"


def test_an_unknown_ticker_is_refused(conn, saved, filings):
    with pytest.raises(ChunkSetError, match="ZZZ"):
        build_chunk_set(conn, "small", StandInEmbedder(), tickers=["ZZZ"])


def test_a_stopped_build_continues_without_repeating_work(conn, saved, filings):
    first = StopsAfter(1)
    with pytest.raises(Stop):
        build_chunk_set(conn, "small", first)
    saved()
    halfway = find_chunk_set(conn, "small", "stand-in")
    assert halfway.status == "building"
    before = table_rows(conn, halfway)
    second = StandInEmbedder()
    made = build_chunk_set(conn, "small", second)
    assert made.status == "complete" and table_rows(conn, made) == before
    embedded = [t for call in first.calls + second.calls for t in call]
    assert sorted(embedded) == sorted(r[2] for r in before)  # each text exactly once


def test_running_a_finished_set_again_changes_nothing(conn, saved, filings):
    made = build_chunk_set(conn, "small", StandInEmbedder())
    again = StandInEmbedder()
    assert build_chunk_set(conn, "small", again) == made
    assert again.calls == []


def test_a_new_filing_reopens_a_finished_set(conn, saved, filings):
    build_chunk_set(conn, "small", StandInEmbedder(), sparse=True)
    filings("MSFT", "m-new", "8-K", exhibits={"ex99.htm": "EX-99.1"})
    conn.commit()
    with pytest.raises(Stop):
        build_chunk_set(conn, "small", StopsAfter(0))
    saved()
    reopened = find_chunk_set(conn, "small", "stand-in")
    assert (reopened.status, reopened.has_sparse) == ("building", False)


def test_a_missing_raw_file_is_reported_and_keeps_the_set_unfinished(conn, saved, filings, capsys):
    (filings("MSFT", "m-lost", "8-K", exhibits={"ex99.htm": "EX-99.1"}) / "ex99.htm").unlink()
    made = build_chunk_set(conn, "small", StandInEmbedder())
    assert made.status == "building"
    assert "m-lost" in capsys.readouterr().out
    assert "m-lost" not in {r[0] for r in table_rows(conn, made)}


def test_a_10k_without_any_section_keeps_the_set_unfinished(conn, saved, filings, capsys):
    filings("MSFT", "m-odd", "10-K", "<p>nothing to find</p>")
    assert build_chunk_set(conn, "small", StandInEmbedder()).status == "building"
    assert "m-odd" in capsys.readouterr().out


def test_parents_are_stored_and_linked(conn, saved, filings):
    made = build_chunk_set(conn, "parent_child", StandInEmbedder())
    assert made.status == "complete"
    rows = conn.execute(
        f"SELECT c.text, p.text, c.accession = p.accession AND c.section = p.section"
        f" AND c.knowledge_time = p.knowledge_time, p.chunk_table FROM {made.table_name} c"
        " LEFT JOIN parent_passages p USING (parent_id)").fetchall()
    assert len(rows) == made.chunk_count
    assert all(child in parent and same for child, parent, same, _ in rows)
    assert {r[3] for r in rows} == {made.table_name}


def test_sparse_vectors_in_a_new_set_and_added_later(conn, saved, filings):
    assert build_chunk_set(conn, "small", StandInEmbedder(), sparse=True).has_sparse
    plain = build_chunk_set(conn, "parent_child", StandInEmbedder())
    assert not plain.has_sparse
    before = table_rows(conn, plain, "chunk_id, text, embedding::text")
    later = build_chunk_set(conn, "parent_child", StandInEmbedder(), sparse=True)
    assert later.has_sparse and later.status == "complete"
    assert table_rows(conn, plain, "chunk_id, text, embedding::text") == before


def test_an_embedder_without_sparse_is_refused_before_any_work(conn, saved, filings):
    with pytest.raises(ModelBadReply):
        build_chunk_set(conn, "small", StandInEmbedder(supports_sparse=False), sparse=True)
    assert find_chunk_set(conn, "small", "stand-in") is None


# ---- the existing set `standard` ----


def test_standard_only_ever_gains_sparse_vectors(conn, saved, filings, stand_in_chunks):
    for n in range(5):
        stand_in_chunks("AAPL", "Item 1A", f"supply risk number {n}")
    # a dense vector our stand-in would never produce, to show that it is not rewritten
    conn.execute("UPDATE chunks SET embedding = (SELECT array_agg(1.0)::vector"
                 " FROM generate_series(1, 1024))")
    conn.execute("UPDATE chunk_sets SET chunk_count = 5 WHERE name = 'standard'")
    conn.commit()
    everything_else = "to_jsonb(chunks) - 'sparse'"
    before = conn.execute(f"SELECT {everything_else} FROM chunks ORDER BY chunk_id").fetchall()

    with pytest.raises(Stop):
        build_chunk_set(conn, "standard", StopsAfter(1), sparse=True)
    saved()
    assert not find_chunk_set(conn, "standard", "stand-in").has_sparse
    assert conn.execute("SELECT count(sparse) FROM chunks").fetchone()[0] == 2

    made = build_chunk_set(conn, "standard", StandInEmbedder(), sparse=True)
    assert (made.has_sparse, made.status, made.chunk_count) == (True, "complete", 5)
    assert conn.execute("SELECT count(sparse) FROM chunks").fetchone()[0] == 5
    after = conn.execute(f"SELECT {everything_else} FROM chunks ORDER BY chunk_id").fetchall()
    assert after == before


def test_standard_is_never_built(conn, saved, stand_in_chunks):
    with pytest.raises(ChunkSetError, match="never rebuilt"):
        build_chunk_set(conn, "standard", StandInEmbedder())
    with pytest.raises(ChunkSetError, match="never rebuilt"):
        build_chunk_set(conn, "standard", StandInEmbedder(identity="other"), sparse=True)


def test_an_unknown_set_is_refused(conn, saved):
    with pytest.raises(ChunkSetError, match="huge"):
        build_chunk_set(conn, "huge", StandInEmbedder())


def test_two_builds_of_one_set_cannot_run_together(conn, saved, filings, db_url):
    import psycopg

    from us_rag.store.chunksets import table_name_for

    with psycopg.connect(db_url) as other:
        other.execute("SELECT pg_advisory_lock(hashtext(%s))", (table_name_for("small", "stand-in"),))
        with pytest.raises(ChunkSetError, match="another run"):
            build_chunk_set(conn, "small", StandInEmbedder())


# ---- the command ----


def test_main_reports_problems_without_a_stack_trace(monkeypatch, capsys):
    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def fail(*_, **options):
        assert options == {"sparse": True, "tickers": ["AAPL", "MSFT"]}
        raise error

    monkeypatch.setattr(chunksets, "connect", FakeConnection)
    monkeypatch.setattr(chunksets, "build_chunk_set", fail)
    arguments = ["small", "--sparse", "--tickers", "aapl,MSFT"]
    error = ModelUnavailable("bge", "here", "lock")
    assert chunksets.main(arguments) == 1
    assert "lock" in capsys.readouterr().err
    error = KeyboardInterrupt()
    assert chunksets.main(arguments) == 130
    assert "continue" in capsys.readouterr().err
