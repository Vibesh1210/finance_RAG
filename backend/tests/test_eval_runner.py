"""The evaluation runner on stand-in models: rows, resuming, stopping, comparing, judging."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
import yaml

from us_rag.eval import judge as judging
from us_rag.eval import runner
from us_rag.eval.judge_state import JudgeTest, add_test
from us_rag.eval.key_state import Check, read_states, record
from us_rag.eval.results import ResultRow, read_rows, render_report
from us_rag.models.base import ModelError, ModelQuotaExceeded, ModelSet, ModelUnavailable
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query.stages import context, generate, rerank, rewrite, search
from us_rag.query.stages.registry import StageSet
from us_rag.query.stages.types import CheckResult, Draft
from us_rag.settings import Settings

QUESTIONS = [
    ("F1", "What did Apple say about its supply chain risk?", "A1", "supply chain risk is high"),
    ("F2", "What did Apple say about competition?", "A2", "competition is intense"),
    ("F3", "What did Apple say about privacy law?", "A3", "privacy law may change"),
]


@pytest.fixture
def setup(conn, stand_in_chunks, tmp_path):
    """Three questions with their chunks, a results folder, and stand-in models."""
    golden = tmp_path / "golden"
    golden.mkdir()
    for _, _, accession, sentence in QUESTIONS:
        stand_in_chunks("AAPL", "Item 1A", f"We believe {sentence} for Apple.", accession=accession)
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk, competition and privacy law for Apple",
                    accession="FUTURE", known="2026-01-01")
    (golden / "factual_v0.yaml").write_text(yaml.safe_dump(
        [{"id": i, "question": q, "category": "narrative", "as_of": "2025-06-01",
          "gold": [{"accession": a, "section": "Item 1A"}]} for i, q, a, _ in QUESTIONS]
        + [{"id": "F4", "question": "What is Apple's CUSIP number?", "category": "unanswerable",
            "as_of": "2025-06-01", "expected": "abstain"}]))
    (golden / "quotes_v0.yaml").write_text(yaml.safe_dump(
        [{"id": i, "status": "draft", "quotes": [{"accession": a, "section": "Item 1A", "quote": s}]}
         for i, _, a, s in QUESTIONS]))
    (golden / "routes_v0.yaml").write_text("- {id: F4, route: unanswerable, status: draft}\n")

    def start(names=("today",), models=None, **options):
        return runner.run(conn, list(names), "golden_text", golden=golden,
                          settings=Settings(eval_dir=tmp_path / "results"),
                          models=models or ModelSet(embedder=StandInEmbedder()), **options)

    start.results, start.golden = tmp_path / "results", golden
    return start


def _stages(**changes) -> StageSet:
    return replace(StageSet(rewrite.off, search.search, rerank.off, context.top_results,
                            generate.passages, lambda ctx, d, p: CheckResult(True)), **changes)


def test_one_row_per_configuration_with_counts(setup):
    rows = setup(["meaning_only", "today"])
    assert [r.configuration for r in rows] == ["today", "meaning_only"]  # the parent comes first
    today, child = rows
    assert read_rows(setup.results) == rows
    assert today.questions == 3 and today.errors == 0           # F4 has nothing to search for
    assert {k: s.n for k, s in today.scores.items()} == dict.fromkeys(today.scores, 3)
    assert today.scores["recall_at_10"].value == today.scores["answer_hit_at_10"].value == 1.0
    assert today.scores["lookahead_leaks"].value == today.scores["answers_in_no_chunk"].value == 0
    assert (today.answer_keys, today.versus_parent, today.compared_with) == ("draft", None, None)
    assert child.compared_run_id == today.run_id
    assert sum(child.versus_parent.values()) == 3 and "total" in child.latency_ms
    folder = setup.results / "runs" / today.run_id
    traces = [json.loads(x) for x in (folder / "traces.jsonl").read_text().splitlines()]
    assert len(traces) == 3 and traces[0]["outcome"]["status"] == "searched"


def test_a_limited_run_adds_no_row(setup):
    rows = setup(limit=2)
    assert rows[0].questions == 2
    assert read_rows(setup.results) == []


def test_a_version_that_does_not_exist_yet_is_not_run_and_the_next_one_is(setup):
    def unfinished(ctx, queries):
        if ctx.configuration.name == "today":
            raise NotImplementedError("not built: search")
        return search.search(ctx, queries)

    first, second = setup(["today", "meaning_only"], stages=_stages(search=unfinished))
    assert (first.status, first.scores) == ("not_run", {}) and "not built" in first.reason
    assert second.status == "complete" and second.comparisons == {}
    report = render_report(read_rows(setup.results))
    assert "**not run**: NotImplementedError: not built: search" in report


def test_missing_models_and_chunk_sets_give_a_reason_before_any_question(setup):
    embedder = StandInEmbedder()
    rows = setup(["with_rerank", "small_chunks", "with_hyde"], ModelSet(embedder=embedder))
    reasons = {r.configuration: r.reason for r in rows}
    assert "reranker" in reasons["with_rerank"] and "LLM" in reasons["with_hyde"]
    assert "make index SET=small" in reasons["small_chunks"]
    assert embedder.calls == []
    assert "LLM" in setup(mode="full")[0].reason


def test_a_change_after_the_search_is_not_scored_by_search(setup):
    """The row would repeat the parent's scores and read as "no difference"."""
    row = setup(["passages_only"])[0]
    assert row.status == "not_run" and "MODE=full" in row.reason


