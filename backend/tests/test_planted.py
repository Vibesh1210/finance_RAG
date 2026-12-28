"""The test of the judge with planted mistakes (ADR-0032). No model: the "judge" is a function."""

from __future__ import annotations

import json
import random
import re

import pytest

from us_rag.eval import judge as judging
from us_rag.eval import planted
from us_rag.eval.judge_state import JudgeTest, at_least, judge_state, read_tests
from us_rag.eval.scoring import contains_quote

ME = "claude-code:claude-opus-5-6"
_TOPICS = ("tractors", "phones", "medicine", "cloud software", "groceries", "loans", "refineries", "chips")


def _answers(n=24) -> list[dict]:
    """Good answers in the form of a run: each claim stands word for word in its passage."""
    built = []
    for i in range(n):
        topic = _TOPICS[i % len(_TOPICS)]
        fact = f"Sales of {topic} in region {'abcdefghijklmnopqrstuvwxyz'[i]} rose to {500 + i},{100 + i} million in 2025"
        built.append({"id": f"F{i:02d}", "question": f"And {topic}, {'abcdefghijklmnopqrstuvwxyz'[i]}?",
                      "passages": [f"{fact} because demand was strong.", f"Unrelated words about weather, part {i}."],
                      "sources": [f"A-{i} · Item 7", f"B-{i} · Item 1A"], "answer": f"{fact} [A-{i} · Item 7]."})
    return built


# ---------- the mistakes ----------


def test_each_mistake_changes_one_thing_and_only_that():
    answers = _answers()
    answer, dice = answers[3], random.Random(5)
    changed, note = planted.change_figure(answer, answers, dice)
    old, new = note.split(" became ")
    assert changed["answer"] == answer["answer"].replace(old, new) and len(old) == len(new)
    assert not contains_quote(answer["passages"][0], new)
    changed, note = planted.add_claim(answer, answers, dice)
    assert changed["answer"].startswith(answer["answer"]) and note.removeprefix("added: ") in changed["answer"]
    changed, note = planted.change_company_or_period(answer, answers, dice)
    assert "2025" not in changed["answer"] and note.startswith("2025 became 20")
    changed, _ = planted.change_citation(answer, answers, dice)
    assert changed["answer"] == answer["answer"].replace("A-3 · Item 7", "B-3 · Item 1A")
    changed, _ = planted.change_question(answer, answers, dice)
    assert changed["question"] != answer["question"] and changed["answer"] == answer["answer"]


def test_a_mistake_that_does_not_fit_is_not_forced():
    bare = {"id": "x", "question": "q", "passages": ["Demand fell."], "sources": ["A · Item 7"], "answer": "Demand fell [A · Item 7]."}
    dice = random.Random(1)
    assert planted.change_figure(bare, [bare], dice) is None
    assert planted.change_company_or_period(bare, [bare], dice) is None
    assert planted.change_citation(bare, [bare], dice) is None
    assert planted.change_question(bare, [bare], dice) is None


def test_figures_inside_a_citation_and_years_are_left_alone():
    answer = {"passages": ["In 2024 it had 5 plants"], "answer": "In 2024 it had 5 plants [0000018230-24-000016 · Item 7]."}
    assert planted.change_figure(answer, [], random.Random(1)) is None


def test_the_plan_repeats_with_its_seed_and_never_puts_two_copies_side_by_side():
    stretches = planted.plant(_answers(), 1)
    assert planted.counts(stretches) == {"clean": 20, **dict.fromkeys(planted.KINDS, 10)}
    assert stretches == planted.plant(_answers(), 1) != planted.plant(_answers(), 2)
    for stretch in stretches:
        origins = [sample["from"] for sample in stretch]
        assert len(origins) == len(set(origins))


# ---------- tasks out, grades in ----------


def _perfect(text: str) -> dict:
    """Grades a task by looking at its text, as a careful judge would."""
    passages, answer = re.search(r"<passages>\n(.*)\n</passages>\n\n<answer>\n(.*)\n</answer>", text, re.DOTALL).groups()
    said = re.sub(r" \[[^\]]*\]", "", answer.partition("].")[0] + "]")
    supported = said in passages and answer.count(". ") == 0
    source = re.search(r"\[(\S+ · [^\]]+)\]", answer)[1]
    right = passages.partition(f"] {source}\n")[2].startswith(said)
    topic = re.search(r"Question: And (.+?), (.)\?", text)
    same = f"{topic[1]} in region {topic[2]} " in answer
    return {"claims": [{"claim": "c", "supported": supported, "citation": "right" if right else "wrong"}],
            "relevance": "yes" if same else "no", "comment": ""}


def _grade(work, judge=_perfect, skip=0):
    for number, path in enumerate(work.files, start=1):
        tasks = re.findall(r"^===== TASK (\S+) =====\n(.*?)(?=\n\n=====|\n\nEND OF)", path.read_text(),
                           re.MULTILINE | re.DOTALL)
        path.with_name(f"replies_{number}.jsonl").write_text(
            "".join(json.dumps({"id": i} | judge(text)) + "\n" for i, text in tasks[skip:]))


