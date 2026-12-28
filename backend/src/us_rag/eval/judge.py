"""The judge: grades for written answers (HLD §12.4, ADR-0031, ADR-0032).

The judge grades answers that a finished `full` run has saved. It is a Claude Code agent, so
the work goes to it and comes back by files (eval/handover.py):

    python -m us_rag.eval.judge --run RUN_ID --write-tasks      all written answers of a run
    python -m us_rag.eval.judge --take ID --judge claude-code:<model id>    check and save replies
    python -m us_rag.eval.judge --run RUN_ID                    the run's row, with the grades

None of these calls a model. The second way is an LLM behind the model gateway: with
`--judge gemini`, --run sends each answer that has no grade yet. That way prints how many calls it
will make, stops cleanly at --max-calls or when the quota is used up, and continues where it
stopped when started again.

Whether a judge can be trusted is a separate question: eval/planted.py tests it with mistakes that
code has put into good answers. Scores of an untested judge are kept apart and marked.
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

from us_rag.eval import handover
from us_rag.eval.handover import Handover, TakenIn, Task
from us_rag.eval.judge_state import judge_state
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
    citations_wrong: int = 0  # claims whose citation leads to a passage that does not state them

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


def judge_answer(judge: LLM, question: str, passages: Sequence[str], answer: str,
                 sources: Sequence[str] = ()) -> Judgement:
    """Prompt "judge", json_mode. Never called for numbers-lane answers. A reply that is not
    valid JSON raises ModelBadReply; ModelQuotaExceeded passes through, and the caller then
    saves its progress and stops so the run can resume later."""
    prompt = load_prompt("judge")
    reply = judge.complete(
        prompt.render(question=question, passages=_numbered(passages, sources), answer=answer),
        system=prompt.system or None, json_mode=True, max_tokens=JUDGE_MAX_TOKENS)
    try:
        data = json.loads(reply.text)
    except (ValueError, RecursionError):  # RecursionError: nested too deeply
        raise ModelBadReply(judge.name, "judge", "the reply is not valid JSON"
                            f" (finish reason: {reply.finish_reason})") from None
    return parse_judgement(data, judge.name, prompt.version, reply.model)


def _numbered(passages: Sequence[str], sources: Sequence[str] = ()) -> str:
    """With `sources` ("accession · section", as in a citation) a grader can follow a citation."""
    heads = [f" {source}" for source in sources] if len(sources) == len(passages) else [""] * len(passages)
    return "\n\n".join(f"[{i}]{head}\n{text}" for i, (head, text) in enumerate(zip(heads, passages), start=1))


def task_text(answer: dict) -> str:
    """One answer as a grader sees it; nothing says where it comes from."""
    return (f"Question: {answer['question']}\n\n<passages>\n"
            f"{_numbered(answer['passages'], answer.get('sources', ()))}\n</passages>\n\n"
            f"<answer>\n{answer['answer']}\n</answer>")


def rubric() -> str:
    prompt = load_prompt("judge")
    text = prompt.render(question="(the question of the task)", passages="(the passages of the task)",
                         answer="(the answer of the task)")
    return f"{prompt.system}\n\n{text}"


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
    cited = [c.get("citation") for c in data["claims"]]
    if any(c not in ("right", "wrong", None) for c in cited):
        raise bad('the citation of a claim is "right", "wrong" or null')
    return Judgement(sum(supported), len(supported), data["relevance"],
                     str(data.get("comment", "")), version, judge_model, _today(), cited.count("wrong"))


def agreement(first: Sequence[tuple[bool, str]], judge: Sequence[Judgement]) -> str:
    """"x of n" answers where both agree on (every claim supported?, relevance)."""
    same = sum((supported, relevance) == (j.all_supported, j.relevance)
               for (supported, relevance), j in zip(first, judge, strict=True))
    return f"{same} of {len(first)}"


# ---- grading a run ----


def to_judge(folder: Path, run_id: str) -> list[dict]:
    """The written answers of a run: {id, question, answer, passages, sources}. Answers from the numbers
    lane, refusals, and answers that only repeat passages have nothing for a judge to grade."""
    path = folder / "runs" / run_id / "questions.jsonl"
    if not path.exists():
        raise ValueError(f"there is no saved run {run_id} in {folder / 'runs'}")
    records = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        records[record["id"]] = record
    return [{"id": r["id"], **r["judge_input"]} for r in records.values() if r.get("judge_input")]


def _work(folder: Path, run_id: str) -> tuple[Path, list[dict]]:
    """(the file for the grades, the answers to grade) of a finished run"""
    if not (folder / "runs" / run_id / "row.json").exists():
        raise ValueError(f"run {run_id} is not finished; resume it first")
    if not (answers := to_judge(folder, run_id)):
        raise ValueError(f"run {run_id} has no written answers to judge")
    return folder / "runs" / run_id / "judgements.jsonl", answers


def judge_run(judge: LLM, folder: Path, run_id: str) -> ResultRow:
    """Grade a finished full run and add its row again, now with the judge's scores. Those of an
    untested judge go to `uncalibrated_scores`, which the report never shows as final."""
    path, answers = _work(folder, run_id)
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
    state = judge_state(folder, judge.name, rubric_version(judge.name))
    plain = {k: v for k, v in row.scores.items() if k not in scores}
    unusable = len(answers) - len(judgements)
    note = f"judge {judge.name}: {state.explanation}" + (
        f"; {unusable} answers could not be judged" if unusable else "")
    if wrong := sum(j.citations_wrong > 0 for j in judgements):
        note += f"; {wrong} answers cite a passage that does not state the claim"
    if itself := self_agreement(path, judge.name):
        note += f"; it agreed with itself on {itself} repeated tasks"
    kept = [n for n in row.notes.split(" | ") if n and not n.startswith("judge ")]
    row = replace(row, notes=" | ".join([*kept, note]), judge_agreement=state.right,
                  judge=judge.name, judge_state=state.word,
                  scores=plain | (scores if state.tested else {}),
                  uncalibrated_scores={} if state.tested else scores)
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
                judge_answer(judge, answer["question"], answer["passages"], answer["answer"],
                             answer.get("sources", ())))
        except ModelBadReply as error:
            line["error"] = str(error)
        _save(path, line)


def _save(path: Path, line: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(line, ensure_ascii=False) + "\n")


# ---- the agent as judge: tasks out, grades in (ADR-0031) ----


def prepare_tasks(folder: Path, run_id: str, *,
                  repeat_share: float = REPEAT_SHARE, dice: random.Random | None = None) -> Handover:
    """Blind tasks: shuffled, under random ids, with nothing that says which run, configuration
    or model an answer comes from. A share of them comes a second time, in another part."""
    if not 0 <= repeat_share <= 1:
        raise ValueError("the share of repeated tasks must be between 0 and 1")
    _, answers = _work(folder, run_id)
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
            stretch.append(Task(task_id, task_text(answer)))
        stretches.append(stretch)
    if len(tasks) != len(order) + len(twice):
        raise ValueError("two tasks drew the same id; run the command again")
    return Handover("judge_agent", rubric(), handover.split(stretches),
                    {"kind": "judge", "version": rubric_version("claude-code:any"), "run_id": run_id,
                     "tasks": tasks})


def take_judgements(folder: Path, handover_id: str, judge_name: str) -> TakenIn:
    """Checks an agent's replies like those of an LLM and saves the good ones where --run looks
    for them. Repeating it adds only what is new."""
    handover.check_agent(judge_name)
    key = handover.read_key(folder / "runs", handover_id, "judge")
    version = rubric_version(judge_name)
    handover.check_version(key, version)
    path, answers = _work(folder, key["run_id"])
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
    relevance). None: no task was repeated."""
    saved, version = _saved_judgements(path), rubric_version(judge_name)
    pairs = [(first, Judgement(**line["repeat"])) for line in _lines(path)
             if line.get("repeat") and line["key"][2:] == [judge_name, version]
             and (first := saved.get(tuple(line["key"])))]
    if not pairs:
        return None
    return agreement([(a.all_supported, a.relevance) for a, _ in pairs], [b for _, b in pairs])


