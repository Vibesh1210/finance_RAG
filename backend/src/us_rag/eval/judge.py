"""The LLM judge and its calibration (R1_lld.md §14). Owner: engineer H.

The judge grades answers that a finished `full` run has saved. It is a separate command,
because the judge's free quota is a few dozen calls a day:

    python -m us_rag.eval.judge --make-sheet RUN_ID      about 20 answers for the owner to grade
    python -m us_rag.eval.judge --calibrate              the judge grades the same answers
    python -m us_rag.eval.judge --run RUN_ID             grade all written answers of a run

Each prints how many calls it will make, stops cleanly at --max-calls or when the quota is
used up, and continues where it stopped when started again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import yaml

from us_rag.eval.question_sets import golden_folder
from us_rag.eval.results import (
    ResultRow,
    Score,
    append_row,
    read_rows,
    row_from_json,
    row_to_json,
)
from us_rag.models.base import LLM, Health, LLMReply, ModelBadReply, ModelQuotaExceeded
from us_rag.prompts import load_prompt

RELEVANCE = {"yes": 1.0, "partly": 0.5, "no": 0.0}
GRADED_FILE = "graded_answers_v0.yaml"
CALIBRATION_FILE = "judge_calibration.jsonl"  # in the results folder, committed
MIN_GRADED = 10     # "1 of 1" is no calibration; HLD §12.4 asks for about 20
SHEET_SIZE = 20
JUDGE_MAX_TOKENS = 4096
DEFAULT_MAX_CALLS = 20


@dataclass(frozen=True)
class Judgement:
    claims_supported: int
    claims_total: int
    relevance: str  # yes | partly | no
    comment: str
    prompt_version: str
    judge_model: str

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


def judge_answer(judge: LLM, question: str, passages: Sequence[str], answer: str) -> Judgement:
    """Prompt "judge", json_mode. Never called for numbers-lane answers. A reply that is not
    valid JSON raises ModelBadReply; ModelQuotaExceeded passes through, and the caller then
    saves its progress and stops so the run can resume later."""
    prompt = load_prompt("judge")
    numbered = "\n\n".join(f"[{i}]\n{text}" for i, text in enumerate(passages, start=1))
    reply = judge.complete(prompt.render(question=question, passages=numbered, answer=answer),
                           system=prompt.system or None, json_mode=True,
                           max_tokens=JUDGE_MAX_TOKENS)

    def bad(cause: str) -> ModelBadReply:
        return ModelBadReply(judge.name, "judge", cause)

    try:
        data = json.loads(reply.text)
    except (ValueError, RecursionError):  # RecursionError: nested too deeply
        raise bad(f"the reply is not valid JSON (finish reason: {reply.finish_reason})") from None
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        raise bad("the reply has no list of claims")
    if data.get("relevance") not in RELEVANCE:
        raise bad(f"relevance is {data.get('relevance')!r}, not yes, partly or no")
    supported = [c.get("supported") if isinstance(c, dict) else None for c in data["claims"]]
    if not supported or any(not isinstance(s, bool) for s in supported):
        raise bad("every claim needs supported: true or false, and there must be at least one")
    return Judgement(sum(supported), len(supported), data["relevance"],
                     str(data.get("comment", "")), prompt.version, reply.model)


def agreement(human: Sequence[tuple[bool, str]], judge: Sequence[Judgement]) -> str:
    """"x of n" answers where both agree on (every claim supported?, relevance). The human
    grades come from golden/graded_answers_v0.yaml, written before seeing the judge's."""
    same = sum((supported, relevance) == (j.all_supported, j.relevance)
               for (supported, relevance), j in zip(human, judge, strict=True))
    return f"{same} of {len(human)}"


# ---- calibration ----


