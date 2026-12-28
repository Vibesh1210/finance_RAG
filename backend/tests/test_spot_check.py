"""The owner's random sample (ADR-0032): drawing it, the sheet, what it allows one to say."""

from __future__ import annotations

from datetime import date

import pytest
import yaml

from us_rag.eval import spot_check
from us_rag.eval.check_keys import KeyView
from us_rag.eval.filing_text import Shown
from us_rag.eval.key_state import Check, record
from us_rag.eval.question_sets import EvalQuestion, load_question_set, question_set_sha256

NAME = "multi_step"


@pytest.fixture
def folders(tmp_path):
    """A set of 40 keys that has passed checks 1 and 2, with its sheet."""
    golden, results = tmp_path / "golden", tmp_path / "results"
    golden.mkdir()
    (golden / "multi_step_v0.yaml").write_text(yaml.safe_dump(
        [{"id": f"S{i:02d}", "question": f"Question {i}?", "as_of": "2026-03-01", "expected": "abstain"}
         for i in range(1, 41)]))
    sha = question_set_sha256(NAME, golden)
    record(golden, NAME, sha, "source", Check("d", "code", 40))
    record(golden, NAME, sha, "agent", Check("d", "claude-code:b", 40, writer="claude-code:a"))
    path = spot_check.sheet_path(results, NAME, sha)
    path.parent.mkdir(parents=True)
    path.write_text("sheet")
    return golden, results


def _sample(golden) -> list[str]:
    ids = [q.id for q in load_question_set(NAME, golden)]
    return spot_check.draw(ids, question_set_sha256(NAME, golden))[1]


def test_the_sample_is_fixed_by_the_content_of_the_set():
    ids = [f"S{i:02d}" for i in range(40)]
    seed, picked = spot_check.draw(ids, "ab" * 32)
    assert (seed, picked) == spot_check.draw(list(ids), "ab" * 32) and len(set(picked)) == 25
    assert picked == sorted(picked) and picked != spot_check.draw(ids, "cd" * 32)[1]
    assert spot_check.draw(ids[:14], "ab" * 32)[1] == ids[:14]  # a small set is read whole


def test_what_a_clean_sample_allows_one_to_say():
    assert spot_check.most_wrong(40, 25, 0) == 2
    assert spot_check.most_wrong(120, 25, 0) == 12
    assert spot_check.most_wrong(100_000, 25, 0) / 100_000 == pytest.approx(0.113, abs=0.001)  # 1 - 0.05 ** (1/25)
    assert spot_check.most_wrong(40, 25, 1) > 2 and spot_check.most_wrong(20, 20, 0) == 0
    assert "at most 2 of the 40 keys are wrong (5%)" in spot_check.what_it_says(40, 25, 0)
    assert "nothing is left to estimate" in spot_check.what_it_says(14, 14, 0)


def test_a_clean_sample_confirms_the_set(folders):
    golden, results = folders
    check, state = spot_check.record_result(NAME, golden, results, 25, [])
    assert state.state == "confirmed" and (check.checked, check.sample_of) == (25, 40)
    assert all(q.confirmed for q in load_question_set(NAME, golden))


def test_a_wrong_key_sends_the_set_back_and_the_numbers_must_add_up(folders):
    golden, results = folders
    sample = _sample(golden)
    outside = next(q.id for q in load_question_set(NAME, golden) if q.id not in sample)
    with pytest.raises(ValueError, match="are 24"):
        spot_check.record_result(NAME, golden, results, 24, [])
    with pytest.raises(ValueError, match="not on the sheet"):
        spot_check.record_result(NAME, golden, results, 24, [outside])
    _, state = spot_check.record_result(NAME, golden, results, 24, [sample[0]], dry_run=True)
    assert state.state == "agent_checked"  # nothing recorded
    check, state = spot_check.record_result(NAME, golden, results, 24, [sample[0]], "wrong year")
    assert state.state == "draft" and check.failed_keys == {sample[0]: "wrong year"}
    assert not any(q.confirmed for q in load_question_set(NAME, golden))


def test_a_result_belongs_to_the_sheet_of_this_content(folders):
    golden, results = folders
    path = golden / "multi_step_v0.yaml"
    path.write_text(path.read_text().replace("Question 7?", "Question seven?"))
    with pytest.raises(ValueError, match="no sheet"):
        spot_check.record_result(NAME, golden, results, 25, [])


def test_the_sheet_holds_what_a_person_needs():
    q = EvalQuestion("F1", "Why did sales rise?", date(2026, 3, 1), "g", "answered")
    shown = Shown("Apple, form 10-K", "Before. Sales rose because of [iPhone] *demand*. After.",
                  "Sales rose because", "https://www.sec.gov/x.htm")
    text = spot_check.render_sheet("golden_text", [KeyView(q, key=("Outcome: answered",), shown=(shown, shown))],
                                   40, 7, "ab" * 32)
    for wanted in ("1 of the 40", "seed 7", "## 1. F1", "Why did sales rise?", "2026-03-01", "Outcome: answered",
                   r"because of \[iPhone\] \*demand\*. After.", "(https://www.sec.gov/x.htm)",
                   "make spot-result SET=golden_text"):
        assert wanted in text
    assert text.count("Sales rose because") == 1


def test_the_sheet_needs_the_first_two_checks(folders):
    golden, results = folders
    (golden / "set_states.yaml").unlink()
    with pytest.raises(ValueError, match="checks 1 and 2"):
        spot_check.write_sheet(None, NAME, golden, results)


def test_the_sheet_is_written_from_the_database(conn, folders):
    golden, results = folders
    path, count, population = spot_check.write_sheet(conn, NAME, golden, results)
    assert (count, population) == (25, 40)
    text = path.read_text()
    assert text.count("\n## ") == 25 and "names none of the ten companies" in text
