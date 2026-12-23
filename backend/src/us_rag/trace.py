"""Tracing (HLD §8.10, §13): the complete record of one question, one JSON line in a file.

The rule: any evaluation failure must be explainable from its trace alone. Chunks appear as
IDs with their filing and section, because the text is in the database. R1_lld.md §8 lists
every field. API keys and passwords must never be put into a trace.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from us_rag.env import repo_root
from us_rag.models.base import LLMReply

TRACE_VERSION = 1


@lru_cache(maxsize=1)
def code_version() -> str:
    """CODE_VERSION if set (a container has no git), otherwise the current git commit."""
    if version := os.environ.get("CODE_VERSION"):
        return version
    try:
        done = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=repo_root(),
                              capture_output=True, text=True, timeout=5)
        return done.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


@dataclass
class StageRecord:
    """Filled in by the pipeline while a stage runs."""

    stage: str
    version: str
    attempt: int = 1
    ms: float = 0.0
    input: dict = field(default_factory=dict)
    output: dict = field(default_factory=dict)
    error: str | None = None


@dataclass
class Trace:
    question: str
    as_of: date | datetime
    configuration: dict = field(default_factory=dict)
    models: dict = field(default_factory=dict)
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    trace_version: int = TRACE_VERSION
    code_version: str = field(default_factory=code_version)
    chunk_set: dict | None = None      # name, table_name, embedder_identity
    routing: dict | None = None        # route, confidence, reason, tickers, version
    stages: list[StageRecord] = field(default_factory=list)
    numbers: list[dict] = field(default_factory=list)      # one per value looked up
    llm_calls: list[dict] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)       # one per attempt
    agent_steps: list[dict] = field(default_factory=list)
    fallbacks: list[str] = field(default_factory=list)
    outcome: dict | None = None        # status, route, text, citations, reason
    total_ms: float = 0.0
    _clock: float = field(default_factory=time.perf_counter, repr=False)

    @contextmanager
    def stage(self, stage: str, version: str, *, attempt: int = 1):
        """`with trace.stage("search", "all_words") as record:` times the block and keeps
        `record.input` / `record.output`. An exception is recorded and passed on."""
        record = StageRecord(stage, version, attempt)
        self.stages.append(record)
        start = time.perf_counter()
        try:
            yield record
        except Exception as exc:
            record.error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            record.ms = round((time.perf_counter() - start) * 1000, 1)

    def llm_call(self, purpose: str, prompt_version: str, reply: LLMReply) -> None:
        self.llm_calls.append({
            "purpose": purpose, "prompt_version": prompt_version, "model": reply.model,
            "prompt_tokens": reply.prompt_tokens, "completion_tokens": reply.completion_tokens,
            "ms": round(reply.latency_ms, 1), "finish_reason": reply.finish_reason,
            "reply": reply.text,
        })

    def finish(self, *, status: str, route: str, text: str, citations: list[str],
               reason: str | None) -> None:
        self.outcome = {"status": status, "route": route, "text": text,
                        "citations": list(citations), "reason": reason}
        self.total_ms = round((time.perf_counter() - self._clock) * 1000, 1)

    def as_dict(self) -> dict:
        fields = {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
        return json.loads(json.dumps(fields, default=_plain, ensure_ascii=False))


def _plain(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)  # exact; a float would lose digits
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, (set, tuple, frozenset)):
        return list(value)
    return str(value)


class TraceWriter:
    """Appends each trace as one line to `<folder>/<UTC date>.jsonl`, or to `file` if given
    (an evaluation run keeps its own file). Safe to share between threads."""

    def __init__(self, folder: Path, *, file: Path | None = None):
        self._folder, self._file = Path(folder), file
        self._lock = threading.Lock()

    def write(self, trace: Trace) -> Path:
        path = self._file or self._folder / f"{trace.started_at.date().isoformat()}.jsonl"
        line = json.dumps(trace.as_dict(), ensure_ascii=False) + "\n"
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as out:
                out.write(line)
        return path


class NullTraceWriter:
    """Writes nothing. For tests; the trace is still returned with the answer."""

    def write(self, trace: Trace) -> None:
        return None