@dataclass(frozen=True)
class Calibration:
    agreement: str | None  # None: not calibrated, and `explanation` says why
    explanation: str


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
                                 " answers yet (--calibrate)")
    human = [(e["all_claims_supported"], e["relevance"]) for e in graded]
    too_kind = sum(j.all_supported and not h[0] for h, j in zip(human, judgements))
    too_strict = sum(h[0] and not j.all_supported for h, j in zip(human, judgements))
    return Calibration(agreement(human, judgements),
                       f"the judge passed {too_kind} answers the owner found unsupported, and"
                       f" failed {too_strict} the owner found supported")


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


def judge_run(judge: LLM, folder: Path, golden: Path, run_id: str) -> ResultRow:
    """Grade a finished full run and add its row again, now with the judge's scores. Without a
    calibration they go to `uncalibrated_scores`, which the report never shows as final."""
    row_file = folder / "runs" / run_id / "row.json"
    if not row_file.exists():
        raise ValueError(f"run {run_id} is not finished; resume it first")
    row = row_from_json(row_file.read_text(encoding="utf-8"))
    answers = to_judge(folder, run_id)
    if not answers:
        raise ValueError(f"run {run_id} has no written answers to judge")
    path = folder / "runs" / run_id / "judgements.jsonl"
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
            load_prompt("judge").version)


def _saved_judgements(path: Path) -> dict[tuple, Judgement]:
    if not path.exists():
        return {}
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {tuple(x["key"]): Judgement(**x["judgement"]) for x in lines if x.get("judgement")}


def _ungraded(path: Path, judge_model: str, answers: Sequence[dict]) -> list[dict]:
    saved = _saved_judgements(path)
    return [a for a in answers if _key(judge_model, a) not in saved]


def _judge_all(judge: LLM, path: Path, answers: Sequence[dict]) -> None:
    """Saves each judgement at once. An unusable reply is recorded and the work goes on; every
    other model error (quota, cap, no connection) passes to the caller."""
    path.parent.mkdir(parents=True, exist_ok=True)
    for answer in answers:
        line: dict = {"key": _key(judge.name, answer)}
        try:
            line["judgement"] = asdict(
                judge_answer(judge, answer["question"], answer["passages"], answer["answer"]))
        except ModelBadReply as error:
            line["error"] = str(error)
        with path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(line, ensure_ascii=False) + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    from us_rag.models.base import ModelError
    from us_rag.models.factory import build_models
    from us_rag.settings import load_settings

    parser = argparse.ArgumentParser(description="Grade written answers with the judge")
    job = parser.add_mutually_exclusive_group(required=True)
    job.add_argument("--run", metavar="RUN_ID", help="grade the answers of a finished full run")
    job.add_argument("--calibrate", action="store_true", help="grade the hand-graded answers")
    job.add_argument("--make-sheet", metavar="RUN_ID", help="write answers for the owner to grade")
    parser.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS)
    parser.add_argument("--dry-run", action="store_true", help="only say how many calls it needs")
    args = parser.parse_args(argv)
    settings, golden = load_settings(), golden_folder()
    folder = settings.eval_dir
    try:
        if args.make_sheet:
            print(f"written: {write_sheet(folder, golden, args.make_sheet)}")
            return 0
        real = build_models(settings).judge
        if real is None:
            print("The judge is not configured: set GEMINI_API_KEY.")
            return 2
        if args.calibrate:
            path, answers = folder / CALIBRATION_FILE, read_graded(golden)[0]
        else:
            path = folder / "runs" / args.run / "judgements.jsonl"
            answers = to_judge(folder, args.run)
        needed = len(_ungraded(path, real.name, answers))
        print(f"{len(answers)} answers; {needed} calls to {real.name} needed; at most"
              f" {args.max_calls} in this run.", flush=True)
        if args.dry_run:
            return 0
        judge = CappedLLM(real, args.max_calls)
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
            print(f"Stopped after {judge.calls} calls: {error}\nEverything so far is saved; run the"
                  " same command again to continue.")
            return 3
    except ValueError as error:
        print(f"Error: {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
