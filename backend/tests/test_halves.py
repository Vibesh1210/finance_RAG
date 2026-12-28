"""The tuning half and the final half of a question set (ADR-0033)."""

from __future__ import annotations

from collections import Counter

import pytest
import yaml

from us_rag.eval import halves, spot_check
from us_rag.eval.key_state import Check, record
from us_rag.eval.question_sets import load_question_set, question_set_sha256, set_state
from us_rag.eval.results import ResultRow, provisional, render_report

IDS = [f"G{i:03}" for i in range(1, 9)]


@pytest.fixture
def golden(tmp_path):
    (tmp_path / "generated_v1.yaml").write_text(yaml.safe_dump({"model": "m", "questions": [
        {"id": i, "question": f"What happened to {i} in 2024?", "as_of": "2025-01-01", "group": "plain",
         "quotes": [{"accession": f"A-{i}", "section": "Item 7", "quote": "it went up"}]} for i in IDS]}))
    return tmp_path


def test_every_company_gives_half_of_its_questions_to_each_side():
    strata = {f"G{i:03}": (i % 10, ("risk", "event", "figure")[i % 3]) for i in range(1, 121)}
    drawn = halves.draw(strata, seed=1)
    assert sorted(drawn["tuning"] + drawn["final"]) == sorted(strata)
    for half in halves.HALVES:
        assert set(Counter(strata[i][0] for i in drawn[half]).values()) == {6}
        assert all(17 <= n <= 23 for n in Counter(strata[i][1] for i in drawn[half]).values())
    assert halves.draw(strata, seed=1) == drawn != halves.draw(strata, seed=2)


def test_an_odd_number_goes_to_the_two_sides_in_turn():
    drawn = halves.draw({f"G{i}": (i % 4, "risk") for i in range(12)}, seed=1)  # 4 companies with 3 each
    assert len(drawn["tuning"]) == len(drawn["final"]) == 6


def test_a_half_loads_by_its_name_and_shares_the_state_of_its_set(golden):
    halves.save(golden, "generated", {"tuning": IDS[:4], "final": IDS[4:]}, seed=1)
    assert [q.id for q in load_question_set("generated_tuning", golden)] == IDS[:4]
    assert [q.id for q in load_question_set("generated_final", golden)] == IDS[4:]
    assert len(load_question_set("generated", golden)) == 8
    sha = question_set_sha256("generated", golden)
    assert question_set_sha256("generated_final", golden) == sha
    record(golden, "generated", sha, "source", Check("2026-12-28", "code", 8))
    assert set_state("generated_final", golden).state == "source_checked"


def test_the_split_is_drawn_once_and_must_fit_the_set(golden):
    halves.save(golden, "generated", {"tuning": IDS[:4], "final": IDS[4:]}, seed=1)
    with pytest.raises(ValueError, match="already"):
        halves.save(golden, "generated", {"tuning": IDS[4:], "final": IDS[:4]}, seed=2)
    path = golden / halves.HALVES_FILE
    for tuning, final in ((IDS[:4], IDS[4:7]), (IDS[:5], IDS[4:]), ([*IDS[:4], "G999"], IDS[4:])):
        path.write_text(yaml.safe_dump({"generated": {"seed": 1, "tuning": tuning, "final": final}}))
        with pytest.raises(ValueError, match="halves.yaml"):
            load_question_set("generated_tuning", golden)


def test_a_set_without_a_split_has_no_halves(golden):
    with pytest.raises(ValueError, match="has not been split"):
        load_question_set("generated_tuning", golden)
    with pytest.raises(ValueError, match="unknown question set"):
        load_question_set("nothing_tuning", golden)


def test_keys_are_checked_for_the_whole_set_only(golden, tmp_path):
    halves.save(golden, "generated", {"tuning": IDS[:4], "final": IDS[4:]}, seed=1)
    with pytest.raises(ValueError, match="whole set"):
        spot_check.write_sheet(None, "generated_tuning", golden, tmp_path)
    with pytest.raises(ValueError, match="whole set"):
        spot_check.record_result("generated_final", golden, tmp_path, 4, [])


def test_the_report_keeps_the_halves_apart_and_knows_their_state(golden):
    sha = question_set_sha256("generated", golden)
    rows = [ResultRow(f"r_{half}", "today", None, f"generated_{half}", sha, "search_only", "c", {}, "e")
            for half in halves.HALVES]
    text = render_report(rows)
    assert "tuning half" in text and "final half" in text and text.count("A model wrote these questions") == 2
    states = {"generated": record(golden, "generated", sha, "source", Check("2026-12-28", "code", 8))}
    assert provisional(rows[0], states)
    assert "checked by code only" in render_report(rows, key_states=states)
