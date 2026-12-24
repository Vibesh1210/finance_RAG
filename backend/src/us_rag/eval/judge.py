"""The judge and its calibration (HLD §12.4, ADR-0031).

The judge grades answers that a finished `full` run has saved. It is a Claude Code agent, so
the work goes to it and comes back by files (eval/handover.py):

    python -m us_rag.eval.judge --make-sheet RUN_ID             about 20 answers for the owner
    python -m us_rag.eval.judge --calibrate --write-tasks       the same answers, for the agent
    python -m us_rag.eval.judge --run RUN_ID --write-tasks      all written answers of a run
    python -m us_rag.eval.judge --take ID --judge claude-code:<model id>    check and save replies
    python -m us_rag.eval.judge --calibrate                     agreement with the owner
    python -m us_rag.eval.judge --run RUN_ID                    the run's row, with the grades

None of these calls a model. The second way is an LLM behind the model gateway: with
`--judge gemini`, --calibrate and --run send each answer that has no grade yet. That way prints
how many calls it will make, stops cleanly at --max-calls or when the quota is used up, and
continues where it stopped when started again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import yaml

from us_rag.eval import handover
from us_rag.eval.handover import Handover, TakenIn, Task
from us_rag.eval.question_sets import golden_folder
from us_rag.eval.results import (
    ResultRow,
    Score,
    append_row,
    read_rows,
    row_from_json,
    row_to_json,
)
from us_rag.models.base import (
    LLM,
    Health,
    LLMReply,
    ModelBadReply,
    ModelQuotaExceeded,
    ModelUnavailable,
)
from us_rag.prompts import load_prompt

RELEVANCE = {"yes": 1.0, "partly": 0.5, "no": 0.0}
GRADED_FILE = "graded_answers_v0.yaml"
CALIBRATION_FILE = "judge_calibration.jsonl"  # in the results folder, committed
MIN_GRADED = 10     # "1 of 1" is no calibration; HLD §12.4 asks for about 20
SHEET_SIZE = 20
JUDGE_MAX_TOKENS = 4096
DEFAULT_MAX_CALLS = 20
REPEAT_SHARE = 0.1  # of the tasks, given to the agent twice: does it agree with itself?


@dataclass(frozen=True)
class Judgement:
    claims_supported: int
    claims_total: int
    relevance: str  # yes | partly | no
    comment: str
    prompt_version: str
    judge_model: str
    judged_on: str = ""  # UTC date of the call, or of taking an agent's reply in

    @property
    def faithfulness(self) -> float | None:
        return self.claims_supported / self.claims_total if self.claims_total else None

    @property
    def all_supported(self) -> bool:
        return self.claims_supported == self.claims_total


class CappedLLM:
    """An LLM that refuses after `max_calls` calls. It raises the quota error, so every
    caller that can pause for a used-up quota also stops cleanly at the cap."""

    def __init__(self, llm: LLM, max_calls: int):
        self.name, self._llm, self.max_calls, self.calls = llm.name, llm, max_calls, 0

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int | None = None,
                 temperature: float = 0.0, json_mode: bool = False) -> LLMReply:
        if self.calls >= self.max_calls:
            raise ModelQuotaExceeded(self.name, "this run", f"stopped at --max-calls {self.max_calls}")
        self.calls += 1
        return self._llm.complete(prompt, system=system, max_tokens=max_tokens,
                                  temperature=temperature, json_mode=json_mode)

    def health(self) -> Health:
        return self._llm.health()


class SavedGrades:
    """Stands where an LLM judge would and only has a name: the grades of an agent are already
    saved. An answer without a grade is an error, never a call."""

    def __init__(self, name: str):
        self.name = name

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int | None = None,
                 temperature: float = 0.0, json_mode: bool = False) -> LLMReply:
        raise ModelUnavailable(self.name, "the saved grades", "an answer has no grade yet")

    def health(self) -> Health:
        return Health(self.name, "the saved grades", True)


def rubric_version(judge_name: str) -> str:
    """An agent gets the same rubric as an LLM, inside a brief that has a version of its own."""
    version = load_prompt("judge").version
    return f"{version}+{load_prompt('judge_agent').version}" if handover.is_agent(judge_name) else version


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def judge_answer(judge: LLM, question: str, passages: Sequence[str], answer: str) -> Judgement:
    """Prompt "judge", json_mode. Never called for numbers-lane answers. A reply that is not
    valid JSON raises ModelBadReply; ModelQuotaExceeded passes through, and the caller then
    saves its progress and stops so the run can resume later."""
    prompt = load_prompt("judge")
    reply = judge.complete(
        prompt.render(question=question, passages=_numbered(passages), answer=answer),
        system=prompt.system or None, json_mode=True, max_tokens=JUDGE_MAX_TOKENS)
    try:
        data = json.loads(reply.text)
    except (ValueError, RecursionError):  # RecursionError: nested too deeply
        raise ModelBadReply(judge.name, "judge", "the reply is not valid JSON"
                            f" (finish reason: {reply.finish_reason})") from None
    return parse_judgement(data, judge.name, prompt.version, reply.model)


def _numbered(passages: Sequence[str]) -> str:
    return "\n\n".join(f"[{i}]\n{text}" for i, text in enumerate(passages, start=1))


def parse_judgement(data: object, judge_name: str, version: str, judge_model: str) -> Judgement:
    """The one check of a grade, whoever gave it. ModelBadReply says what is wrong."""
    def bad(cause: str) -> ModelBadReply:
        return ModelBadReply(judge_name, "judge", cause)

    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        raise bad("the reply has no list of claims")
    if data.get("relevance") not in RELEVANCE:
        raise bad(f"relevance is {data.get('relevance')!r}, not yes, partly or no")
    supported = [c.get("supported") if isinstance(c, dict) else None for c in data["claims"]]
    if not supported or any(not isinstance(s, bool) for s in supported):
        raise bad("every claim needs supported: true or false, and there must be at least one")
    return Judgement(sum(supported), len(supported), data["relevance"],
                     str(data.get("comment", "")), version, judge_model, _today())


def agreement(human: Sequence[tuple[bool, str]], judge: Sequence[Judgement]) -> str:
    """"x of n" answers where both agree on (every claim supported?, relevance). The human
    grades come from golden/graded_answers_v0.yaml, written before seeing the judge's."""
    same = sum((supported, relevance) == (j.all_supported, j.relevance)
               for (supported, relevance), j in zip(human, judge, strict=True))
    return f"{same} of {len(human)}"