def test_an_unhealthy_model_is_not_run(setup):
    broken = ModelSet(embedder=StandInEmbedder(error=ModelUnavailable("e", "http://x", "refused")))
    assert "refused" in setup(models=broken)[0].reason


def test_a_failing_question_counts_as_zero_and_the_run_goes_on(setup):
    def fails_once(ctx, queries):
        if "competition" in ctx.question:
            raise ModelError("e", "x", "strange reply")
        return search.search(ctx, queries)

    row = setup(stages=_stages(search=fails_once))[0]
    assert (row.questions, row.errors, row.scores["recall_at_10"].n) == (3, 1, 3)
    assert row.scores["recall_at_10"].value == pytest.approx(2 / 3)
    lines = (setup.results / "runs" / row.run_id / "questions.jsonl").read_text().splitlines()
    assert "strange reply" in json.loads(lines[1])["error"]
    assert "3 (1 failed)" in render_report([row])


def test_a_run_where_everything_fails_is_not_a_row_of_zeros(setup):
    def always(ctx, queries):
        raise ValueError("bad code")

    row = setup(stages=_stages(search=always))[0]
    assert row.status == "not_run" and "bad code" in row.reason


def test_a_stopped_run_continues_where_it_was(setup):
    asked: list[str] = []
    out_of_quota = [True]

    def limited(ctx, queries):
        if len(asked) == 1 and out_of_quota[0]:
            raise ModelQuotaExceeded("e", "x", "429")
        asked.append(ctx.question)
        return search.search(ctx, queries)

    stages = _stages(search=limited)
    with pytest.raises(runner.RunStopped) as stopped:
        setup(["today", "meaning_only"], stages=stages)
    assert stopped.value.rows == [] and read_rows(setup.results) == []
    out_of_quota[0] = False
    rows = setup(["today", "meaning_only"], stages=stages, resume=stopped.value.run_id)
    assert rows[0].run_id == stopped.value.run_id
    assert asked[:3] == [q for _, q, _, _ in QUESTIONS]  # the first was not asked again
    assert rows[0].questions == 3 and rows[1].compared_run_id == rows[0].run_id
    # resuming once more runs nothing: both rows are finished
    assert setup(["today", "meaning_only"], stages=stages, resume=rows[1].run_id) == rows
    assert len(asked) == 6 and len(read_rows(setup.results)) == 2


def test_runs_started_at_the_same_moment_do_not_share_a_folder(setup, monkeypatch):
    moment = datetime(2026, 12, 24, 9, 30, 0, 123456, tzinfo=timezone.utc)

    class StoppedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment

    monkeypatch.setattr(runner, "datetime", StoppedClock)
    first, second = setup()[0], setup()[0]
    assert first.run_id != second.run_id
    assert first.run_id.startswith("20261224T093000.123456Z-")
    assert first.run_id.endswith("_today_golden_text")
    assert [r.run_id for r in read_rows(setup.results)] == [first.run_id, second.run_id]
    for row in (first, second):
        folder = setup.results / "runs" / row.run_id
        assert len((folder / "questions.jsonl").read_text().splitlines()) == 3


def test_run_ids_sort_by_time_also_against_the_older_ones(monkeypatch):
    base = datetime(2026, 12, 24, 9, 30, 0, 5, tzinfo=timezone.utc)
    ids = []
    for later in (0, 1, 999_000, 1_000_000, 60_000_000):
        moment = base + timedelta(microseconds=later)
        monkeypatch.setattr(runner, "datetime", type("Clock", (), {"now": lambda tz, m=moment: m}))
        ids.append(runner._new_stamp())
    assert ids == sorted(ids)
    assert "20261224T092959Z" < ids[0] and ids[-1] < "20261224T093101Z"


