"""The check by a second agent (ADR-0032): one agent wrote a claim, another reads it beside the
passage of the filing and answers `agrees`, `disagrees` or `cannot tell`.

The work goes out and comes back by files (eval/handover.py). This module knows nothing about
what is checked; two programs use it:

    eval/check_keys.py      the answer keys of a question set
    eval/check_records.py   figures that a gate used to leave to a person

A verdict belongs to one exact text. It is saved in runs/second_agent/<subject>.jsonl with a
fingerprint of the task and of the brief, so after a repair only the changed claims are asked
again, and a claim that was refused is never simply asked a second time.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from us_rag.eval import handover
from us_rag.eval.handover import Handover, Task
from us_rag.eval.key_state import today
from us_rag.models.base import ModelBadReply
from us_rag.prompts import load_prompt

BRIEF = "check_key_agent"
KIND = "check"
VERDICTS = ("agrees", "disagrees", "cannot tell")


@dataclass(frozen=True)
class Item:
    id: str
    text: str  # the claim and the passage: all that the agent sees


@dataclass(frozen=True)
class Verdict:
    verdict: str
    reason: str = ""


@dataclass(frozen=True)
class Taken:
    new: int
    already: int
    problems: dict[str, str]
    checker: str
    writer: str
    key: dict                          # of the handover; holds what the caller put into `extra`
    verdicts: dict[str, dict | None]   # every claim of the subject -> its saved line, or None

    @property
    def open(self) -> list[str]:
        return [i for i, line in self.verdicts.items() if line is None]

    @property
    def refused(self) -> dict[str, str]:
        return {i: f"{line['verdict']}: {line['reason']}" for i, line in self.verdicts.items()
                if line and line["verdict"] != "agrees"}

    def names(self, role: str) -> str:
        return ", ".join(sorted({line[role] for line in self.verdicts.values() if line}))


def version() -> str:
    return load_prompt(BRIEF).version


def fingerprint(item: Item) -> str:
    return hashlib.sha256(f"{version()}\n{item.text}".encode()).hexdigest()[:16]


def saved_verdicts(runs: Path, subject: str) -> dict[tuple[str, str], dict]:
    path = _file(runs, subject)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return {(x["id"], x["fingerprint"]): x for x in map(json.loads, filter(None, lines))}


def prepare(runs: Path, subject: str, what: str, items: Sequence[Item], extra: dict) -> Handover:
    """Tasks for every claim that has no verdict yet. `extra` comes back with the replies."""
    done = saved_verdicts(runs, subject)
    prints = {item.id: fingerprint(item) for item in items}
    waiting = [item for item in items if (item.id, prints[item.id]) not in done]
    if not waiting:
        raise ValueError(f"{subject}: nothing left to check; every claim has a verdict")
    tasks = [Task(item.id, item.text) for item in waiting]
    return Handover(BRIEF, what, handover.split([tasks]), extra | {
        "kind": KIND, "version": version(), "subject": subject, "all": prints,
        "tasks": {t.id: {"fingerprint": prints[t.id]} for t in tasks}})


def read_task(runs: Path, handover_id: str) -> dict:
    return handover.read_key(runs, handover_id, KIND)


def parse_verdict(checker: str, reply: dict) -> Verdict:
    verdict, reason = reply.get("verdict"), str(reply.get("reason") or "").strip()
    if verdict not in VERDICTS:
        raise ModelBadReply(checker, "check", f"verdict is {verdict!r}, not one of {', '.join(VERDICTS)}")
    if verdict != "agrees" and not reason:
        raise ModelBadReply(checker, "check", f"{verdict!r} needs a reason")
    return Verdict(verdict, reason)


def take(runs: Path, handover_id: str, checker: str, writer: str | None) -> Taken:
    """Checks the replies and saves the good ones. Repeating it adds only what is new. The writer
    has to be named, unless the claims themselves say who wrote them."""
    handover.check_agent(checker)
    key = read_task(runs, handover_id)
    known = key.get("writer")
    if known and writer and known != writer:
        raise ValueError(f"these claims were written by {known}, not by {writer}")
    if not known:
        if not writer:
            raise ValueError("name who wrote the claims: WRITER=claude-code:<model id>, or"
                             " WRITER=claude-code:unknown if nobody recorded it")
        handover.check_agent(writer)
    writer = known or writer
    if checker == writer:
        raise ValueError(f"{writer} wrote these claims; another agent has to check them")
    handover.check_version(key, version())
    done = saved_verdicts(runs, key["subject"])
    handover.check_one_agent(list(done.values()), handover_id, checker, lambda line: line["by"])
    good, problems = handover.read_replies(runs, handover_id, key,
                                           lambda _, reply: parse_verdict(checker, reply))
    new, path = 0, _file(runs, key["subject"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        for claim, verdict in good.items():
            place = (claim, key["tasks"][claim]["fingerprint"])
            if place in done:
                continue
            done[place] = {"id": claim, "fingerprint": place[1], **asdict(verdict), "by": checker,
                           "writer": writer, "on": today(), "handover": handover_id}
            out.write(json.dumps(done[place], ensure_ascii=False) + "\n")
            new += 1
    return Taken(new, len(good) - new, problems, checker, writer, key,
                 {claim: done.get((claim, mark)) for claim, mark in key["all"].items()})


def _file(runs: Path, subject: str) -> Path:
    return runs / "second_agent" / f"{subject}.jsonl"


# ---- the words that both programs print ----


def print_files(saved: handover.Saved, how: str) -> None:
    print(how)
    print("\n".join(f"  {path}" for path in saved.files))


def print_saved(saved: handover.Saved, take_command: str) -> None:
    print_files(saved, "Give each file to a fresh Claude Code agent as its whole brief. It must not be the"
                       " model that wrote the claims:")
    print(f"Then: {take_command}")


def print_taken(taken: Taken) -> int:
    """0: every claim agreed; 1: some were refused; 3: replies are missing or unusable."""
    print(f"{taken.new} verdicts taken in, {taken.already} were there already.")
    for place, why in taken.problems.items():
        print(f"  not taken in: {place}: {why}")
    for claim, why in taken.refused.items():
        print(f"  {claim} {why}")
    if taken.open:
        print(f"{len(taken.open)} of {len(taken.verdicts)} claims have no verdict yet. Let the agent complete or"
              " correct the replies, then run the same command again.")
        return 3
    return 1 if taken.refused else 0
