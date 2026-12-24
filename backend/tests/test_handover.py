"""The handover of grading and question writing to a Claude Code agent (ADR-0031).

No database, no model: the "agent" here is a function that writes reply lines to a file.
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from datetime import date

import pytest
import yaml

from us_rag.eval import generate_questions as gen
from us_rag.eval import handover
from us_rag.eval import judge as judging
from us_rag.eval.question_sets import load_question_set
from us_rag.eval.results import ResultRow, append_row, read_rows, row_to_json
from us_rag.models.base import ModelUnavailable

RUN = "20261224T093000.000001Z-3f9a_with_rerank_golden_text"
ME = "claude-code:claude-opus-5-6"
GOOD = {"claims": [{"claim": "c", "supported": True}, {"claim": "d", "supported": False}],
        "relevance": "partly", "comment": ""}


@pytest.fixture
def run(tmp_path):
    """A finished run with 20 written answers and one refusal; the results and golden folders."""
    results, golden = tmp_path / "results", tmp_path / "golden"
    home = results / "runs" / RUN
    home.mkdir(parents=True)
    golden.mkdir()
    lines = [{"id": f"F{i:02d}", "judge_input": {
        "question": f"What about topic {i}?", "passages": [f"Topic {i} grew.", "Other text."],
        "answer": f"Topic {i} grew [p1]."}} for i in range(1, 21)] + [{"id": "F99", "judge_input": None}]
    (home / "questions.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    row = ResultRow(run_id=RUN, configuration="with_rerank", compared_with="today",
                    question_set="golden_text", question_set_sha256="x", mode="full",
                    code_version="abc", models={"llm": "gemma-secret-writer"}, embedder_identity="e")
    (home / "row.json").write_text(row_to_json(row))
    append_row(results, row)
    return results, golden


def _ids(path) -> list[str]:
    return re.findall(r"^===== TASK (\S+) =====$", path.read_text(), re.MULTILINE)


def _answer(work, reply=lambda task: GOOD, skip=()):
    """The agent: one reply line for each task of each part."""
    for number, path in enumerate(work.files, start=1):
        path.with_name(f"replies_{number}.jsonl").write_text("".join(
            json.dumps({"id": task} | reply(task)) + "\n" for task in _ids(path) if task not in skip))


def _tasks(run, run_id=RUN, **options):
    return judging.prepare_tasks(*run, run_id, dice=random.Random(1), **options).save(run[0] / "runs")


# ---------- the judge's tasks ----------


def test_the_tasks_are_blind_shuffled_and_carry_the_rubric(run):
    work = _tasks(run)
    text = "\n".join(p.read_text() for p in work.files)
    for hidden in ("with_rerank", "today", "gemma", "golden_text", RUN, "F01", "F20"):
        assert hidden not in text
        assert all(hidden not in str(p.relative_to(run[0])) for p in work.files)
    for path in work.files:  # each part is a whole brief
        assert "A claim is supported only if a passage states it" in path.read_text()
        assert str(path.with_name(path.name.replace("part", "replies")).with_suffix(".jsonl")) in path.read_text()
    order = [int(n) for n in re.findall(r"^Question: What about topic (\d+)", text, re.MULTILINE)]
    assert set(order) == set(range(1, 21)) and order != sorted(order)
    # the folder that the agent works in does not hold the way back to the run
    assert sorted(p.name for p in work.files[0].parent.iterdir()) == ["part_1.md", "part_2.md"]


def test_one_task_in_ten_comes_twice_and_never_in_the_same_part(run):
    work = _tasks(run)
    parts = [re.findall(r"^Question: (.+)$", p.read_text(), re.MULTILINE) for p in work.files]
    counts = Counter(q for part in parts for q in part if "topic" in q)
    assert sorted(counts.values()) == [1] * 18 + [2] * 2
    assert all(max(Counter(part).values()) == 1 for part in parts)
    ids = [i for p in work.files for i in _ids(p)]
    assert len(set(ids)) == 22
    assert sum(len(_ids(p)) for p in _tasks(run, repeat_share=0).files) == 20
    with pytest.raises(ValueError, match="between 0 and 1"):
        _tasks(run, repeat_share=10)


def test_long_tasks_are_spread_over_more_parts(run, monkeypatch):
    monkeypatch.setattr(handover, "PART_CHARS", 300)
    work = _tasks(run)
    assert len(work.files) > 2 and sum(len(_ids(p)) for p in work.files) == 22


def test_only_a_finished_run_with_written_answers_is_handed_over(run):
    with pytest.raises(ValueError, match="not finished"):
        _tasks(run, run_id="nothing")
    with pytest.raises(ValueError, match="graded by hand"):
        _tasks(run, run_id=None)


# ---------- taking the grades in ----------


def _take(run, work, judge=ME):
    return judging.take_judgements(*run, work.id, judge)


def test_grades_are_taken_in_once_and_the_row_needs_no_call(run):
    work = _tasks(run)
    _answer(work)
    taken = _take(run, work)
    assert (taken.new, taken.already, taken.problems) == (22, 0, {})
    path = run[0] / "runs" / RUN / "judgements.jsonl"
    before = path.read_bytes()
    again = _take(run, work)
    assert (again.new, again.already) == (0, 22) and path.read_bytes() == before

    row = judging.judge_run(judging.SavedGrades(ME), *run, RUN)
    assert row.uncalibrated_scores["faithfulness"].value == 0.5
    assert row.uncalibrated_scores["relevance"].n == 20  # the repeats are not counted twice
    assert f"judge {ME}" in row.notes and "agreed with itself on 2 of 2" in row.notes
    assert read_rows(run[0])[-1].uncalibrated_scores == row.uncalibrated_scores
    assert path.read_bytes() == before
    saved = json.loads(before.splitlines()[0])
    grade = saved.get("judgement") or saved["repeat"]
    assert grade["judge_model"] == ME and date.fromisoformat(grade["judged_on"])
    assert grade["prompt_version"] == judging.rubric_version(ME) != judging.rubric_version("gemini-x")


def test_bad_and_missing_replies_are_listed_and_the_work_continues(run):
    work = _tasks(run, repeat_share=0)
    first, second, third = _ids(work.files[0])[:3]
    bad = {first: {"claims": [], "relevance": "yes"}, second: GOOD | {"relevance": "very"}}
    _answer(work, lambda task: bad.get(task, GOOD), skip={third})
    replies = work.files[0].with_name("replies_1.jsonl")
    with replies.open("a") as out:
        out.write("```\n" + json.dumps({"id": "T-unknown"} | GOOD) + "\n")
    taken = _take(run, work)
    assert taken.new == 17
    assert "at least one" in taken.problems[first] and "'very'" in taken.problems[second]
    assert "no reply" in taken.problems[third] and "part_1.md" in taken.problems[third]
    assert "not the id of a task" in taken.problems["T-unknown"]
    assert any("not JSON" in p for p in taken.problems.values())
    with pytest.raises(ModelUnavailable):  # no row from a part of the answers
        judging.judge_run(judging.SavedGrades(ME), *run, RUN)

    with replies.open("a") as out:  # the corrected lines come after the bad ones
        out.writelines(json.dumps({"id": task} | GOOD) + "\n" for task in (first, second, third))
    taken = _take(run, work)
    assert (taken.new, taken.already) == (3, 17) and first not in taken.problems
    assert judging.judge_run(judging.SavedGrades(ME), *run, RUN).uncalibrated_scores["relevance"].n == 20


def test_two_different_replies_to_one_task_are_refused(run):
    work = _tasks(run, repeat_share=0)
    _answer(work)
    task = _ids(work.files[0])[0]
    with work.files[0].with_name("replies_1.jsonl").open("a") as out:
        out.write(json.dumps({"id": task} | GOOD | {"relevance": "no"}) + "\n")
    assert "different replies" in _take(run, work).problems[task]


def test_self_agreement_counts_the_repeated_tasks(run):
    work = _tasks(run, repeat_share=0.5)
    seen: Counter[str] = Counter()
    question = {i: q for p in work.files for i, q in re.findall(
        r"^===== TASK (\S+) =====\nQuestion: (.+)$", p.read_text(), re.MULTILINE)}

    def reply(task):  # another grade the second time, for topics 1 to 9 only
        seen[question[task]] += 1
        changed = seen[question[task]] == 2 and len(question[task]) == len("What about topic 1?")
        return GOOD | {"relevance": "no"} if changed else GOOD

    _answer(work, reply)
    twice = [q for q, n in Counter(question.values()).items() if n == 2]
    kept = sum(len(q) != len("What about topic 1?") for q in twice)
    assert len(twice) == 10 and 0 < kept < 10
    assert _take(run, work).self_agreement == f"{kept} of 10"


def test_the_grader_is_named_and_the_answers_must_be_the_same(run):
    work = _tasks(run)
    _answer(work)
    for name in ("claude", "claude-code:", "gemini:x", "claude-code:a b"):
        with pytest.raises(ValueError, match="claude-code:<model id>"):
            _take(run, work, name)
    with pytest.raises(ValueError, match="no handover"):
        judging.take_judgements(*run, "../../x", ME)
    path = run[0] / "runs" / RUN / "questions.jsonl"
    path.write_text(path.read_text().replace("Topic 7 grew [p1]", "Topic 7 fell [p1]"))
    problems = _take(run, work).problems
    assert problems and all("changed" in p for p in problems.values())
    with pytest.raises(ValueError, match="already taken in as"):
        _take(run, work, "claude-code:another-model")


def test_tasks_written_with_an_older_rubric_are_refused(run, monkeypatch):
    work = _tasks(run)
    _answer(work)
    monkeypatch.setattr(judging, "rubric_version", lambda name: "judge.v9")
    with pytest.raises(ValueError, match="judge.v9"):
        _take(run, work)


# ---------- calibration ----------


def test_calibration_on_taken_in_grades(run):
    results, golden = run
    path = judging.write_sheet(results, golden, RUN)
    entries = yaml.safe_load(path.read_text())
    for i, entry in enumerate(entries):
        entry |= {"all_claims_supported": i < 14, "relevance": "partly"}
    path.write_text(yaml.safe_dump(entries))
    work = _tasks(run, run_id=None)
    assert "all_claims_supported" not in "".join(p.read_text() for p in work.files)

    # the worked example of the EV1 plan: 13 yes/yes, 1 yes/no, 3 no/yes, 3 no/no
    supported = {e["question"]: i < 13 or i in (14, 15, 16) for i, e in enumerate(entries)}
    question = {i: q for p in work.files for i, q in re.findall(
        r"^===== TASK (\S+) =====\nQuestion: (.+)$", p.read_text(), re.MULTILINE)}
    _answer(work, lambda task: GOOD | {
        "claims": [{"claim": "c", "supported": supported[question[task]]}]})
    _take(run, work)
    state = judging.calibrate(judging.SavedGrades(ME), results, golden)
    assert state.agreement == "16 of 20" and round(state.kappa, 2) == 0.47
    assert "0.47" in state.explanation

    work = _tasks(run)
    _answer(work)
    _take(run, work)
    row = judging.judge_run(judging.SavedGrades(ME), results, golden, RUN)
    assert row.judge_agreement == "16 of 20" and row.scores["relevance"].value == 0.5
    assert "0.47" in row.notes


def test_kappa_needs_some_difference():
    assert judging.cohens_kappa([True, False], [True, False]) == 1.0
    assert judging.cohens_kappa([True, False], [False, True]) == -1.0
    assert judging.cohens_kappa([True, True], [True, True]) is None


# ---------- the commands ----------


@pytest.fixture
def commands(run, monkeypatch):
    """The two programs on the folders of the test; building any model fails."""
    from us_rag import settings
    from us_rag.models import factory

    def no_model(_settings):
        raise AssertionError("a model was built")

    monkeypatch.setattr(factory, "build_models", no_model)
    monkeypatch.setattr(settings, "load_settings", lambda: settings.Settings(eval_dir=run[0]))
    monkeypatch.setattr(judging, "golden_folder", lambda: run[1])
    monkeypatch.setattr(gen, "golden_folder", lambda: run[1])
    return run


def test_the_judge_command_from_tasks_to_row_builds_no_model(commands, capsys):
    results, _ = commands
    assert judging.main(["--run", RUN]) == 2  # no grades yet: it says how to get them
    assert "judge-tasks" in capsys.readouterr().out
    assert judging.main(["--run", RUN, "--write-tasks", "--dry-run"]) == 0
    assert "22 tasks" in capsys.readouterr().out and not (results / "runs" / "handover").exists()
    assert judging.main(["--run", RUN, "--write-tasks"]) == 0
    out = capsys.readouterr().out
    assert "with_rerank" not in "".join(line for line in out.splitlines() if "part_" in line)
    folder = next((results / "runs" / "handover").iterdir())
    take = ["--take", folder.name, "--judge", ME]
    assert judging.main(take) == 3  # nothing replied yet
    for number in (1, 2):
        (folder / f"replies_{number}.jsonl").write_text("".join(
            json.dumps({"id": i} | GOOD) + "\n" for i in _ids(folder / f"part_{number}.md")))
    assert judging.main(take) == 0
    assert "agreed with itself on 2 of 2" in capsys.readouterr().out
    assert judging.main(["--run", RUN]) == 0  # the one saved grader is found by itself
    assert "UNCALIBRATED" in capsys.readouterr().out


# ---------- question writing ----------


def _passage(i):
    return gen.SampledPassage(
        ticker="AAPL", accession=f"ACC-{i}", doc_type="10-K", section="Item 7",
        public_date=date(2025, 1, 10), company="Apple", period="FY2024",
        text=f"Company number {i} said that demand for product {i} grew because prices fell sharply.")


def _question(p, i, **changes):
    return {"question": f"What happened to product {i} at Apple?", "quote": p.text,
            "accession": p.accession, "section": p.section, "kind": "reason"} | changes


def _save_sample(folder, passages):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "passages.jsonl").write_text("".join(
        json.dumps(vars(p), default=str) + "\n" for p in passages))


class _NoChunks:
    """Stands where the database would: it holds no other filing with the same sentence."""

    def execute(self, *_):
        return self

    def fetchall(self):
        return []


def test_questions_are_handed_over_taken_in_and_filtered(tmp_path):
    passages, work_folder = [_passage(i) for i in range(1, 7)], tmp_path / "runs" / "generate"
    _save_sample(work_folder, passages)
    work = gen.prepare_questions(passages, work_folder).save(tmp_path / "runs")
    text = work.files[0].read_text()
    for wanted in ("Company: Apple (AAPL)", "Form: 10-K", "Section: Item 7", "Period: FY2024",
                   "Public since: 2025-01-10", passages[0].text,
                   "Ask what an investor or analyst would really ask"):
        assert wanted in text
    replies = {f"G00{i}": _question(p, i) for i, p in enumerate(passages, start=1)}
    replies["G002"]["quote"] = "This sentence is nowhere in the passage at all."
    replies["G003"]["accession"] = "ACC-1"
    replies["G004"]["kind"] = "funny"
    replies["G005"]["question"] = f"Is it so that {passages[4].text}"
    _answer(work, replies.get)
    taken = gen.take_questions(tmp_path / "runs", work.id, ME)
    assert taken.new == 4 and set(taken.problems) == {"G003", "G004"}
    assert taken.filtered == {"quote_not_found": 1, "leaks_answer": 1}
    before = (work_folder / "written.jsonl").read_bytes()
    assert (gen.take_questions(tmp_path / "runs", work.id, ME).new,
            (work_folder / "written.jsonl").read_bytes()) == (0, before)

    # the next tasks file holds only what is still open
    assert len(_ids(gen.prepare_questions(passages, work_folder).save(tmp_path / "runs").files[0])) == 2
    replies |= {"G003": _question(passages[2], 3), "G004": _question(passages[3], 4)}
    _answer(work, replies.get)
    assert gen.take_questions(tmp_path / "runs", work.id, ME).new == 2
    data = gen.freeze(_NoChunks(), work_folder, tmp_path)
    assert (data["model"], data["status"]) == (ME, "draft") and "write_question_agent" in data["prompt_version"]
    assert {r["id"]: r["reason"] for r in data["rejected"]} == {
        "G002": "quote_not_found", "G005": "leaks_answer"}
    assert data["questions"][0]["kind"] == "reason" and data["questions"][0]["as_of"] == date(2025, 1, 11)
    assert not any(q.confirmed for q in load_question_set("generated", tmp_path))
    with pytest.raises(ValueError, match="nothing left"):
        gen.prepare_questions(passages, work_folder)


def test_the_two_kinds_of_handover_are_not_mixed_up(run):
    work = gen.prepare_questions([_passage(1)], run[0] / "runs" / "generate").save(run[0] / "runs")
    with pytest.raises(ValueError, match="question"):
        _take(run, work)
    with pytest.raises(ValueError, match="judge"):
        gen.take_questions(run[0] / "runs", _tasks(run).id, ME)


def test_the_question_command_uses_a_saved_sample_without_database_or_model(commands, capsys, monkeypatch):
    from us_rag import db

    def no_database():
        raise AssertionError("the database was opened")

    monkeypatch.setattr(db, "connect_ro", no_database)
    _save_sample(commands[0] / "runs" / "generate_seed1_per20", [_passage(1)])
    assert gen.main(["--dry-run"]) == 0 and "1 task" in capsys.readouterr().out
    assert gen.main([]) == 0
    home = next((commands[0] / "runs" / "handover").iterdir())
    (home / "replies_1.jsonl").write_text(json.dumps({"id": "G001"} | _question(_passage(1), 1)))
    assert gen.main(["--take", home.name, "--writer", ME]) == 0
    assert "1 new" in capsys.readouterr().out


def test_an_llm_judge_is_the_second_way_and_only_on_request(commands, capsys, monkeypatch):
    from us_rag.models import factory
    from us_rag.models.base import ModelSet
    from us_rag.models.stand_in import StandInEmbedder, StandInLLM

    llm = StandInLLM(lambda prompt: json.dumps(GOOD))
    monkeypatch.setattr(factory, "build_models", lambda s: ModelSet(embedder=StandInEmbedder(), judge=llm))
    assert judging.main(["--run", RUN, "--judge", "gemini", "--max-calls", "15"]) == 3
    assert "--max-calls 15" in capsys.readouterr().out and len(llm.prompts) == 15
    assert judging.main(["--run", RUN, "--judge", "gemini"]) == 0 and len(llm.prompts) == 20
    assert judging.main(["--run", RUN]) == 2  # its grades never pass for those of an agent