def test_a_run_with_an_id_from_before_can_still_be_continued(setup, monkeypatch):
    monkeypatch.setattr(runner, "_new_stamp", lambda: "20261223T222647Z")
    old = setup(limit=1)[0]
    assert old.run_id == "20261223T222647Z_today_golden_text"
    monkeypatch.undo()
    assert setup(resume=old.run_id)[0].run_id == old.run_id
    assert setup(["meaning_only"])[0].compared_run_id == old.run_id


def test_a_resumed_run_must_have_the_same_setup(setup):
    row = setup(limit=1)[0]
    with pytest.raises(ValueError, match="not a run of these"):
        setup(["meaning_only"], resume=row.run_id)
    (setup.golden / "routes_v0.yaml").write_text("[]")
    with pytest.raises(ValueError, match="question_set_sha256"):
        setup(resume=row.run_id)


def test_wrong_input_is_refused(setup):
    for options in ({"mode": "fast"}, {"limit": 0}, {"names": ["tody"]}):
        with pytest.raises(ValueError):
            setup(**options)


# ---------- whole answers and the judge ----------

VERDICT = json.dumps({"claims": [{"claim": "c", "supported": True}, {"claim": "d", "supported": False}],
                      "relevance": "partly", "comment": ""})


def _full(setup):
    written = _stages(generate=lambda ctx, passages, feedback: Draft("Risk is high [p1].", "written", ("p1",)),
                      check=lambda ctx, draft, passages: CheckResult(True))
    return setup(mode="full", stages=written,
                 models=ModelSet(embedder=StandInEmbedder(), llm=StandInLLM()))[0]


def test_whole_answers_are_scored_and_saved_for_the_judge(setup):
    row = _full(setup)
    s = {k: (v.value, v.n) for k, v in row.scores.items()}
    assert s == {"answered_when_expected": (1.0, 3), "refusal_correct": (1.0, 1),
                 "router_accuracy": (1.0, 1), "rejection_rate": (0.0, 3), "lookahead_leaks": (0.0, 4)}
    answers = judging.to_judge(setup.results, row.run_id)
    assert [a["id"] for a in answers] == ["F1", "F2", "F3"]  # the refusal has nothing to judge
    assert "supply chain risk is high" in " ".join(answers[0]["passages"])
    assert "investment advice" not in answers[0]["answer"]


def test_passages_repeated_as_they_are_have_nothing_to_judge(setup):
    row = setup(["passages_only"], mode="full")[0]
    assert row.status == "complete" and judging.to_judge(setup.results, row.run_id) == []


def test_expected_companies_are_scored(setup):
    (setup.golden / "factual_v0.yaml").write_text(yaml.safe_dump(
        [{"id": "F1", "question": QUESTIONS[0][1], "as_of": "2025-06-01",
          "entities": ["Risk", "Fabrinet"], "gold": [{"accession": "A1", "section": "Item 1A"}]}]))
    (setup.golden / "quotes_v0.yaml").write_text("[]")
    (setup.golden / "routes_v0.yaml").write_text("[]")
    row = _full(setup)
    assert (row.scores["entities_found"].value, row.scores["entities_found"].n) == (0.5, 1)
    assert "Expected companies named" in render_report([row])


def test_judge_scores_are_kept_apart_until_the_judge_has_passed_its_test(setup):
    row = _full(setup)
    llm = StandInLLM([VERDICT, VERDICT, "broken"])
    with pytest.raises(ModelQuotaExceeded):
        judging.judge_run(judging.CappedLLM(llm, 2), setup.results, row.run_id)
    judged = judging.judge_run(llm, setup.results, row.run_id)
    assert len(llm.prompts) == 3  # it continued: two were already judged
    assert judged.uncalibrated_scores["faithfulness"].value == 0.5
    assert judged.uncalibrated_scores["relevance"].n == 2  # the broken reply is not a score
    assert "faithfulness" not in judged.scores and judged.judge_agreement is None
    assert (judged.judge, judged.judge_state) == ("stand-in-llm", "untested")
    report = render_report(read_rows(setup.results))
    assert "0.50 (n=2) UNTESTED JUDGE" in report

    kinds = ("figure", "claim")
    add_test(setup.results, JudgeTest("stand-in-llm", judging.rubric_version("stand-in-llm"), "2026-12-25",
                                      "abcd1234", "keys", 1, kinds, dict.fromkeys(kinds, 10),
                                      {"figure": 10, "claim": 9}, 20, 1))
    final = judging.judge_run(StandInLLM([VERDICT]), setup.results, row.run_id)
    assert (final.judge_agreement, final.judge_state, final.scores["faithfulness"].n) == ("38 of 40", "tested", 3)
    assert final.uncalibrated_scores == {} and "claim 9 of 10" in final.notes
    report = render_report(read_rows(setup.results))
    assert "UNTESTED JUDGE\n" not in report and "right grade to 38 of 40" in report


