"""The results table: one JSON line per (configuration, question set) run (R1_lld.md §14).

The table is committed, at evaluation_results/results.jsonl. Everything else about a run
(per-question scores, traces) goes to evaluation_results/runs/<run_id>/, which git ignores.

Lines are only ever added. A later line with the same run_id replaces the earlier one when
the table is read (the judge adds its scores to a finished run this way).

`render_report` turns the table into the page the owner reads (evaluation_results/report.md).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from us_rag.eval.halves import whole_set
from us_rag.eval.key_state import KeyState
from us_rag.eval.scoring import SIGNIFICANT, Comparison

SCORES = (
    # search, from code; `n` counts questions with an answer key of that kind
    "recall_at_10", "mrr", "ndcg_at_10", "answer_hit_at_5", "answer_hit_at_10",
    "answer_in_passages",   # share of the quotes inside the passages handed on for the answer
    "answers_in_no_chunk",  # HOW MANY quotes no single chunk contains ("split answers"); n: quotes
    "lookahead_leaks",      # HOW MANY chunks newer than the as-of date; must be 0
    # answers, from code
    "exact_match", "refusal_correct", "clarify_correct", "router_accuracy", "rejection_rate",
    "answered_when_expected",  # a system that refuses everything scores 0 here
    "agent_steps_mean",
    "entities_found",       # share of the expected companies that the answer names
    # answers, from the judge; only once it has passed its test (eval/planted.py)
    "faithfulness", "relevance",
)
JUDGE_SCORES = ("faithfulness", "relevance")


@dataclass(frozen=True)
class Score:
    value: float
    n: int  # how many questions it is computed from; always printed next to the value


@dataclass(frozen=True)
class ResultRow:
    # <UTC time>-<4 random digits>_<configuration>_<question set>, the first part as in
    # 20261224T093000.123456Z-3f9a. Older rows have only 20261224T093000Z there.
    run_id: str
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
    # "66 of 70": how many grades of the judge's test were right. None: judge scores must be absent
    judge_agreement: str | None = None
    notes: str = ""
    status: str = "complete"      # complete | not_run
    reason: str = ""              # why it did not run
    finished_at: str = ""         # UTC, ISO format
    questions: int = 0            # questions asked
    errors: int = 0               # of these, how many failed; they count as 0 in the scores
    answer_keys: str = "draft"    # draft | confirmed (all three checks of ADR-0032)
    compared_run_id: str | None = None
    # score -> {"better": [ids], "worse": [ids], "same": 21}; versus_parent is the main one
    comparisons: dict[str, dict] = field(default_factory=dict)
    by_group: dict[str, dict[str, Score]] = field(default_factory=dict)
    uncalibrated_scores: dict[str, Score] = field(default_factory=dict)  # of an untested judge
    # The two states at the time of the run. A report asks again (`provisional`), because a set
    # can pass its checks after the run, with its files unchanged.
    key_state: str = "draft"      # draft | source_checked | agent_checked | confirmed
    judge: str | None = None        # who graded: claude-code:<model id>, or the name of an LLM
    judge_state: str | None = None  # tested | untested; None: not graded

    def __post_init__(self) -> None:
        named = set(self.scores) | {s for g in self.by_group.values() for s in g}
        if unknown := named - set(SCORES):
            raise ValueError(f"unknown score names: {sorted(unknown)}")
        if set(JUDGE_SCORES) & named and self.judge_agreement is None:
            raise ValueError("judge scores need judge_agreement: test the judge first")
        if self.status not in ("complete", "not_run"):
            raise ValueError(f"unknown row status {self.status!r}")
        if self.status == "not_run" and (self.scores or not self.reason):
            raise ValueError("a row that did not run has a reason and no scores")


def append_row(folder: Path, row: ResultRow) -> Path:
    path = Path(folder) / "results.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(row_to_json(row) + "\n")
    return path


def read_rows(folder: Path) -> list[ResultRow]:
    path = Path(folder) / "results.jsonl"
    if not path.exists():
        return []
    return [row_from_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def row_to_json(row: ResultRow) -> str:
    return json.dumps(asdict(row), ensure_ascii=False)


def row_from_json(line: str) -> ResultRow:
    r = json.loads(line)
    for name in ("scores", "uncalibrated_scores"):
        r[name] = {k: Score(**s) for k, s in r.get(name, {}).items()}
    r["by_group"] = {g: {k: Score(**s) for k, s in scores.items()}
                     for g, scores in r.get("by_group", {}).items()}
    return ResultRow(**r)


def provisional(row: ResultRow, states: Mapping[str, KeyState]) -> bool:
    """A score is provisional exactly when its question set is not `confirmed`. What counts is the
    recorded state of the very content that was asked, whenever the checks were done."""
    return keys_now(row, states) != "confirmed"


def keys_now(row: ResultRow, states: Mapping[str, KeyState]) -> str:
    recorded = states.get(whole_set(row.question_set)[0])
    return recorded.state if recorded and recorded.sha256 == row.question_set_sha256 else "draft"


def newest_rows(rows: Sequence[ResultRow]) -> list[ResultRow]:
    """One row per configuration, question set and mode: the newest that ran, else the newest
    that did not. An older result is never shown as if it were the current one: the report
    says when a newer attempt failed."""
    by_run = {row.run_id: row for row in rows}
    chosen: dict[tuple, ResultRow] = {}
    for row in by_run.values():
        key = (row.question_set, row.mode, row.configuration)
        old = chosen.get(key)
        if old is None or (row.status == "complete", row.run_id) > (old.status == "complete", old.run_id):
            chosen[key] = row
    return list(chosen.values())


# ---- the report ----

_SET_TITLES = {
    "golden_text": "Hand-written questions about filing text (golden_text)",
    "golden_numbers": "Hand-written questions about exact numbers (golden_numbers)",
    "multi_step": "Hand-written multi-step questions (multi_step)",
    "generated": "Questions written by a model (generated)",
    "generated_tuning": "Questions written by a model, tuning half: settings are chosen here"
                        " (generated_tuning)",
    "generated_final": "Questions written by a model, final half: the numbers to quote"
                       " (generated_final)",
    "relationships": "Hand-written questions about suppliers and competitors (relationships)",
}
_NAMES = {
    "recall_at_10": "Recall@10", "mrr": "MRR", "ndcg_at_10": "nDCG@10",
    "answer_hit_at_5": "Answer in top 5", "answer_hit_at_10": "Answer in top 10",
    "answer_in_passages": "Answer in passages used", "answers_in_no_chunk": "Split answers",
    "lookahead_leaks": "Look-ahead leaks", "exact_match": "Exact number",
    "refusal_correct": "Refused when it should", "clarify_correct": "Asked when it should",
    "answered_when_expected": "Answered when it should", "router_accuracy": "Right lane",
    "rejection_rate": "Drafts rejected", "agent_steps_mean": "Agent steps (mean)",
    "entities_found": "Expected companies named",
    "faithfulness": "Faithfulness", "relevance": "Relevance", "as_expected": "Outcome as expected",
}
_KEYS = {"draft": "a draft", "source_checked": "checked by code only",
         "agent_checked": "checked by code and by a second agent, not yet spot-checked by a person"}
_COUNTS = ("answers_in_no_chunk", "lookahead_leaks")
_COLUMNS = {
    "search_only": ("recall_at_10", "mrr", "ndcg_at_10", "answer_hit_at_5", "answer_hit_at_10",
                    "answer_in_passages", "answers_in_no_chunk", "lookahead_leaks"),
    "full": ("exact_match", "answered_when_expected", "refusal_correct", "clarify_correct",
             "router_accuracy", "rejection_rate", "agent_steps_mean", "entities_found",
             "lookahead_leaks",
             "faithfulness", "relevance"),
}

_HOW_TO_READ = f"""\
- **(n=26)** after a score is the number of questions behind it. With 26 questions, one question
  moves a score by about 0.04.
