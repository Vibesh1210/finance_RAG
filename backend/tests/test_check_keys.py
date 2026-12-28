"""The three checks of an answer key (ADR-0032): the state of a set, code, the second agent.

The first part needs no database. The "agent" is a function that writes reply lines to a file.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
import yaml

from us_rag.env import repo_root
from us_rag.eval import check_keys, filing_text, second_agent
from us_rag.eval.check_keys import calculate, calculation_problems, calculations
from us_rag.eval.key_state import STATE_FILE, Check, KeyState, read_states, record, state_of
from us_rag.eval.question_sets import (
    EvalQuestion,
    ExpectedNumber,
    Quote,
    load_question_set,
    main_entries,
    question_set_sha256,
    set_state,
)
from us_rag.eval.spot_check import render_sheet
from us_rag.eval.second_agent import Item

WRITER, CHECKER = "claude-code:claude-opus-5-6", "claude-code:claude-sonnet-5-6"
GOOD = Check("2026-12-25", "code", 3)
AGENT = Check("2026-12-25", CHECKER, 3, writer=WRITER)
OWNER = Check("2026-12-26", "the owner", 3, sample_of=3, seed=1, sample=("a", "b", "c"))

# ---------- the state ----------


def _record_all(folder, sha="s1"):
    for check, result in (("source", GOOD), ("agent", AGENT), ("owner", OWNER)):
        state = record(folder, "golden_text", sha, check, result)
    return state


def test_a_set_climbs_one_step_with_each_check(tmp_path):
    assert state_of(tmp_path, "golden_text", "s1").state == "draft"  # nothing recorded yet
    assert record(tmp_path, "golden_text", "s1", "source", GOOD).state == "source_checked"
    assert record(tmp_path, "golden_text", "s1", "agent", AGENT).state == "agent_checked"
    assert record(tmp_path, "golden_text", "s1", "owner", OWNER).state == "confirmed"
    assert read_states(tmp_path)["golden_text"] == KeyState("s1", {
        "source": GOOD, "agent": AGENT, "owner": OWNER})
    saved = yaml.safe_load((tmp_path / STATE_FILE).read_text())["golden_text"]
    assert saved["checks"]["owner"]["sample"] == ["a", "b", "c"] and saved["checks"]["agent"]["writer"] == WRITER


def test_a_changed_set_is_a_draft_again(tmp_path):
    _record_all(tmp_path)
    assert state_of(tmp_path, "golden_text", "s1").state == "confirmed"
    assert state_of(tmp_path, "golden_text", "s2").state == "draft"
    assert record(tmp_path, "golden_text", "s2", "source", GOOD).state == "source_checked"  # starts over


def test_the_order_of_the_checks_is_fixed(tmp_path):
    with pytest.raises(ValueError, match="source check has to pass first"):
        record(tmp_path, "golden_text", "s1", "agent", AGENT)
    record(tmp_path, "golden_text", "s1", "source", Check("d", "code", 3, {"F1": "no such quote"}))
    with pytest.raises(ValueError, match="source check"):
        record(tmp_path, "golden_text", "s1", "agent", AGENT)


def test_a_failed_check_sends_the_set_back(tmp_path):
    record(tmp_path, "golden_text", "s1", "source", GOOD)
    record(tmp_path, "golden_text", "s1", "agent", AGENT)
    wrong = Check("d", "the owner", 3, {"b": "wrong year"}, sample_of=3, seed=1, sample=("a", "b", "c"))
    assert record(tmp_path, "golden_text", "s1", "owner", wrong).state == "draft"
    with pytest.raises(ValueError, match="hide the first"):
        record(tmp_path, "golden_text", "s1", "owner", OWNER)


def test_a_word_typed_into_the_file_confirms_nothing(tmp_path):
    record(tmp_path, "golden_text", "s1", "source", GOOD)
    path = tmp_path / STATE_FILE
    path.write_text(path.read_text().replace("state: source_checked", "state: confirmed"))
    assert state_of(tmp_path, "golden_text", "s1").state == "source_checked"


def test_a_check_of_nothing_is_no_check():
    assert KeyState("s", {"source": Check("d", "code", 0)}).state == "draft"


def test_the_writer_cannot_be_the_checker(tmp_path):
    record(tmp_path, "golden_text", "s1", "source", GOOD)
    with pytest.raises(ValueError, match="another agent"):
        record(tmp_path, "golden_text", "s1", "agent", Check("d", WRITER, 3, writer=WRITER))


# ---------- check 1: what code finds without a database ----------


def _q(**changes) -> EvalQuestion:
    return EvalQuestion(**({"id": "X", "question": "?", "as_of": date(2026, 3, 1), "group": "g",
                            "expected_status": "answered"} | changes))


def test_labels_are_only_compared_with_the_rest_of_the_key():
    number = (ExpectedNumber("1", "USD"),)
    assert check_keys.label_problems(_q(numbers=number, route="metric")) == []
    assert "no quote" in check_keys.label_problems(_q())[0]
    assert "holds an answer" in check_keys.label_problems(_q(expected_status="abstained", numbers=number))[0]
    assert "no lane" in check_keys.label_problems(_q(numbers=number, route="numbers"))[0]
    assert "does not fit" in check_keys.label_problems(_q(expected_status="clarify", route="metric"))[0]


def test_every_right_section_and_every_company_needs_a_quote():
    q = _q(sections=(("A", "Item 7"), ("B", "Item 7")), quotes=(Quote("A", "Item 7", "TSMC and Micron"),),
           entities=("TSMC", "Samsung"))
    assert check_keys.section_problems(q) == ["no quote of the key comes from the right section B, Item 7"]
    assert check_keys.entity_problems(q) == ["no quote names Samsung"]


@pytest.mark.parametrize(("text", "result"), [
    ("(130 - 60) / 100", "0.7"), ("-2 * 3", "-6"), ("0.1 + 0.2", "0.3")])
def test_a_calculation_is_exact(text, result):
    assert calculate(text)[0] == Decimal(result)


@pytest.mark.parametrize("text", ["__import__('os')", "2 ** 9", "1 / 0", "1 +", "a + 1", "True + 1"])
def test_anything_but_a_plain_calculation_is_refused(text):
    with pytest.raises(ValueError):
        calculate(text)


def test_the_calculation_is_done_again_at_the_precision_of_the_key():
    text = "Apple 133050000000 / 416161000000 = 0.31971; Microsoft 128528000000 / 281724000000 = 0.45622"
    keys = [ExpectedNumber("0.3197", "ratio"), ExpectedNumber("0.4562", "ratio")]
    problems, inputs = calculation_problems(keys, text)
    assert problems == [] and len(inputs) == 4
    problems, _ = calculation_problems([keys[0], ExpectedNumber("0.4561", "ratio")], text)
    assert len(problems) == 1 and "gives 0.4562, not 0.4561" in problems[0]
    assert "2 calculations for 1" in calculation_problems(keys[:1], text)[0][0]
    turned = ExpectedNumber("5", "USD", either_sign=True)
    assert calculation_problems([turned], "10 - 15")[0] == []


def test_the_real_calculations_and_companies_agree_with_themselves():
    """No database: the arithmetic of the multi-step keys, and names against their quotes."""
    entries = main_entries("multi_step")
    for q in load_question_set("multi_step"):
        if q.numbers:
            assert calculation_problems(q.numbers, entries[q.id]["from"])[0] == [], q.id
            assert calculations(entries[q.id]["from"])
    for q in load_question_set("relationships"):
        assert check_keys.entity_problems(q, ["Walmart Inc."] if q.id == "R04" else []) == [], q.id


# ---------- the figure in a filing ----------


def test_a_figure_is_looked_for_as_a_filing_prints_it():
    assert filing_text.printed_forms(Decimal("416161000000"), "USD")[0] == "416,161"
    assert "16.2 billion" in filing_text.printed_forms(Decimal("16200000000"), "USD")
    assert filing_text.printed_forms(Decimal("-1.5"), "USD/shares") == ["1.50", "1.5"]
    blocks = ["In millions", "2025", "2024", "Net sales", "416,161", "391,035", *["x"] * 40, "1,416,161"]
    (form, text), = filing_text.around_figure(blocks, ["416,161"])  # not inside a longer number
    assert form == "416,161" and text.startswith("In millions | 2025 | 2024 | Net sales | 416,161 | 391,035")


def test_an_excerpt_marks_the_words_and_their_surroundings():
    text = "a " * 400 + "sales rose because prices fell " + "b " * 400
    cut = filing_text.excerpt(filing_text.Shown("t", text, "Sales rose", "u"))
    assert "sales rose because prices fell" in cut and cut.startswith("… a") and cut.endswith("b …")
    assert len(cut) < 800


# ---------- check 2: the second agent ----------


def _ids(path) -> list[str]:
    return re.findall(r"^===== TASK (\S+) =====$", path.read_text(), re.MULTILINE)


def _answer(work, replies=None):
    for number, path in enumerate(work.files, start=1):
        path.with_name(f"replies_{number}.jsonl").write_text("".join(json.dumps(
            {"id": i} | (replies or {}).get(i, {"verdict": "agrees", "reason": ""})) + "\n" for i in _ids(path)))


ITEMS = [Item("a", "claim a"), Item("b", "claim b"), Item("c", "claim c")]


def _work(tmp_path, items=ITEMS, **extra):
    return second_agent.prepare(tmp_path, "demo", "Each task is a claim.", items, extra).save(tmp_path)


def test_verdicts_come_back_once_and_a_refusal_needs_a_reason(tmp_path):
    work = _work(tmp_path)
    assert "Never use your own knowledge" in work.files[0].read_text() and "claim b" in work.files[0].read_text()
    _answer(work, {"b": {"verdict": "disagrees", "reason": "wrong year"}, "c": {"verdict": "cannot tell"}})
    taken = second_agent.take(tmp_path, work.id, CHECKER, WRITER)
    assert (taken.new, taken.open, taken.refused) == (2, ["c"], {"b": "disagrees: wrong year"})
    assert "needs a reason" in taken.problems["c"]
    _answer(work, {"b": {"verdict": "disagrees", "reason": "wrong year"},
                   "c": {"verdict": "cannot tell", "reason": "no table"}})
    taken = second_agent.take(tmp_path, work.id, CHECKER, WRITER)
    assert (taken.new, taken.already, taken.open) == (1, 2, [])
    assert taken.refused["c"] == "cannot tell: no table"


def test_only_changed_claims_are_asked_again(tmp_path):
    work = _work(tmp_path)
    _answer(work, {"b": {"verdict": "disagrees", "reason": "wrong year"}})
    second_agent.take(tmp_path, work.id, CHECKER, WRITER)
    with pytest.raises(ValueError, match="nothing left"):  # a refused claim is not asked twice
        _work(tmp_path)
    repaired = [ITEMS[0], Item("b", "claim b, repaired"), ITEMS[2]]
    work = _work(tmp_path, repaired)
    assert _ids(work.files[0]) == ["b"]
    _answer(work)
    taken = second_agent.take(tmp_path, work.id, CHECKER, WRITER)
    assert taken.refused == {} and taken.open == [] and len(taken.verdicts) == 3


@pytest.mark.parametrize(("checker", "writer", "message"), [
    (WRITER, WRITER, "another agent"), ("sonnet", WRITER, "does not name an agent"),
    (CHECKER, None, "name who wrote"), (CHECKER, "someone", "does not name an agent")])
def test_writer_and_checker_are_two_named_agents(tmp_path, checker, writer, message):
    work = _work(tmp_path)
    _answer(work)
    with pytest.raises(ValueError, match=message):
        second_agent.take(tmp_path, work.id, checker, writer)


def test_a_writer_named_by_the_claims_is_used(tmp_path):
    work = _work(tmp_path, writer=WRITER)
    _answer(work)
    with pytest.raises(ValueError, match="written by"):
        second_agent.take(tmp_path, work.id, CHECKER, "claude-code:other")
    with pytest.raises(ValueError, match="another agent"):
        second_agent.take(tmp_path, work.id, WRITER, None)
    assert second_agent.take(tmp_path, work.id, CHECKER, None).writer == WRITER


# ---------- the whole way, with a database ----------


@pytest.fixture
def small_set(conn, company_id, tmp_path):
    """One numbers question, one lane-only question, and the filing with its fact."""
    from us_rag.store.asof import insert_fact

    golden, public = tmp_path / "golden", datetime(2025, 10, 31, 10, tzinfo=timezone.utc)
    golden.mkdir()
    apple = company_id("AAPL")
    conn.execute("INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime, corpus)"
                 " VALUES ('K-1', %s, '10-K', '2025-10-31', %s, true)", (apple, public))
    insert_fact(conn, company_id=apple, concept="Revenues", axis=None, member=None, value=Decimal("416161000000"),
                unit="USD", period_start=date(2024, 9, 29), period_end=date(2025, 9, 27), period_kind="duration",
                knowledge_time=public, accession="K-1", source="10-K", preliminary=False, human_verified=False)
    bank = [{"id": "Q1", "question": "What was Apple's revenue for fiscal 2025?", "category": "direct_metric",
             "as_of": "2026-03-01", "company": "AAPL", "gold_value": "416161000000", "unit": "USD",
             "provenance": {"accession": "K-1", "concept": "Revenues", "period_end": "2025-09-27"}},
            {"id": "Q2", "question": "What was Apple's revenue?", "category": "fiscal_trap",
             "as_of": "2026-03-01", "company": "AAPL", "expected": "clarify"}]

    def save(**changes):
        (golden / "quant_v0.yaml").write_text(yaml.safe_dump([bank[0] | changes, bank[1]]))
        return golden

    save()
    return save


def test_a_figure_is_compared_with_the_stored_fact(conn, small_set):
    def problems(**changes):
        check, _ = check_keys.check_source(conn, "golden_numbers", small_set(**changes))
        return check.failed_keys.get("Q1", "")

    assert problems() == ""
    assert "the stored figure is 416,161,000,000, not 416,161,000,001" in problems(gold_value="416161000001")
    assert "public on 2025-10-01" in problems(as_of="2025-10-01")
    source = {"accession": "K-1", "concept": "Revenues", "period_end": "2025-09-27"}
    assert "not from K-2" in problems(provenance=source | {"accession": "K-2"})
    assert "no fact" in problems(provenance=source | {"concept": "Sales"})
    assert "does not say where" in problems(provenance=None)


def test_a_set_goes_through_both_checks(conn, small_set, tmp_path):
    golden, runs = small_set(), tmp_path / "runs"
    with pytest.raises(ValueError, match="check 1 has to pass first"):
        check_keys.agent_items(conn, "golden_numbers", golden)
    check, _ = check_keys.check_source(conn, "golden_numbers", golden)
    assert check.only_labels == ("Q2",)
    record(golden, "golden_numbers", question_set_sha256("golden_numbers", golden), "source", check)
    items = check_keys.agent_items(conn, "golden_numbers", golden)
    assert "Figure: 416,161,000,000 USD" in items[0].text and "filing K-1, public since 2025-10-31" in items[0].text
    assert "public on the as-of date: 10-K" in items[1].text
    sha = question_set_sha256("golden_numbers", golden)
    work = second_agent.prepare(runs, "golden_numbers", check_keys.WHAT, items,
                                {"set": "golden_numbers", "sha256": sha, "writer": None}).save(runs)
    _answer(work)
    _, state = check_keys.take(runs, golden, work.id, CHECKER, WRITER)
    assert state.state == set_state("golden_numbers", golden).state == "agent_checked"
    small_set(gold_value="1")
    assert set_state("golden_numbers", golden).state == "draft"
    with pytest.raises(ValueError, match="has changed"):
        check_keys.take(runs, golden, work.id, CHECKER, WRITER)


def test_a_key_that_declines_is_shown_the_nearest_passages(conn, stand_in_chunks, tmp_path):
    """Dates alone do not show that a filing leaves something out."""
    stand_in_chunks("AAPL", "Item 7", "Net sales in Europe include Germany and France.", accession="K-1")
    stand_in_chunks("AAPL", "Item 7", "Weather was mild.", accession="K-1")
    stand_in_chunks("AAPL", "Item 7", "Net sales in Germany rose.", accession="LATER", known="2027-01-01")
    stand_in_chunks("NVDA", "Item 7", "Net sales in Germany rose.", accession="K-2")
    (tmp_path / "factual_v0.yaml").write_text(yaml.safe_dump([
        {"id": "F1", "question": "What were Apple's net sales in Germany?", "category": "unanswerable",
         "as_of": "2026-03-01", "company": "AAPL", "expected": "abstain"}]))
    view, = check_keys.look_at_keys(conn, "golden_text", tmp_path)
    text = check_keys.task_text(view)
    assert "Europe include Germany" in text and "filing K-1" in text
    assert "Weather" not in text and "LATER" not in text and "K-2" not in text
    sheet = render_sheet("golden_text", [view], 1, 1, "0" * 64)  # the owner reads one line instead
    assert "Europe include Germany" not in sheet and "nearest to the question" in sheet


def test_the_brief_names_every_figure_that_the_numbers_lane_knows():
    mappings = yaml.safe_load((repo_root() / "fixtures/metric_mappings.yaml").read_text())
    rows = mappings if isinstance(mappings, list) else mappings["mappings"]
    brief = (repo_root() / "backend/src/us_rag/prompts/check_key_agent.txt").read_text()
    assert [k for k in sorted({r["metric_key"] for r in rows}) if k.replace("_", " ") not in brief] == []
