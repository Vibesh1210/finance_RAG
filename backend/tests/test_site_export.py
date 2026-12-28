"""The export for the showcase site: secrets, schemas, agreement with the report, and that the
same data gives the same files. These tests read the exported files that are in git."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from us_rag.configurations import load_configurations
from us_rag.env import repo_root
from us_rag.eval.results import _NAMES, newest_rows, read_rows
from us_rag.models.base import LLMReply, ModelQuotaExceeded, ModelUnavailable
from us_rag.query.router import RouteDecision
from us_rag.settings import Settings
from us_rag.site_export import __main__ as command
from us_rag.site_export import check, documents, markdown, recordings, results, stories
from us_rag.site_export.common import (
    DATA,
    RECORDINGS,
    Exported,
    ExportError,
    comparable,
    filings,
    millions,
    write,
)
from us_rag.site_export.corpus import chunk_sets
from us_rag.site_export.schema_check import schema_problems
from us_rag.site_export.secret_scan import EMAIL_LEFT_OUT, scan, without_emails

FILES = check.exported_files()


def on_disk(path: Path) -> dict:
    return json.loads((repo_root() / path).read_text(encoding="utf-8"))


# ---- secrets ----

PLANTED = {
    "a key": "AIza" + "SyD0123456789abcdefghijklmnopqrstuv",
    "an e-mail address": "someone.else@example.co.uk",
    "a path of this machine": "/Users/" + "somebody/project",
    "a database address": "postgresql" + "://reader@db/usrag",
    "a private network address": "192.168" + ".1.20",
    "the word password": "Pass" + "word",
}


@pytest.mark.parametrize("kind", PLANTED)
def test_the_scan_finds_a_planted_secret_and_does_not_repeat_it(kind):
    found = scan('{"text": "before ' + PLANTED[kind] + ' after"}')
    assert found and kind in " ".join(found)
    assert PLANTED[kind] not in " ".join(found)


@pytest.mark.parametrize("text", [
    "sk-" + "abcdefghijklmnop1234", 'api_key: "' + "abcdefgh12345678" + '"', "127.0.0.1:" + "8000",
    "http://models" + ".internal/v1", "localhost:" + "5433", "10.1" + ".2.3"])
def test_the_scan_knows_other_shapes(text):
    assert scan(text)


@pytest.mark.parametrize("text", [
    "0000320193-25-000079", "https://www.sec.gov/Archives/edgar/data/320193/x.htm", "1/62 + 1/61",
    "Item 10.1.2", "a token budget of 6,000", "$10.1 billion", "version 2.10.0.1"])
def test_the_scan_leaves_ordinary_text_alone(text):
    assert scan(text) == []


def test_a_key_of_this_machine_is_found_whatever_it_looks_like():
    assert scan("x plain-words y", ["plain-words"]) == ["the file holds a key of this machine"]


def test_addresses_are_masked_everywhere():
    value = {"a": ["write to jo@example.com now"], "b": 3}
    assert without_emails(value) == {"a": [f"write to {EMAIL_LEFT_OUT} now"], "b": 3}


# ---- the files in git ----


def test_all_files_are_there():
    names = {str(p) for p in FILES}
    expected = [DATA / f"{n}.json" for n in ("corpus", "configurations", "results", "glossary",
                                             "decisions", "future", "diagrams", "status")]
    expected += [DATA / "stories" / f"{flow}.json" for flow in stories.STORIES]
    assert {str(p) for p in expected} | {str(RECORDINGS / "index.json")} <= names


@pytest.mark.parametrize("path", FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_file_fits_its_schema_and_holds_no_secret(path):
    document = on_disk(path)
    assert schema_problems(document, check.kind_of(path)) == []
    assert scan((repo_root() / path).read_text(encoding="utf-8")) == []


def test_a_field_that_no_schema_names_is_refused():
    document = on_disk(DATA / "glossary.json")
    assert schema_problems(document | {"extra": 1}, "glossary")
    document["terms"][0]["extra"] = 1
    assert schema_problems(document, "glossary")


def test_a_trace_field_that_no_schema_names_is_refused():
    document = on_disk(RECORDINGS / "aapl-risks.json")
    document["response"]["trace"]["stages"][0]["output"]["prompt"] = "words"
    assert "prompt" in " ".join(schema_problems(document, "recording"))


def test_the_site_stays_light():
    assert sum((repo_root() / p).stat().st_size for p in FILES) < 5_000_000


def test_every_question_is_recorded_or_says_why_not():
    entries = on_disk(RECORDINGS / "index.json")["recordings"]
    assert [e["id"] for e in entries] == [s.id for s in recordings.SPECS]
    for entry in entries:
        made = (repo_root() / RECORDINGS / f"{entry['id']}.json").exists()
        assert entry["recorded"] is made
        assert (entry["reason_not_recorded"] is None) is made
        if made:
            assert entry["status"] in ("answered", "abstained", "refused", "clarify")


def test_every_passage_and_citation_of_a_recording_names_a_known_filing():
    for path in FILES:
        if check.kind_of(path) == "recording":
            made = on_disk(path)
            named = {p["accession"] for p in made["passages"].values()}
            named |= {c[1:21] for c in made["response"]["citations"]}
            assert named <= set(made["filings"])


# ---- results.json and the report ----

HALVES = ("generated_tuning", "generated_final")


def _report_tables():
    """(question set, mode, row) for every row of every table in report.md."""
    text = (repo_root() / "evaluation_results/report.md").read_text(encoding="utf-8")
    for part in markdown.sections(text):
        if part.level == 2 and (name := re.search(r"\((\w+)\)$", part.title)):
            for block in markdown.sections(part.text):
                mode = "search_only" if block.title == "Search only" else "full"
                for table in markdown.tables(block.text):
                    for row in table:
                        yield name[1], mode, row


def test_results_agree_with_the_report_in_every_score():
    names = {title: score for score, title in _NAMES.items()}
    exported = {(r["question_set"], r["mode"], r["configuration"]): r
                for r in on_disk(DATA / "results.json")["rows"]}
    seen, compared = set(), 0
    for question_set, mode, row in _report_tables():
        if question_set in HALVES:  # in the report, and not on the site yet
            continue
        name = row["Configuration"].split()[0]
        mine = exported[question_set, mode, name]
        seen.add((question_set, mode, name))
        assert ("provisional" in row["Configuration"]) is (mine["answer_keys"] == "draft")
        for title, cell in row.items():
            if title not in names or names[title] not in mine["scores"]:
                continue
            score = mine["scores"][names[title]]
            shown = cell.replace("*", "")
            assert shown in (score["display"], f"{score['display']} (n={score['n']})"), (name, title)
            compared += 1
    assert seen == {key for key, row in exported.items() if row["status"] == "complete"}
    assert compared >= 9 * 8


def test_the_export_shows_the_rows_that_the_report_shows():
    rows = newest_rows(read_rows(repo_root() / "evaluation_results"))
    assert {r["run_id"] for r in on_disk(DATA / "results.json")["rows"]} == {
        r.run_id for r in rows if r.question_set not in HALVES}


def test_all_configurations_are_there_and_the_unmeasured_say_what_they_need():
    entries = {c["name"]: c for c in on_disk(DATA / "configurations.json")["configurations"]}
    assert list(entries) == list(load_configurations())
    coverage = {c["configuration"]: c for c in on_disk(DATA / "results.json")["coverage"]}
    assert set(coverage) == set(entries)
    for name, entry in entries.items():
        assert bool(entry["needs"]) is not coverage[name]["measured"]
        assert (entry["changed"] is None) is (name == "today")


def test_the_provisional_mark_is_never_lost():
    drafts = [r for r in results.shown_rows() if r.answer_keys == "draft"]
    exported = on_disk(DATA / "results.json")
    assert not drafts or exported["answer_keys"] == "draft"


# ---- writing ----


def _status(**changes) -> Exported:
    return Exported(DATA / "status.json", "status", {"last_updated": "2026-12-24", "entries": []}
                    | changes)


def test_the_same_content_is_not_written_again(tmp_path):
    assert write(_status(), root=tmp_path) is True
    before = (tmp_path / DATA / "status.json").read_bytes()
    assert write(_status(), root=tmp_path) is False
    assert (tmp_path / DATA / "status.json").read_bytes() == before
    assert write(_status(last_updated="2026-12-25"), root=tmp_path) is True


def test_a_file_that_breaks_a_rule_is_not_written(tmp_path):
    entry = documents._item("tests", PLANTED["an e-mail address"], "1", 1, 1, ("x", 1, "y"))
    with pytest.raises(ExportError, match="e-mail"):
        write(_status(entries=[entry]), root=tmp_path)
    with pytest.raises(ExportError, match="unknown"):
        write(_status(unknown=1), root=tmp_path)
    assert not (tmp_path / DATA).exists()


@pytest.mark.parametrize("build", [b for b in check.FROM_FILES], ids=lambda b: b.__name__)
def test_a_second_export_gives_the_same_content(build):
    first, second = build(), build()
    assert comparable(first.document(), first.kind) == comparable(second.document(), second.kind)


def test_figures_are_never_rounded():
    assert millions("416161000000") == "$416,161 million"
    with pytest.raises(ExportError):
        millions("416161500000")


# ---- site-check ----


def test_the_check_finds_a_changed_source_and_a_dead_link():
    document = on_disk(DATA / "glossary.json")
    document["sources"][0]["sha256"] = "0" * 64
    document["terms"][0]["source"] = "docs/hld.md#no-such-section"
    found = " ".join(check.file_problems(DATA / "glossary.json", document))
    assert "has changed since the export" in found and "no such section" in found


def test_the_check_finds_a_missing_or_changed_file(tmp_path, monkeypatch):
    export = _status()
    monkeypatch.setattr(check, "repo_root", lambda: tmp_path)
    assert "missing" in check.difference(export)[0]
    write(export, root=tmp_path)
    assert check.difference(export) == []
    assert "entries" in check.difference(_status(entries=[
        documents._item("tests", "Tests", "1", 1, 1, ("x", 1, "y"))]))[0]


# ---- the documents ----


def test_all_23_drawings_are_exported():
    drawn = on_disk(DATA / "diagrams.json")["diagrams"]
    assert len(drawn) == len({d["id"] for d in drawn}) == 23
    assert all(d["svg"].startswith("<svg") and d["labels"] for d in drawn)


def test_a_table_keeps_the_line_numbers_of_its_file():
    text = "# A\n\n| x | y |\n|---|---|\n| `1` | **b** |\n"
    part = markdown.section(text, "A")
    assert markdown.tables(part.text, part.line + 1) == [[{"x": "`1`", "y": "**b**", "line": 5}]]
    assert markdown.plain("**b** and [words](to#there) in `code`") == "b and words in code"


# ---- asking ----


class FakeLLM:
    name = "fake"

    def __init__(self, error=None):
        self.error, self.calls = error, 0

    def complete(self, prompt, **_):
        self.calls += 1
        if self.error:
            raise self.error
        return LLMReply("text", "fake", 1, 1, 1.0)


def test_the_limit_on_llm_calls_holds():
    llm = FakeLLM()
    limited = recordings.LimitedLLM(llm, 2)
    limited.complete("a")
    limited.complete("b")
    with pytest.raises(ModelUnavailable):
        limited.complete("c")
    assert llm.calls == limited.used == 2


def test_nothing_is_asked_after_a_used_up_quota():
    llm = FakeLLM(ModelQuotaExceeded("fake", "llm", "429"))
    limited = recordings.LimitedLLM(llm, 10)
    with pytest.raises(ModelQuotaExceeded):
        limited.complete("a")
    with pytest.raises(ModelUnavailable):
        limited.complete("b")
    assert llm.calls == 1
    assert "quota" in recordings._why(limited.failed)


def test_questions_with_llm_calls_wait_for_the_confirmation(monkeypatch, capsys):
    monkeypatch.setattr(recordings, "record", lambda *_, **__: pytest.fail("it asked"))
    monkeypatch.setattr(command, "load_settings", Settings)
    assert command.main(["record", "--ids", "all"]) == 2
    assert "at most 8 LLM calls" in capsys.readouterr().out


def test_an_unknown_question_is_refused():
    with pytest.raises(ExportError, match="no-such"):
        recordings.chosen("aapl-risks,no-such")
    assert len(recordings.chosen("all")) == 26


@pytest.mark.parametrize(("route", "reason", "box"), [
    ("unanswerable", "security identifiers such as the CUSIP are not held here", 1),
    ("unanswerable", "Tesla is not one of the 10 companies covered", 2),
    ("clarify", "Chevron is not one of the companies covered, so only the other", 2),
    ("agent", "needs a calculation", 3), ("narrative", "qualitative / narrative question", 4),
    ("graph", "relationships", 5), ("clarify", "'Q# YYYY' is ambiguous", 6),
    ("narrative", "a figure other than the company's reported total (iPhone)", 7),
    ("metric", "quantitative", 8)])
def test_each_decision_belongs_to_one_box_of_the_drawing(route, reason, box):
    assert stories.test_number(RouteDecision(route, 1.0, [], reason)) == box


# ---- with a database ----


class Borrowed:
    """The test's own connection, handed out without letting anyone close it."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def close(self):
        return None