- **Recall@10**: share of the right filing sections among the ten best sections found.
  **MRR**: 1 divided by the position of the first right section, averaged. **nDCG@10**: are the
  right sections near the top? **Answer in top 5 / top 10**: does one of the first 5 or 10 pieces
  of text contain the sentence that answers the question? This is stricter than recall.
  **Answer in passages used**: the same for the text handed on for writing the answer.
- **Split answers**: answer sentences that no single piece of text contains. **Look-ahead
  leaks**: pieces of text newer than the question's date. This must be 0.
- **Won / lost / tied** compares a row with the row it is based on, question by question. The
  difference counts as real only if an even split of the changed questions would look this uneven
  less than {SIGNIFICANT:.0%} of the time (a sign test; for example 6 won and 0 lost). Everything else
  is **within noise**. With many rows, about one in twenty can still pass by luck, so check
  a winner on another question set.
- **Answered when it should** says only that an answer was given, NOT that it is right. Exact
  numbers are checked by **Exact number**; written text only by the judge (faithfulness: the
  share of claims that a passage supports; relevance: yes 1, partly 0.5, no 0). **Outcome as
  expected**: answered, refused or asked back as it should, with the exact number if one is
  expected.
- A question that failed with an error counts as 0. The number of failures is shown.
- **PROVISIONAL**: the answer keys have not passed all three checks. An answer key is written by an
  AI agent. Code compares it with the filing, a second AI agent checks it, and a person spot-checks a
  random sample of about 25. The state of each set stands above its tables.
