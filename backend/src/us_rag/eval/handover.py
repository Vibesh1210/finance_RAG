"""Handing work to a Claude Code agent, and taking it back, by files (ADR-0031).

An agent is not an address that a program can call. So the program writes tasks, a person lets
an agent work on them, and the program checks the replies and takes them in:

    runs/handover/<id>/part_1.md        the whole brief and some tasks; one fresh agent reads it
    runs/handover/<id>/replies_1.jsonl  written by that agent, one JSON object per line
    runs/handover_keys/<id>.json        what each task id stands for; the agent never sees it

The judge (eval/judge.py) and the question writer (eval/generate_questions.py) both use it.
"""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from us_rag.models.base import ModelBadReply
from us_rag.prompts import load_prompt

PART_CHARS = 60_000  # tasks in one file: about 15,000 tokens, so an agent can read it in one go
_AGENT = re.compile(r"claude-code:[\w.\-\[\]]+")


@dataclass(frozen=True)
class Task:
    id: str
    text: str


@dataclass(frozen=True)
class Saved:
    id: str
    files: list[Path]


@dataclass(frozen=True)
class Handover:
    brief: str               # the prompt that tells the agent what to do
    instructions: str        # the rubric or the rules, in the words an LLM would get
    parts: list[list[Task]]  # one file each
    key: dict                # {"kind", "version", "tasks": {task id: ...}, ...}

    @property
    def count(self) -> int:
        return sum(map(len, self.parts))

    def save(self, runs: Path) -> Saved:
        handover_id = secrets.token_hex(4)
        folder = (runs / "handover" / handover_id).resolve()
        folder.mkdir(parents=True)
        (runs / "handover_keys").mkdir(exist_ok=True)
        part_of = {t.id: n for n, part in enumerate(self.parts, start=1) for t in part}
        _key_file(runs, handover_id).write_text(
            json.dumps(self.key | {"parts": part_of}, ensure_ascii=False, indent=1), encoding="utf-8")
        prompt, files = load_prompt(self.brief), []
        for n, part in enumerate(self.parts, start=1):
            tasks = "\n\n".join(f"===== TASK {t.id} =====\n{t.text}" for t in part)
            text = prompt.render(instructions=self.instructions, count=len(part), tasks=tasks,
                                 replies=folder / f"replies_{n}.jsonl")
            files.append(folder / f"part_{n}.md")
            files[-1].write_text(f"{prompt.system}\n\n{text}\n", encoding="utf-8")
        return Saved(handover_id, files)


@dataclass(frozen=True)
class TakenIn:
    new: int
    already: int
    problems: dict[str, str]  # task id, or a place in a file -> why nothing was taken in
    self_agreement: str | None = None                     # judge: "3 of 3" repeated tasks
    filtered: dict[str, int] = field(default_factory=dict)  # questions: reason -> how many


def is_agent(name: str) -> bool:
    return _AGENT.fullmatch(name) is not None


def check_agent(name: str) -> str:
    if not is_agent(name):
        raise ValueError(f"{name!r} does not name an agent; write claude-code:<model id>, for"
                         " example claude-code:claude-opus-5-6")
    return name


def split(stretches: Sequence[Sequence[Task]]) -> list[list[Task]]:
    """Parts of at most PART_CHARS; a longer task has a part of its own. Two stretches never
    share a part, so an agent that sees one part never sees both copies of a repeated task."""
    parts = []
    for stretch in stretches:
        part: list[Task] = []
        for task in stretch:
            if part and sum(len(t.text) for t in part) + len(task.text) > PART_CHARS:
                parts.append(part)
                part = []
            part.append(task)
        if part:
            parts.append(part)
    return parts


def _key_file(runs: Path, handover_id: str) -> Path:
    return runs / "handover_keys" / f"{handover_id}.json"


def read_key(runs: Path, handover_id: str, kind: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{8}", handover_id) or not _key_file(runs, handover_id).exists():
        raise ValueError(f"there is no handover {handover_id!r} in {runs / 'handover'}")
    key = json.loads(_key_file(runs, handover_id).read_text(encoding="utf-8"))
    if key["kind"] != kind:
        raise ValueError(f"handover {handover_id} holds {key['kind']} tasks, not {kind} tasks")
    return key


def check_version(key: dict, now: str) -> None:
    if key["version"] != now:
        raise ValueError(f"the tasks were written with {key['version']}, and the instructions are now"
                         f" {now}; write the tasks again")


def check_one_agent(lines: Sequence[dict], handover_id: str, name: str, who: Callable[[dict], str]) -> None:
    """The replies of one handover are one agent's work: a second name for them is a mistake."""
    others = {who(line) for line in lines if line.get("handover") == handover_id} - {name}
    if others:
        raise ValueError(f"handover {handover_id} was already taken in as {', '.join(sorted(others))}")


def read_replies[T](runs: Path, handover_id: str, key: dict,
                    parse: Callable[[str, dict], T]) -> tuple[dict[str, T], dict[str, str]]:
    """(task id -> usable reply, task id or place -> problem). `parse` raises ModelBadReply. A
    good line may follow a bad one for the same task; two different good ones are refused."""
    good: dict[str, T] = {}
    problems: dict[str, str] = {}
    unclear: set[str] = set()
    for path in sorted((runs / "handover" / handover_id).glob("replies_*.jsonl")):
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if not line.strip():
                continue
            try:
                reply = json.loads(line)
            except (ValueError, RecursionError):
                reply = None
            if not isinstance(reply, dict):
                problems[f"{path.name}, line {number}"] = "not JSON, or not one object on one line"
                continue
            task = str(reply.pop("id", None))
            if task not in key["tasks"]:
                problems[task] = f"{path.name}, line {number}: not the id of a task"
                continue
            try:
                parsed = parse(task, reply)
            except ModelBadReply as error:
                problems[task] = error.cause
                continue
            if good.setdefault(task, parsed) != parsed:
                unclear.add(task)
    for task in unclear:
        del good[task]
        problems[task] = "two different replies; keep one of them"
    for task, part in key["parts"].items():
        if task in good:
            problems.pop(task, None)
        else:
            problems.setdefault(task, f"no reply yet (part_{part}.md)")
    return good, problems