def cohens_kappa(first: Sequence[bool], second: Sequence[bool]) -> float | None:
    """Agreement of two graders on yes or no, after taking away what chance alone would give:
    1 is perfect, 0 is no better than chance. None if both gave everything the same grade:
    then chance already explains all of it, and the figure is not defined."""
    n, same = len(first), sum(a == b for a, b in zip(first, second, strict=True))
    chance = sum(first) * sum(second) + (n - sum(first)) * (n - sum(second))  # times n * n
    return None if chance == n * n else (same * n - chance) / (n * n - chance)


# ---- calibration ----


@dataclass(frozen=True)
class Calibration:
    agreement: str | None  # None: not calibrated, and `explanation` says why
    explanation: str
    kappa: float | None = None  # on "is every claim supported?"


def read_graded(golden: Path) -> tuple[list[dict], list[dict]]:
    """(entries the owner has graded, entries still without a grade)"""
    path = golden / GRADED_FILE
    entries = (yaml.safe_load(path.read_text(encoding="utf-8")) or []) if path.exists() else []
    done, waiting = [], []
    for e in entries:
        supported, relevance = e.get("all_claims_supported"), _relevance(e.get("relevance"))
        if supported is None or relevance is None:
            waiting.append(e)
        elif not isinstance(supported, bool) or relevance not in RELEVANCE:
            raise ValueError(f"{GRADED_FILE} {e.get('id')}: grades must be true/false and yes/partly/no")
        else:
            done.append(e | {"relevance": relevance})
    return done, waiting


def _relevance(value) -> str | None:
    return {True: "yes", False: "no"}[value] if isinstance(value, bool) else value  # bare yes/no