def test_a_question_goes_through_the_api_into_a_clean_file(conn, tmp_path, monkeypatch):
    import small_corpus
    from us_rag.models.base import ModelSet
    from us_rag.models.stand_in import StandInEmbedder

    small_corpus.load(conn)
    conn.execute("UPDATE chunks SET text = text || ' Ask press@example.com.'"
                 " WHERE accession = %s AND section = 'Item 1A'", (small_corpus.APPLE,))
    monkeypatch.setattr(recordings, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(recordings, "file_source", lambda p: {"path": str(p), "sha256": "0" * 64})
    made, reason = recordings._ask(
        recordings.BY_ID["aapl-risks"], Settings(), ModelSet(embedder=StandInEmbedder()), None,
        lambda: Borrowed(conn))
    assert reason is None
    document = made.document()
    assert schema_problems(document, "recording") == []
    assert document["response"]["reason"] == "no_llm" and document["llm"] is None
    assert small_corpus.APPLE in document["filings"] and small_corpus.LEAK not in str(document)
    assert "example.com" not in str(document) and EMAIL_LEFT_OUT in str(document["passages"])
    assert document["notes"]
    assert recordings.stale_passages(Borrowed(conn), [document]) == []
    changed = json.loads(json.dumps(document))
    next(iter(changed["passages"].values()))["text"] = "other words"
    assert "differs" in recordings.stale_passages(Borrowed(conn), [changed])[0]


def test_an_unknown_filing_stops_the_export(conn):
    with pytest.raises(ExportError, match="not in the database"):
        filings(conn, ["1111111111-11-111111"])


# ---- the checks of the answer keys (ADR-0032) ----


def test_a_new_field_waits_until_the_schema_of_the_site_names_it(monkeypatch):
    from us_rag.site_export import schema_check

    assert schema_check.names_field("results", "rows", "answer_keys")
    assert not schema_check.names_field("results", "rows", "no_such_field")
    monkeypatch.setattr(results, "names_field", lambda *path: True)
    entry = results._question_set("golden_text")
    assert set(entry["key_checks"]) == {"state", "checks"}
    row = results._row(results.shown_rows()[0])
    assert {"key_state", "judge", "judge_state", "answer_keys"} <= set(row)
    monkeypatch.setattr(results, "names_field", lambda *path: False)
    assert "key_checks" not in results._question_set("golden_text")


def test_the_checks_are_exported_with_who_did_them():
    from us_rag.eval.key_state import Check, KeyState

    state = KeyState("s", {"source": Check("2026-12-25", "code", 40),
                           "agent": Check("2026-12-26", "claude-code:b", 40, writer="claude-code:a")})
    shown = results.key_checks(state)
    assert shown["state"] == "agent_checked" and len(shown["checks"]) == 2
    assert shown["checks"][1] == {"check": "agent", "on": "2026-12-26", "by": "claude-code:b", "checked": 40,
                                  "failed": 0, "written_by": "claude-code:a", "sample_of": None}


def test_a_chunk_set_built_for_two_embedders_is_shown_once(conn):
    """Each embedder has its own table. A half-built one must not hide the one that is in use."""
    def standard():
        return [s for s in chunk_sets(conn) if s["name"] == "standard"]

    conn.execute("UPDATE chunk_sets SET status = 'complete', completed_at = '2026-01-01' WHERE name = 'standard'")
    conn.execute("SELECT create_chunk_table('chunks_standard_two')")
    conn.execute("INSERT INTO chunk_sets (name, embedder_identity, table_name, chunking_rule, has_sparse)"
                 " VALUES ('standard', 'another', 'chunks_standard_two', '{}', TRUE)")
    assert [(s["status"], s["has_word_weights"]) for s in standard()] == [("complete", False)]
    conn.execute("UPDATE chunk_sets SET status = 'complete', completed_at = '2026-02-01'"
                 " WHERE table_name = 'chunks_standard_two'")
    assert [(s["status"], s["has_word_weights"]) for s in standard()] == [("complete", True)]