def _saved_agent(path: Path, run_id: str) -> str:
    """The agent whose grades are saved, so that a person need not type its name again."""
    names = {line["key"][2] for line in _lines(path) if handover.is_agent(line["key"][2])}
    if len(names) == 1:
        return names.pop()
    if names:
        raise ValueError(f"several graders are saved ({', '.join(sorted(names))}); choose one with"
                         " JUDGE=<name>")
    raise ValueError(f"no grades are saved yet. Write the tasks with `make judge-tasks RUN={run_id}`, give them"
                     " to a Claude Code agent, and take its replies in with `make judge-take`"
                     " (docs/runbook.md, section 6)")


def _main_tasks(args, folder: Path) -> int:
    work = prepare_tasks(folder, args.run, repeat_share=args.repeat)
    print(f"{work.count} tasks in {len(work.parts)} files, repeated ones included.")
    if args.dry_run:
        return 0
    saved = work.save(folder / "runs")
    print("Give each file to a fresh Claude Code agent as its whole brief:")
    print("\n".join(f"  {path}" for path in saved.files))
    print(f"Then: make judge-take HANDOVER={saved.id} JUDGE=claude-code:<model id>")
    return 0


def _main_take(args, folder: Path) -> int:
    if not args.judge:
        raise ValueError("name the grader: --judge claude-code:<model id>")
    taken = take_judgements(folder, args.take, args.judge)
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
    job.add_argument("--take", metavar="HANDOVER", help="check and save the replies of an agent")
    parser.add_argument("--write-tasks", action="store_true",
                        help="with --run: write blind tasks for an agent")
    parser.add_argument("--repeat", type=float, default=REPEAT_SHARE, metavar="SHARE",
                        help="share of the tasks given twice (default 0.1)")
    parser.add_argument("--judge", help="claude-code:<model id>, or gemini to call that LLM")
    parser.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS, help="gemini only")
    parser.add_argument("--dry-run", action="store_true", help="only say how much work there is")
    args = parser.parse_args(argv)
    settings = load_settings()
    folder = settings.eval_dir
    try:
        if args.take:
            return _main_take(args, folder)
        if args.write_tasks:
            return _main_tasks(args, folder)
        path, answers = _work(folder, args.run)
        if args.judge == "gemini":
            if (real := build_models(settings).judge) is None:
                print("Gemini is not configured: set GEMINI_API_KEY.")
                return 2
            print(f"{len(answers)} answers; {len(_ungraded(path, real.name, answers))} calls to"
                  f" {real.name} needed; at most {args.max_calls} in this run.", flush=True)
            judge = CappedLLM(real, args.max_calls)
        else:
            name = handover.check_agent(args.judge or _saved_agent(path, args.run))
            missing = len(_ungraded(path, name, answers))
            print(f"{len(answers)} answers; {missing} without a grade from {name}.")
            if missing and not args.dry_run:
                print("Complete them first: `make judge-take` lists what is missing.")
                return 3
            judge = SavedGrades(name)
        if args.dry_run:
            return 0
        try:
            row = judge_run(judge, folder, args.run)
            for name, s in (row.scores | row.uncalibrated_scores).items():
                if name in ("faithfulness", "relevance"):
                    print(f"{name}: {s.value:.2f} (n={s.n}), judge {row.judge_state}")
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