def calibration(folder: Path, golden: Path, judge_model: str) -> Calibration:
    """Compares saved judgements with the owner's grades. Makes no calls."""
    graded, waiting = read_graded(golden)
    if len(graded) < MIN_GRADED:
        return Calibration(None, f"{len(graded)} answers are graded by hand ({len(waiting)} wait for"
                                 f" a grade); at least {MIN_GRADED} are needed")
    saved = _saved_judgements(folder / CALIBRATION_FILE)
    judgements = [saved.get(_key(judge_model, e)) for e in graded]
    if missing := sum(j is None for j in judgements):
        return Calibration(None, f"the judge has not graded {missing} of the {len(graded)} hand-graded"
                                 " answers yet (make judge-tasks CALIBRATE=1)")
    human = [(e["all_claims_supported"], e["relevance"]) for e in graded]
    too_kind = sum(j.all_supported and not h[0] for h, j in zip(human, judgements))
    too_strict = sum(h[0] and not j.all_supported for h, j in zip(human, judgements))
    kappa = cohens_kappa([h[0] for h in human], [j.all_supported for j in judgements])
    shown = "not defined, because all grades are the same" if kappa is None else f"{kappa:.2f}"
    return Calibration(agreement(human, judgements),
                       f"Cohen's kappa on 'every claim supported' {shown}; the judge passed {too_kind} answers the owner found unsupported, and"
                       f" failed {too_strict} the owner found supported", kappa)


def calibrate(judge: LLM, folder: Path, golden: Path) -> Calibration:
    """The judge grades every hand-graded answer it has not graded yet."""
    graded, _ = read_graded(golden)
    todo = _ungraded(folder / CALIBRATION_FILE, judge.name, graded)
    _judge_all(judge, folder / CALIBRATION_FILE, todo)
    return calibration(folder, golden, judge.name)