def test_the_sources_travel_with_the_passages(setup):
    first = judging.to_judge(setup.results, _full(setup).run_id)[0]
    assert len(first["sources"]) == len(first["passages"]) and "A1 · Item 1A" in first["sources"]


def test_a_score_is_provisional_until_its_set_is_confirmed(setup):
    before = setup(["today"])[0]
    assert (before.answer_keys, before.key_state) == ("draft", "draft")
    assert "PROVISIONAL: the answer keys are a draft" in render_report([before])
    record(setup.golden, "golden_text", before.question_set_sha256, "source", Check("d", "code", 4))
    states = read_states(setup.golden)
    assert "are checked by code only" in render_report([before], key_states=states)
    for check, by in (("agent", "claude-code:b"), ("owner", "the owner")):
        record(setup.golden, "golden_text", before.question_set_sha256, check, Check("d", by, 4))
    states = read_states(setup.golden)
    report = render_report([before], key_states=states)  # the checks came after the run
    assert "(provisional)" not in report and "spot-checked by a person" in report
    after = setup(["today"])[0]
    assert (after.answer_keys, after.key_state) == ("confirmed", "confirmed")
    other = replace(before, question_set_sha256="another content")
    assert "(provisional)" in render_report([other], key_states=states)


# ---------- cost and report ----------


def test_the_cost_of_an_outside_service_is_unknown_until_a_price_is_set(monkeypatch):
    monkeypatch.setenv("LLM_PRICE_PROMPT_PER_MILLION", "99")  # only the settings object counts
    monkeypatch.setenv("LLM_PRICE_COMPLETION_PER_MILLION", "99")
    assert runner._cost(Settings(), 0, 0)[0] == 0.0
    assert runner._cost(Settings(llm_provider="openai_compatible"), 10, 10)[0] == 0.0
    assert runner._cost(Settings(llm_provider="gemini"), 10, 10)[0] is None
    one_missing = Settings(llm_provider="gemini", llm_price_prompt=2.0)
    assert runner._cost(one_missing, 10, 10)[0] is None
    priced = replace(one_missing, llm_price_completion=4.0)
    assert runner._cost(priced, 1_000_000, 500_000)[0] == 4.0
    free = Settings(llm_provider="gemini", llm_price_prompt=0.0, llm_price_completion=0.0)
    assert runner._cost(free, 10, 10) == (0.0, "")  # 0 is a price, not a missing one


def _row(**changes) -> ResultRow:
    return ResultRow(**({"run_id": "20261224T100000Z_today_golden_text", "configuration": "today",
                         "compared_with": None, "question_set": "golden_text",
                         "question_set_sha256": "0", "mode": "search_only", "code_version": "abc",
                         "models": {}, "embedder_identity": "e", "questions": 26} | changes))


def test_the_report_keeps_question_sets_apart_and_names_what_is_missing():
    rows = [_row(), _row(run_id="20261224T110000Z_today_generated", question_set="generated")]
    report = render_report(rows, known_configurations=["today", "with_hyde"],
                           current_sha={"golden_text": "1"})
    hand, model = report.index("Hand-written questions"), report.index("Questions written by a model")
    assert hand < model and "PROVISIONAL" in report
    assert "Not tried yet on this set: with_hyde." in report
    assert "The question files have changed since this run" in report


def test_a_later_failure_does_not_hide_an_earlier_result_but_is_named():
    failed = _row(run_id="20261225T100000Z_today_golden_text", status="not_run", reason="tunnel closed")
    report = render_report([_row(), failed])
    assert "A newer attempt" in report and "tunnel closed" in report
    assert "**not run**" not in report
    with pytest.raises(ValueError, match="reason"):
        _row(status="not_run")
