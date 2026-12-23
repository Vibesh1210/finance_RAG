"""The results table: one JSON line per (configuration, question set) run (R1_lld.md §14).

The table is committed, at evaluation_results/results.jsonl. Everything else about a run
(per-question scores, traces) goes to evaluation_results/runs/<run_id>/, which git ignores.
The row format and these two functions are complete.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

SCORES = (
    # search, from code; `n` counts questions with an answer key of that kind
    "recall_at_10", "mrr", "ndcg_at_10", "answer_hit_at_5", "answer_hit_at_10",
    "answers_in_no_chunk",  # quotes that no single chunk of the set contains ("split answers")
    "lookahead_leaks",      # must be 0
    # answers, from code
    "exact_match", "refusal_correct", "clarify_correct", "router_accuracy", "rejection_rate",
    "agent_steps_mean",
    # answers, from the judge; only once it has been calibrated
    "faithfulness", "relevance",
)


@dataclass(frozen=True)
class Score:
    value: float
    n: int  # how many questions it is computed from; always printed next to the value


@dataclass(frozen=True)
class ResultRow:
    run_id: str               # <UTC time as 20261224T093000Z>_<configuration>_<question set>
    configuration: str
    compared_with: str | None  # the configuration's parent (based_on)
    question_set: str
    question_set_sha256: str
    mode: str                 # search_only | full
    code_version: str
    models: dict              # role -> model name, as in the trace
    embedder_identity: str
    scores: dict[str, Score] = field(default_factory=dict)
    # question by question against the parent on the same set: {"better": 4, "worse": 1, "same": 21}
    versus_parent: dict[str, int] | None = None
    latency_ms: dict[str, dict[str, float]] = field(default_factory=dict)  # stage -> p50, p95
    tokens: dict[str, int] = field(default_factory=dict)  # prompt, completion
    cost_usd_estimate: float | None = None
    judge_agreement: str | None = None  # "17 of 20"; None: judge scores must be absent
    notes: str = ""

    def __post_init__(self) -> None:
        if unknown := set(self.scores) - set(SCORES):
            raise ValueError(f"unknown score names: {sorted(unknown)}")
        if {"faithfulness", "relevance"} & set(self.scores) and self.judge_agreement is None:
            raise ValueError("judge scores need judge_agreement: calibrate the judge first")


def append_row(folder: Path, row: ResultRow) -> Path:
    path = Path(folder) / "results.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(asdict(row), ensure_ascii=False) + "\n")
    return path


def read_rows(folder: Path) -> list[ResultRow]:
    path = Path(folder) / "results.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return [ResultRow(**(r | {"scores": {k: Score(**s) for k, s in r["scores"].items()}}))
            for r in rows]