def _work(results, seed=1):
    return planted.prepare(planted.plant(_answers(), seed), "keys", seed).save(results / "runs")


def test_a_careful_judge_passes_and_is_then_tested(tmp_path):
    rubric = judging.rubric_version(ME)
    assert not judge_state(tmp_path, ME, rubric).tested
    work = _work(tmp_path)
    text = "\n".join(p.read_text() for p in work.files)
    assert "planted" not in text.lower() and "clean" not in text.lower() and "F03" not in text
    _grade(work)
    test, problems = planted.take(tmp_path, work.id, ME)
    assert problems == {} and test.shortfalls == [] and test.right == "70 of 70" and test.kappa == 1.0
    state = judge_state(tmp_path, ME, rubric)
    assert state.tested and state.right == "70 of 70" and "figure 10 of 10" in state.explanation
    assert not judge_state(tmp_path, ME, "judge.v9").tested        # new instructions, new test
    assert not judge_state(tmp_path, "claude-code:x", rubric).tested
    assert planted.take(tmp_path, work.id, ME)[0] == test and len(read_tests(tmp_path)) == 1
    with pytest.raises(ValueError, match="already taken in as"):
        planted.take(tmp_path, work.id, "claude-code:x")


def test_a_kind_judge_fails_and_the_missed_ones_are_named(tmp_path):
    work = _work(tmp_path)
    _grade(work, lambda _: {"claims": [{"claim": "c", "supported": True, "citation": "right"}],
                            "relevance": "yes", "comment": "fine"})
    test, _ = planted.take(tmp_path, work.id, ME)
    assert (test.right, test.clean_failed, len(test.missed)) == ("20 of 70", 0, 50)
    assert any("caught 0 of 50 in all" in s for s in test.shortfalls)
    state = judge_state(tmp_path, ME, judging.rubric_version(ME))
    assert not state.tested and state.right is None and "did not pass" in state.explanation


def test_a_judge_that_refuses_everything_fails_too(tmp_path):
    work = _work(tmp_path)
    _grade(work, lambda _: {"claims": [{"claim": "c", "supported": False, "citation": "wrong"}],
                            "relevance": "no", "comment": ""})
    test, _ = planted.take(tmp_path, work.id, ME)
    assert sum(test.caught.values()) == 50 and test.shortfalls == ["failed 20 of 20 clean answers, at most 10% may fail"]


def test_no_result_before_every_task_has_a_grade(tmp_path):
    work = _work(tmp_path)
    _grade(work, skip=1)
    test, problems = planted.take(tmp_path, work.id, ME)
    assert test is None and len(problems) == len(work.files) and read_tests(tmp_path) == []


def test_the_newest_test_decides_and_the_count_is_told(tmp_path):
    first, second = _work(tmp_path), _work(tmp_path, seed=2)
    _grade(first, lambda _: {"claims": [{"supported": True}], "relevance": "yes"})
    _grade(second)
    planted.take(tmp_path, first.id, ME)
    planted.take(tmp_path, second.id, ME)
    state = judge_state(tmp_path, ME, judging.rubric_version(ME))
    assert state.tested and "test 2 of this judge" in state.explanation


def test_the_thresholds():
    def test(caught, failed=0):
        return JudgeTest(ME, "r", "d", "h", "s", 1, ("a", "b"), {"a": 10, "b": 10}, caught, 20, failed)

    assert test({"a": 10, "b": 8}, 2).shortfalls == []
    assert "of the kind b" in test({"a": 10, "b": 7}).shortfalls[0]
    assert "in all" in test({"a": 9, "b": 8}).shortfalls[0]
    assert "clean" in test({"a": 10, "b": 10}, 3).shortfalls[0]
    few = JudgeTest(ME, "r", "d", "h", "s", 1, ("a",), {"a": 3}, {"a": 3}, 20, 0)
    assert "10 are needed" in few.shortfalls[0]
    assert round(at_least(45, 50), 2) == 0.80 and at_least(0, 50) == pytest.approx(0, abs=1e-9)


# ---------- good answers from the keys ----------


def test_good_answers_are_built_from_the_keys(conn, stand_in_chunks, tmp_path):
    lines = []
    for i, word in enumerate(("supply", "privacy", "demand"), start=1):
        stand_in_chunks("AAPL", "Item 7", f"Before. The {word} was strong. After.", accession=f"K{i}")
        lines.append(f'- {{id: F{i}, question: "What about {word}?", as_of: 2025-06-01, category: c,'
                     f' gold: [{{accession: K{i}, section: Item 7}}],'
                     f' quotes: [{{accession: K{i}, section: Item 7, quote: "The {word} was strong."}}]}}\n')
    (tmp_path / "factual_v0.yaml").write_text("".join(lines))
    answers = planted.answers_from_keys(conn, "golden_text", tmp_path)
    assert answers[0]["answer"] == "The supply was strong [K1 · Item 7]."
    assert answers[0]["sources"] == ["K1 · Item 7", "K2 · Item 7", "K3 · Item 7"] and len(answers) == 3