- **UNTESTED JUDGE**: an AI agent gave this grade, and it has not yet shown that it finds
  mistakes that were planted on purpose. Do not quote such a score."""


def render_report(rows: Sequence[ResultRow], *, now: datetime | None = None,
                  known_configurations: Sequence[str] = (),
                  current_sha: dict[str, str] | None = None, trial: bool = False,
                  key_states: Mapping[str, KeyState] | None = None) -> str:
    """The results as one Markdown page. Question sets are never merged into one table.
    `key_states`: golden/set_states.yaml; without it every score is provisional."""
    states = key_states or {}
    now = now or datetime.now(timezone.utc)
    lines = ["# Evaluation results", "", f"Written on {now:%d %B %Y, %H:%M} UTC by `make eval-report`."
             " Do not edit: it is replaced by every run.", ""]
    if trial:
        lines = ["# Trial run (not added to the results table)", ""]
    newest = newest_rows(rows)
    if not newest:
        return "\n".join([*lines, "No configuration has been evaluated yet.", ""])
    lines += ["## How to read this", "", _HOW_TO_READ, ""]
    order = list(_SET_TITLES)
    for question_set in sorted({r.question_set for r in newest},
                               key=lambda s: (order.index(s) if s in order else 99, s)):
        lines += [f"## {_SET_TITLES.get(question_set, question_set)}", ""]
        if whole_set(question_set)[0] == "generated":
            lines += ["A model wrote these questions while looking at the passage, so they reuse its"
                      " words and are easier to find. Use them to compare rows with each other,"
                      " not as a measure of real quality.", ""]
        for mode in ("search_only", "full"):
            group = [r for r in newest if (r.question_set, r.mode) == (question_set, mode)]
            if group:
                lines += _table(group, rows, mode, known_configurations, current_sha or {},
                                states)
    return "\n".join(lines).rstrip() + "\n"


def _table(group: list[ResultRow], every: Sequence[ResultRow], mode: str,
           known: Sequence[str], current_sha: dict[str, str], states: Mapping[str, KeyState]) -> list[str]:
    place = {name: i for i, name in enumerate(known)}
    group = sorted(group, key=lambda r: (place.get(r.configuration, len(place)), r.configuration))
    done = [r for r in group if r.status == "complete"]
    lines = [f"### {'Search only' if mode == 'search_only' else 'Whole answers'}", ""]
    if waiting := sorted({keys_now(r, states) for r in done if provisional(r, states)}):
        lines += [f"**PROVISIONAL: the answer keys are {_KEYS[waiting[0]]}.**", ""]
    elif done:
        lines += ["The answer keys were written and checked by AI agents, compared with the filings by"
                  " code, and spot-checked by a person.", ""]
    shown = [c for c in _COLUMNS[mode]
             if any(c in r.scores or c in r.uncalibrated_scores for r in done)]
    llm = any(sum(r.tokens.values()) for r in done)  # no LLM used in any row: two columns less
    titles = ["Configuration", "Questions", *(_NAMES[c] for c in shown), "Time per question",
              *(["Tokens in / out", "Cost (USD)"] if llm else []),
              "Compared with its parent", "Date (UTC)", "Code"]
    lines += ["| " + " | ".join(titles) + " |", "|" + "---|" * len(titles)]
    for r in group:
        if r.status == "not_run":
            cells = [r.configuration, f"**not run**: {_cell(r.reason)}",
                     *[""] * (len(titles) - 4), _date(r), r.code_version]
        else:
            cells = [r.configuration + (" (provisional)" if provisional(r, states) else ""),
                     f"{r.questions}" + (f" ({r.errors} failed)" if r.errors else ""),
                     *(_score(r, c) for c in shown), _time(r.latency_ms.get("total")),
                     *(_usage(r) if llm else []),
                     _headline(r), _date(r), r.code_version]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    if known and (absent := [c for c in known if c not in {r.configuration for r in group}]):
        lines += [f"Not tried yet on this set: {', '.join(absent)}.", ""]
    for r in done:
        lines += _details(r, every, current_sha)
    return lines


def _details(r: ResultRow, every: Sequence[ResultRow], current_sha: dict[str, str]) -> list[str]:
    lines = [f"**{r.configuration}** (run `{r.run_id}`)", ""]
    if r.comparisons:
        lines.append(f"- Against `{r.compared_with}` (run `{r.compared_run_id}`):")
        for name, c in r.comparisons.items():
            comparison = _comparison(c)
            changed = [f"won {', '.join(c['better'])}"] if c["better"] else []
            changed += [f"lost {', '.join(c['worse'])}"] if c["worse"] else []
            lines.append(f"  - {_NAMES.get(name, name)}: {_counts(comparison)}"
                         + (f" ({'; '.join(changed)})" if changed else ""))
    elif r.compared_with:
        lines.append(f"- Not compared: there is no finished `{r.compared_with}` row for the same"
                     " questions. Run it first, then this one again.")
    slow = sorted(((s, t) for s, t in r.latency_ms.items() if s != "total"),
                  key=lambda item: -item[1]["p50"])
    if slow:
        lines.append("- Slowest stages: " + "; ".join(f"{s} {_time(t)}" for s, t in slow[:3]))
    if len(r.by_group) > 1:
        for name in ("recall_at_10", "answer_hit_at_10", "exact_match"):
            parts = [f"{g} {s[name].value:.2f} (n={s[name].n})"
                     for g, s in sorted(r.by_group.items()) if name in s]
            if parts:
                lines.append(f"- {_NAMES[name]} by kind of question: " + "; ".join(parts))
    if set(JUDGE_SCORES) & set(r.scores):
        lines.append(f"- Judge {r.judge or ''}: tested. In a test with planted mistakes it gave the right grade to"
                     f" {r.judge_agreement} answers.")
    if r.uncalibrated_scores:
        lines.append(f"- Judge {r.judge or ''}: **UNTESTED**. It has not passed a test with planted mistakes,"
                     " so do not quote its scores.")
    if r.notes:
        lines.append(f"- Note: {r.notes}")
    if (sha := current_sha.get(r.question_set)) and sha != r.question_set_sha256:
        lines.append("- **The question files have changed since this run.** Run it again before"
                     " comparing it with newer rows.")
    later = [x for x in every if x.status == "not_run" and x.run_id > r.run_id
             and (x.configuration, x.question_set, x.mode)
             == (r.configuration, r.question_set, r.mode)]
    if later:
        lines.append(f"- A newer attempt on {_date(later[-1])} did not run: {later[-1].reason}")
    return [*lines, ""]


def _score(r: ResultRow, name: str) -> str:
    if name in r.uncalibrated_scores:
        s = r.uncalibrated_scores[name]
        return f"{s.value:.2f} (n={s.n}) UNTESTED JUDGE"
    if name not in r.scores:
        return "–"
    s = r.scores[name]
    if name == "lookahead_leaks":
        return f"{s.value:.0f} (n={s.n})" if s.value == 0 else f"**{s.value:.0f} LEAKS** (n={s.n})"
    if name in _COUNTS:
        return f"{s.value:.0f} of {s.n}"
    return f"{s.value:.2f} (n={s.n})"


def _comparison(c: dict) -> Comparison:
    return Comparison(tuple(c["better"]), tuple(c["worse"]), c["same"])


def _counts(c: Comparison) -> str:
    return f"{len(c.better)} won, {len(c.worse)} lost, {c.same} tied: {c.verdict}"


def _headline(r: ResultRow) -> str:
    if not r.comparisons:
        return "– (baseline)" if r.compared_with is None else "not compared"
    name = next(iter(r.comparisons))
    return f"{_NAMES.get(name, name)}: {_counts(_comparison(r.comparisons[name]))}"


def _usage(r: ResultRow) -> list[str]:
    return [f"{r.tokens.get('prompt', 0):,} / {r.tokens.get('completion', 0):,}",
            "not known" if r.cost_usd_estimate is None else f"{r.cost_usd_estimate:.4f}"]


def _time(t: dict[str, float] | None) -> str:
    return "–" if t is None else f"{t['p50'] / 1000:.2f} s (p50), {t['p95'] / 1000:.2f} s (p95)"


def _date(r: ResultRow) -> str:
    return r.finished_at[:16].replace("T", " ") if r.finished_at else r.run_id.split("_")[0]


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "/")