def write_sheet(folder: Path, golden: Path, run_id: str, *, size: int = SHEET_SIZE) -> Path:
    """The grading sheet for the owner: answers with empty grades. Never overwrites grades."""
    path = golden / GRADED_FILE
    done, waiting = read_graded(golden)
    if done or waiting:
        raise ValueError(f"{path} already holds {len(done) + len(waiting)} answers; not overwritten")
    answers = to_judge(folder, run_id)
    step = max(1, len(answers) // size)  # spread over the set, so all question types appear
    picked = answers[::step][:size]
    if not picked:
        raise ValueError(f"run {run_id} has no written answers to grade")
    header = ("# Hand grades for calibrating the judge (HLD §12.4). OWNER: fill in the two empty\n"
              "# fields of each answer BEFORE looking at any grade from the judge.\n"
              "#   all_claims_supported: true if a passage states every claim, otherwise false\n"
              "#   relevance: \"yes\", \"partly\" or \"no\": does it answer the question?\n"
              f"# Answers from run {run_id}.\n")
    entries = [{"id": f"A{i:02d}", "question_id": a["id"], "question": a["question"],
                "answer": a["answer"], "all_claims_supported": None, "relevance": None,
                "passages": a["passages"]} for i, a in enumerate(picked, start=1)]
    path.write_text(header + yaml.safe_dump(entries, sort_keys=False, allow_unicode=True, width=100),
                    encoding="utf-8")
    return path


# ---- grading a run ----


def to_judge(folder: Path, run_id: str) -> list[dict]:
    """The written answers of a run: {id, question, answer, passages}. Answers from the numbers
    lane, refusals, and answers that only repeat passages have nothing for a judge to grade."""
    path = folder / "runs" / run_id / "questions.jsonl"
    if not path.exists():
        raise ValueError(f"there is no saved run {run_id} in {folder / 'runs'}")
    records = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        records[record["id"]] = record
    return [{"id": r["id"], **r["judge_input"]} for r in records.values() if r.get("judge_input")]


def _work(folder: Path, golden: Path, run_id: str | None) -> tuple[Path, list[dict]]:
    """(the file for the grades, the answers to grade): of a finished run, or, for None, the
    answers that the owner has graded."""
    if run_id is None:
        if not (answers := read_graded(golden)[0]):
            raise ValueError(f"no answer in {GRADED_FILE} is graded by hand yet; the owner goes first")
        return folder / CALIBRATION_FILE, answers
    if not (folder / "runs" / run_id / "row.json").exists():
        raise ValueError(f"run {run_id} is not finished; resume it first")
    if not (answers := to_judge(folder, run_id)):
        raise ValueError(f"run {run_id} has no written answers to judge")
    return folder / "runs" / run_id / "judgements.jsonl", answers


def judge_run(judge: LLM, folder: Path, golden: Path, run_id: str) -> ResultRow:
    """Grade a finished full run and add its row again, now with the judge's scores. Without a
    calibration they go to `uncalibrated_scores`, which the report never shows as final."""
    path, answers = _work(folder, golden, run_id)
    row_file = folder / "runs" / run_id / "row.json"
    row = row_from_json(row_file.read_text(encoding="utf-8"))
    _judge_all(judge, path, _ungraded(path, judge.name, answers))
    saved = _saved_judgements(path)
    judgements = [j for a in answers if (j := saved.get(_key(judge.name, a)))]
    if not judgements:
        raise ValueError("the judge gave no usable reply")
    scores = {
        "faithfulness": Score(sum(j.faithfulness for j in judgements) / len(judgements), len(judgements)),
        "relevance": Score(sum(RELEVANCE[j.relevance] for j in judgements) / len(judgements),
                           len(judgements)),
    }
    state = calibration(folder, golden, judge.name)
    plain = {k: v for k, v in row.scores.items() if k not in scores}
    unusable = len(answers) - len(judgements)
    note = f"judge {judge.name}: {state.explanation}" + (
        f"; {unusable} answers could not be judged" if unusable else "")
    if itself := self_agreement(path, judge.name):
        note += f"; it agreed with itself on {itself} repeated tasks"
    kept = [n for n in row.notes.split(" | ") if n and not n.startswith("judge ")]
    row = replace(row, notes=" | ".join([*kept, note]), judge_agreement=state.agreement,
                  scores=plain | (scores if state.agreement else {}),
                  uncalibrated_scores={} if state.agreement else scores)
    row_file.write_text(row_to_json(row), encoding="utf-8")
    if any(r.run_id == run_id for r in read_rows(folder)):  # a trial run stays out of the table
        append_row(folder, row)
    return row


def _key(judge_model: str, answer: dict) -> tuple[str, str, str, str]:
    """A judgement is reused only for the same text, judge and prompt."""
    text = json.dumps([answer["question"], answer["answer"], answer["passages"]], ensure_ascii=False)
    return (answer["id"], hashlib.sha256(text.encode()).hexdigest()[:16], judge_model,
            rubric_version(judge_model))


def _lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _saved_judgements(path: Path) -> dict[tuple, Judgement]:
    return {tuple(x["key"]): Judgement(**x["judgement"]) for x in _lines(path) if x.get("judgement")}


def _ungraded(path: Path, judge_model: str, answers: Sequence[dict]) -> list[dict]:
    saved = _saved_judgements(path)
    return [a for a in answers if _key(judge_model, a) not in saved]


def _judge_all(judge: LLM, path: Path, answers: Sequence[dict]) -> None:
    """Saves each judgement at once. An unusable reply is recorded and the work goes on; every
    other model error (quota, cap, no connection) passes to the caller."""
    for answer in answers:
        line: dict = {"key": _key(judge.name, answer)}
        try:
            line["judgement"] = asdict(
                judge_answer(judge, answer["question"], answer["passages"], answer["answer"]))
        except ModelBadReply as error:
            line["error"] = str(error)
        _save(path, line)


def _save(path: Path, line: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(line, ensure_ascii=False) + "\n")


# ---- the agent as judge: tasks out, grades in (ADR-0031) ----


def prepare_tasks(folder: Path, golden: Path, run_id: str | None, *,
                  repeat_share: float = REPEAT_SHARE, dice: random.Random | None = None) -> Handover:
    """Blind tasks: shuffled, under random ids, with nothing that says which run, configuration
    or model an answer comes from. A share of them comes a second time, in another part."""
    if not 0 <= repeat_share <= 1:
        raise ValueError("the share of repeated tasks must be between 0 and 1")
    _, answers = _work(folder, golden, run_id)
    dice = dice or random.SystemRandom()
    order = dice.sample(range(len(answers)), len(answers))
    twice = order[:max(1, round(repeat_share * len(order)))] if repeat_share else []
    # first stretch: the originals of the repeated tasks and enough others to make up half
    cut = max(len(twice), (len(order) + len(twice)) // 2) if twice else len(order)
    stretches, tasks = [], {}
    for picked in ([(i, False) for i in order[:cut]],
                   [(i, False) for i in order[cut:]] + [(i, True) for i in twice]):
        dice.shuffle(picked)
        stretch = []
        for i, repeat in picked:
            answer, task_id = answers[i], f"T-{dice.getrandbits(32):08x}"
            tasks[task_id] = {"answer": _key("", answer)[:2], "repeat": repeat}
            stretch.append(Task(task_id, (
                f"Question: {answer['question']}\n\n<passages>\n{_numbered(answer['passages'])}\n"
                f"</passages>\n\n<answer>\n{answer['answer']}\n</answer>")))
        stretches.append(stretch)
    if len(tasks) != len(order) + len(twice):
        raise ValueError("two tasks drew the same id; run the command again")
    prompt = load_prompt("judge")
    rubric = prompt.render(question="(the question of the task)", passages="(the passages of the task)",
                           answer="(the answer of the task)")
    return Handover("judge_agent", f"{prompt.system}\n\n{rubric}", handover.split(stretches),
                    {"kind": "judge", "version": rubric_version("claude-code:any"), "run_id": run_id,
                     "tasks": tasks})


def take_judgements(folder: Path, golden: Path, handover_id: str, judge_name: str) -> TakenIn:
    """Checks an agent's replies like those of an LLM and saves the good ones where --run and
    --calibrate look for them. Repeating it adds only what is new."""
    handover.check_agent(judge_name)
    key = handover.read_key(folder / "runs", handover_id, "judge")
    version = rubric_version(judge_name)
    handover.check_version(key, version)
    path, answers = _work(folder, golden, key["run_id"])
    handover.check_one_agent(_lines(path), handover_id, judge_name, lambda line: line["key"][2])
    good, problems = handover.read_replies(
        folder / "runs", handover_id, key,
        lambda _, reply: parse_judgement(reply, judge_name, version, judge_name))
    keys = {k[:2]: k for k in (_key(judge_name, a) for a in answers)}
    saved, done = _saved_judgements(path), {line.get("task") for line in _lines(path)}
    new = already = 0
    for task_id, judgement in good.items():
        task = key["tasks"][task_id]
        full = keys.get(tuple(task["answer"]))
        if full is None:
            problems[task_id] = "the answer has changed since the tasks were written"
        elif task_id in done or (not task["repeat"] and full in saved):
            already += 1
        else:
            _save(path, {"key": full, "repeat" if task["repeat"] else "judgement": asdict(judgement),
                         "handover": handover_id, "task": task_id})
            new += 1
    return TakenIn(new, already, problems, self_agreement(path, judge_name))


def self_agreement(path: Path, judge_name: str) -> str | None:
    """"x of n" repeated tasks that got the same grade twice: the same (every claim supported?,
    relevance), as in the comparison with the owner. None: no task was repeated."""
    saved, version = _saved_judgements(path), rubric_version(judge_name)
    pairs = [(first, Judgement(**line["repeat"])) for line in _lines(path)
             if line.get("repeat") and line["key"][2:] == [judge_name, version]
             and (first := saved.get(tuple(line["key"])))]
    if not pairs:
        return None
    return agreement([(a.all_supported, a.relevance) for a, _ in pairs], [b for _, b in pairs])


def _saved_agent(path: Path, job: str) -> str:
    """The agent whose grades are saved, so that a person need not type its name again."""
    names = {line["key"][2] for line in _lines(path) if handover.is_agent(line["key"][2])}
    if len(names) == 1:
        return names.pop()
    if names:
        raise ValueError(f"several graders are saved ({', '.join(sorted(names))}); choose one with"
                         " JUDGE=<name>")
    raise ValueError(f"no grades are saved yet. Write the tasks with `make judge-tasks {job}`, give them"
                     " to a Claude Code agent, and take its replies in with `make judge-take`"
                     " (docs/runbook.md, section 6)")


def _main_tasks(args, folder: Path, golden: Path) -> int:
    work = prepare_tasks(folder, golden, args.run, repeat_share=args.repeat)
    print(f"{work.count} tasks in {len(work.parts)} files, repeated ones included.")
    if args.dry_run:
        return 0
    saved = work.save(folder / "runs")
    print("Give each file to a fresh Claude Code agent as its whole brief:")
    print("\n".join(f"  {path}" for path in saved.files))
    print(f"Then: make judge-take HANDOVER={saved.id} JUDGE=claude-code:<model id>")
    return 0


def _main_take(args, folder: Path, golden: Path) -> int:
    if not args.judge:
        raise ValueError("name the grader: --judge claude-code:<model id>")
    taken = take_judgements(folder, golden, args.take, args.judge)
    print(f"{taken.new} grades taken in, {taken.already} were there already.")
    if taken.self_agreement:
        print(f"The grader agreed with itself on {taken.self_agreement} repeated tasks.")
    for place, why in taken.problems.items():
        print(f"  not taken in: {place}: {why}")
    if taken.problems:
        print("Let an agent complete or correct the replies, then run the same command again.")
        return 3
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.models.base import ModelError
    from us_rag.models.factory import build_models
    from us_rag.settings import load_settings

    parser = argparse.ArgumentParser(description="Grade written answers")
    job = parser.add_mutually_exclusive_group(required=True)
    job.add_argument("--run", metavar="RUN_ID", help="the answers of a finished full run")
    job.add_argument("--calibrate", action="store_true", help="the hand-graded answers")
    job.add_argument("--take", metavar="HANDOVER", help="check and save the replies of an agent")
    job.add_argument("--make-sheet", metavar="RUN_ID", help="write answers for the owner to grade")
    parser.add_argument("--write-tasks", action="store_true",
                        help="with --run or --calibrate: write blind tasks for an agent")
    parser.add_argument("--repeat", type=float, default=REPEAT_SHARE, metavar="SHARE",
                        help="share of the tasks given twice (default 0.1)")
    parser.add_argument("--judge", help="claude-code:<model id>, or gemini to call that LLM")
    parser.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS, help="gemini only")
    parser.add_argument("--dry-run", action="store_true", help="only say how much work there is")
    args = parser.parse_args(argv)
    settings, golden = load_settings(), golden_folder()
    folder = settings.eval_dir
    try:
        if args.make_sheet:
            print(f"written: {write_sheet(folder, golden, args.make_sheet)}")
            return 0
        if args.take:
            return _main_take(args, folder, golden)
        if args.write_tasks:
            return _main_tasks(args, folder, golden)
        path, answers = _work(folder, golden, args.run)
        if args.judge == "gemini":
            if (real := build_models(settings).judge) is None:
                print("Gemini is not configured: set GEMINI_API_KEY.")
                return 2
            print(f"{len(answers)} answers; {len(_ungraded(path, real.name, answers))} calls to"
                  f" {real.name} needed; at most {args.max_calls} in this run.", flush=True)
            judge = CappedLLM(real, args.max_calls)
        else:
            job = f"RUN={args.run}" if args.run else "CALIBRATE=1"
            name = handover.check_agent(args.judge or _saved_agent(path, job))
            missing = len(_ungraded(path, name, answers))
            print(f"{len(answers)} answers; {missing} without a grade from {name}.")
            if missing and not args.dry_run:
                print("Complete them first: `make judge-take` lists what is missing.")
                return 3
            judge = SavedGrades(name)
        if args.dry_run:
            return 0
        try:
            if args.calibrate:
                state = calibrate(judge, folder, golden)
                print(f"agreement: {state.agreement or 'NOT CALIBRATED'} ({state.explanation})")
            else:
                row = judge_run(judge, folder, golden, args.run)
                label = f"agreement {row.judge_agreement}" if row.judge_agreement else "UNCALIBRATED"
                for name, s in (row.scores | row.uncalibrated_scores).items():
                    if name in ("faithfulness", "relevance"):
                        print(f"{name}: {s.value:.2f} (n={s.n}), {label}")
                print(row.notes)
        except ModelError as error:
            print(f"Stopped: {error}\nEverything so far is saved; run the"
                  " same command again to continue.")
            return 3
    except ValueError as error:
        print(f"Error: {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
