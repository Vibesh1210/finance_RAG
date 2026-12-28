"""What the builders of the pages found missing or wrong in the exported data, and that it stays
right. These tests read the exported files that are in git; no database is needed except where a
test asks for `conn`."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from us_rag.env import repo_root
from us_rag.eval.metrics import reciprocal_rank
from us_rag.eval.question_sets import load_question_set
from us_rag.eval.scoring import Comparison
from us_rag.site_export import check, details, documents, markdown, recordings, results, stories
from us_rag.site_export.common import DATA, RECORDINGS, ExportError

SEARCH = ("recall_at_10", "mrr", "ndcg_at_10", "answer_hit_at_5", "answer_hit_at_10",
          "answer_in_passages")
COUNTED = {"lookahead_leaks", "answers_in_no_chunk"}  # how many, and not a score of a question


def on_disk(path: Path) -> dict:
    return json.loads((repo_root() / path).read_text(encoding="utf-8"))


def story(flow: str) -> dict:
    return on_disk(DATA / "stories" / f"{flow}.json")


def keyed(rows: list[dict]) -> dict[str, dict]:
    return {row["run_id"]: row for row in rows}


# ---- every score question by question ----


def test_every_search_score_is_compared_question_by_question():
    rows = [r for r in on_disk(DATA / "results.json")["rows"]
            if r["mode"] == "search_only" and r["compared_run_id"]]
    assert rows
    for row in rows:
        assert set(SEARCH) <= set(row["comparisons"]) == set(row["scores"]) - COUNTED
        for name, c in row["comparisons"].items():
            assert len(c["better"]) + len(c["worse"]) + c["same"] == row["scores"][name]["n"]
            again = Comparison(tuple(c["better"]), tuple(c["worse"]), c["same"])
            assert (c["verdict"], c["chance_by_luck"]) == (again.verdict, round(again.p_value, 4))


def test_the_recorded_comparisons_are_unchanged():
    exported = keyed(on_disk(DATA / "results.json")["rows"])
    for row in results.shown_rows():
        for name, stored in row.comparisons.items():
            assert exported[row.run_id]["comparisons"][name] == results.comparison(stored)


def test_a_comparison_that_the_run_files_do_not_confirm_stops_the_export(monkeypatch):
    row = next(r for r in results.shown_rows() if r.mode == "search_only" and r.compared_run_id)
    scores = {q: {name: 1.0 for name in SEARCH} for q in ("A", "B")}
    monkeypatch.setattr(results, "run_records", lambda _: {
        q: {"id": q, "scores": s, "counts": {}} for q, s in scores.items()})
    with pytest.raises(ExportError, match=row.run_id):
        results.comparisons(row)


# ---- places and counts ----


def test_the_place_of_the_first_right_section():
    assert [details.place(reciprocal_rank(["x"] * n + ["right"], {"right"}))
            for n in range(60)] == list(range(1, 61))
    assert details.place(0.0) is None
    with pytest.raises(ExportError):
        details.place(0.4)


def test_each_scored_question_has_its_place_and_that_of_the_parent():
    exported = keyed(on_disk(DATA / "details/scores.json")["rows"])
    scored = {q.id for q in load_question_set("golden_text") if q.sections}
    for row in on_disk(DATA / "results.json")["rows"]:
        mine = exported[row["run_id"]]
        assert ("questions" in mine) is (row["mode"] == "search_only")
        if "questions" not in mine:
            continue
        assert {q["id"] for q in mine["questions"]} == scored
        found = [1 / q["first_right_place"] if q["first_right_place"] else 0.0
                 for q in mine["questions"]]
        assert sum(found) / len(found) == pytest.approx(row["scores"]["mrr"]["value"])
        for q in mine["questions"]:
            assert ("parent_first_right_place" in q) is (row["compared_run_id"] is not None)
        if row["compared_run_id"]:
            last = 10_000  # not found is worse than any place
            better = {q["id"] for q in mine["questions"]
                      if (q["first_right_place"] or last) < (q["parent_first_right_place"] or last)}
            assert better == set(row["comparisons"]["mrr"]["better"])


def test_whole_answers_are_counted():
    exported = {(r["question_set"], r["configuration"]): r
                for r in on_disk(DATA / "details/scores.json")["rows"] if r["mode"] == "full"}
    assert {s for s, _ in exported} >= {"golden_numbers", "golden_text", "relationships"}
    for row in on_disk(DATA / "results.json")["rows"]:
        if row["mode"] != "full":
            continue
        counts = exported[row["question_set"], row["configuration"]]["counts"]
        assert set(counts) == (set(row["scores"]) - COUNTED) | {"as_expected"}
        for name, c in counts.items():
            assert c["display"] == f"{c['count']} of {c['total']}"
            if name in row["scores"] and c["of"] == "questions":
                assert c["count"] / c["total"] == pytest.approx(row["scores"][name]["value"])
                assert c["total"] == row["scores"][name]["n"]
    named = exported["relationships", "with_graph"]["counts"]["entities_found"]
    expected = sum(len(q.entities) for q in load_question_set("relationships"))
    assert named == {"count": expected, "total": expected, "of": "companies",
                     "display": f"{expected} of {expected}"}


def test_every_score_has_one_sentence_that_says_what_it_counts():
    said = {s["id"]: s for s in on_disk(DATA / "details/scores.json")["scores"]}
    used = {name for row in on_disk(DATA / "results.json")["rows"] for name in row["scores"]}
    assert used <= set(said)
    for entry in said.values():
        assert entry["says"].count(". ") == 0 and entry["says"].endswith(".")
    for name in ("recall_at_10", "mrr", "ndcg_at_10"):  # scoring.search_scores ranks sections
        assert said[name]["of"] == "filing sections"
        assert "section" in said[name]["says"] and "passage" not in said[name]["says"]
    for name in ("answer_hit_at_5", "answer_hit_at_10", "answer_in_passages"):
        assert said[name]["of"] == "answering sentences"


def test_without_the_run_files_the_exported_values_are_kept(monkeypatch):
    """Git does not hold the run files: in a fresh copy the check must still build the same file."""
    monkeypatch.setattr(results, "run_records", lambda _: None)
    monkeypatch.setattr(results, "_on_this_machine", lambda _: False)
    for build, path in ((results.results, "results.json"), (details.scores, "details/scores.json")):
        kept, now = on_disk(DATA / path), json.loads(json.dumps(build().document()))
        assert now["rows"] == kept["rows"]
        assert [s["path"] for s in now["sources"]] == [s["path"] for s in kept["sources"]]
        # the fingerprints of run files cannot be computed here, so they are the exported ones; whether
        # a file of the repository has changed since the export is the business of `make site-check`
        runs = [[s for s in d["sources"] if s["path"].startswith("evaluation_results/runs/")] for d in (now, kept)]
        assert runs[0] == runs[1]


# ---- the glossary for the site ----


def test_the_glossary_for_the_site_has_links_instead_of_references():
    terms = {t["id"]: t for t in on_disk(DATA / "glossary.json")["terms"]}
    site = {t["id"]: t["parts"] for t in on_disk(DATA / "details/glossary.json")["terms"]}
    assert list(site) == list(terms)
    for key, parts in site.items():
        text = "".join(p["text"] for p in parts)
        assert "this document" not in text
        unlinked = " ".join(p["text"] for p in parts if p["target"] is None)
        assert not re.search(r"\(\d{1,2}\.\d{1,2}\)", unlinked), f"{key}: write 'in 12.1', so that it becomes a link"
        if all(p["target"] is None for p in parts):
            assert text == terms[key]["meaning"]
    assert site["mrr-ndcg-recall10"][-1]["target"] == {
        "document": "docs/hld.md", "section": "12.3 Metrics", "path": "docs/hld.md#123-metrics"}
    assert any(p["target"] for p in site["hld-lld"])


def test_a_reference_to_a_section_that_does_not_exist_stops_the_export():
    with pytest.raises(ExportError, match="99.9"):
        details.with_links("Scores, explained in 99.9")
    assert details.with_links("About 7,037 chunks, 0.5 or 95% of 1.25 million") == [
        {"text": "About 7,037 chunks, 0.5 or 95% of 1.25 million", "target": None}]


# ---- decisions ----


def test_the_title_of_a_decision_fits_its_choice():
    entries = {d["id"]: d for d in on_disk(DATA / "decisions.json")["decisions"]}
    assert "stage" in entries["decision-4"]["title"].lower()
    assert "search" not in entries["decision-4"]["title"].lower()
    assert "one change" in entries["decision-5"]["title"].lower()


# ---- one measure for one thing ----


def test_two_files_never_give_two_figures_for_one_thing():
    files = {path: on_disk(path) for path in check.exported_files()}
    assert check.disagreements(files) == []
    ingestion = files[DATA / "stories/ingestion.json"]["items"]
    chunking = files[DATA / "stories/chunking.json"]["items"]
    risks = next(s for s in ingestion["sections"] if s["section"] == "Item 1A")
    assert risks["characters"] == chunking["section"]["characters"]
    risks["characters"] -= 1
    assert "Item 1A" in " ".join(check.disagreements(files))


# ---- stories say what the record says ----


def test_the_label_of_the_text_flow_counts_its_runs():
    made = story("text")
    runs = {r["trace_id"] for r in made["items"]["runs"]}
    if made["items"]["written"]:
        runs.add(made["items"]["written"]["trace_id"])
    words = {3: "Three", 4: "Four"}
    assert made["label"].startswith(f"{words[len(runs)]} runs of the same question")


def test_the_checking_flow_shows_two_different_drafts_and_says_so():
    made = story("checking")
    first, second = made["items"]["refused"]
    assert first["draft"] != second["draft"] and first["failures"] != second["failures"]
    sentence = made["values"]["refused_sentence"]
    assert "two drafts" in sentence and "refused twice" not in sentence


def test_the_reason_of_the_restatement_is_quoted_from_the_filing():
    made = story("as-of")
    reason = made["items"]["reason"]
    assert reason["accession"] == made["values"]["second_accession"]
    assert "discontinued operations" in reason["quote"] and "recast" in reason["quote"]
    first, second = (f["value"] for f in made["items"]["figures"])
    assert first - second == reason["separated_sales"]["value"]
    assert reason["separated_sales"]["display"] in made["values"]["reason_sentence"]


def test_the_graph_lane_answers_without_an_embedder(conn):
    import small_corpus
    from datetime import date

    from us_rag.models.base import ModelSet
    from us_rag.query.ask import ask
    from us_rag.settings import Settings
    from us_rag.trace import NullTraceWriter

    small_corpus.load(conn)
    reply = ask(conn, "Who are Apple's suppliers?", as_of=date(2026, 3, 1),
                configuration="with_graph", settings=Settings(), models=ModelSet(),
                writer=NullTraceWriter())
    assert reply.route == "graph" and reply.status in ("answered", "abstained")
    shown = story("graph")["items"]["without_embedder"]
    assert shown["status"] == "answered" and shown["models"] == []


# ---- the recordings that were missing ----


def test_the_missing_questions_are_recorded():
    router = {q["question"]: q["recording"] for q in story("router")["items"]["questions"]}
    assert all(router.values())
    for name, status, llm in (("xom-cvx", "clarify", None), ("cost-suppliers", "abstained", None),
                              ("jnj-q2-2024", "answered", None),
                              ("jnj-q2-2024-before", "abstained", None)):
        made = on_disk(RECORDINGS / f"{name}.json")
        assert (made["response"]["status"], made["llm"]) == (status, llm)
        assert made["response"]["trace"]["llm_calls"] == []
    before, after = (on_disk(RECORDINGS / f"{n}.json")["request"]
                     for n in ("jnj-q2-2024-before", "jnj-q2-2024"))
    assert before["question"] == after["question"] and before["as_of"] < after["as_of"]


# ---- the future cards ----


def test_a_future_card_plugs_into_a_box_that_exists():
    cards = {c["id"]: c for c in documents.future().body["cards"]}
    assert cards["larger-graph"]["part"] == "GRAPH LANE"
    assert not re.search(r"\bis built\b", cards["gpu-models"]["next"]["text"])
    assert "preliminary" not in cards["press-release-figures"]["next"]["text"]
    assert "evaluation" in cards["live-monitoring"]["why_not_yet"]["text"]


def test_the_plain_names_and_sentences_of_a_person_name_their_source():
    words = results.texts()
    for entry in (*words["scores"].values(), *words["stories"].values()):
        path, _, anchor = entry["source"].partition("#")
        text = (repo_root() / path).read_text(encoding="utf-8")
        assert not anchor or anchor in {s.anchor for s in markdown.sections(text)}


def test_every_question_of_a_story_is_a_known_recording():
    assert {r for _, r, _ in stories._ROUTER_QUESTIONS} <= set(recordings.BY_ID)
