"""Run configurations over a question set and add rows to the results table (R1_lld.md §14).

    make eval CONFIG="today with_rerank" SET=golden_text MODE=search_only
    make eval-report

One configuration on one question set is one run and one row. All runs started by one command
share the time at the front of their run_id, so RESUME=<any of these run ids> with the same
CONFIG continues the whole command: finished rows are kept, the stopped one goes on.
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql

from us_rag.configurations import (
    Configuration,
    ConfigurationError,
    get_configuration,
    load_configurations,
)
from us_rag.eval.halves import HALVES
from us_rag.eval.judge import CappedLLM
from us_rag.eval.key_state import read_states
from us_rag.eval.lookahead import to_cutoff
from us_rag.eval.question_sets import (
    QUESTION_SETS,
    EvalQuestion,
    check_quotes,
    load_question_set,
    golden_folder,
    question_set_sha256,
    set_state,
)
from us_rag.eval.results import (
    SCORES,
    ResultRow,
    Score,
    append_row,
    read_rows,
    render_report,
    row_from_json,
    row_to_json,
)
from us_rag.eval.scoring import (
    DECLINED,
    answer_hit_at_k,
    compare,
    contains_normalized,
    entities_found,
    is_correct,
    normalized,
    percentile,
    route_matches,
    search_scores,
    status_matches,
)
from us_rag.models.base import ModelError, ModelQuotaExceeded, ModelSet, ModelUnavailable
from us_rag.models.factory import build_models
from us_rag.query.ask import NotReadyError, ask, missing_models, search_only
from us_rag.query.stages.registry import StageSet
from us_rag.query.types import POSTURE
from us_rag.settings import Settings, load_settings
from us_rag.store.chunksets import ChunkSetError, load_chunk_set
from us_rag.trace import Trace, TraceWriter, code_version, json_line

MODES = ("search_only", "full")
# compared with the parent question by question; the first one with data heads the row
COMPARED = {"search_only": ("recall_at_10", "mrr", "answer_hit_at_10", "answer_in_passages"),
            "full": ("as_expected",)}
# the row cannot run at all; a failure of one question is anything else
_CANNOT_RUN = (NotImplementedError, NotReadyError, ChunkSetError, ConfigurationError)


class RunStopped(RuntimeError):
    """The run stopped before its end and can be resumed. `rows`: the runs that did finish."""

    def __init__(self, run_id: str, why: str, rows: list[ResultRow]):
        super().__init__(why)
        self.run_id, self.rows = run_id, rows


@dataclass(frozen=True)
class _Job:
    """Everything one run needs."""

    conn: psycopg.Connection
    run_id: str
    configuration: Configuration
    question_set: str
    sha256: str
    mode: str
    questions: list[EvalQuestion]
    settings: Settings
    models: ModelSet
    stages: StageSet | None
    key_state: str = "draft"

    @property
    def folder(self) -> Path:
        return self.settings.eval_dir / "runs" / self.run_id

    @property
    def search(self) -> bool:
        return self.mode == "search_only"


def run(conn: psycopg.Connection, configurations: Sequence[str], question_set: str, *,
        mode: str = "search_only", settings: Settings | None = None,
        models: ModelSet | None = None, limit: int | None = None,
        resume: str | None = None, stages: StageSet | None = None,
        golden: Path | None = None) -> list[ResultRow]:
    """One ResultRow per configuration, always strict.

    Before the first question: ask.missing_models, health() of each model used, the chunk set,
    and one call that loads the model (so loading is not timed). A configuration that cannot
    run gets a row "not run" with the reason, and the next one starts. `search_only` uses
    ask.search_only and needs no answering LLM; `full` uses ask.ask. Traces go to
    runs/<run_id>/traces.jsonl and per-question scores to runs/<run_id>/questions.jsonl, one
    line as soon as a question is done. `resume` is a run_id: finished questions are skipped,
    failed ones are tried again. `limit` is for trying things out: such a run writes no row to
    the results table.

    One failing question is recorded with its error, scores 0, and the run goes on. A model
    that is gone or has no quota left stops everything with RunStopped: a row of zeros caused
    by a closed tunnel would be a lie. `stages` and `golden` are for tests.
    """
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}; known: {', '.join(MODES)}")
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1")
    settings = settings or load_settings()
    models = models or build_models(settings)
    chosen = _parents_first([get_configuration(name) for name in dict.fromkeys(configurations)])
    stamp = _stamp(resume, chosen, question_set, settings.eval_dir)
    questions = _questions_for(mode, load_question_set(question_set, golden), question_set)[:limit]
    sha256 = question_set_sha256(question_set, golden)
    rows: list[ResultRow] = []
    for configuration in chosen:
        job = _Job(conn, f"{stamp}_{configuration.name}_{question_set}", configuration, question_set,
                   sha256, mode, questions, settings, models, stages,
                   set_state(question_set, golden).state)
        finished = {r.run_id: r for r in read_rows(settings.eval_dir) if r.status == "complete"}
        if job.run_id in finished:
            print(f"{configuration.name}: already finished", flush=True)
            rows.append(finished[job.run_id])
            continue
        try:
            row = _run_one(job)
        except KeyboardInterrupt:
            raise RunStopped(job.run_id, "stopped by hand", rows) from None
        except (ModelQuotaExceeded, ModelUnavailable, psycopg.OperationalError) as error:
            raise RunStopped(job.run_id, str(error), rows) from error
        (job.folder / "row.json").write_text(row_to_json(row), encoding="utf-8")
        if limit is None:
            append_row(settings.eval_dir, row)
        rows.append(row)
    return rows


def _parents_first(chosen: list[Configuration]) -> list[Configuration]:
    """A row is compared with its parent's row, so the parent must exist first."""
    known = load_configurations()

    def depth(c: Configuration) -> int:
        return 0 if c.based_on is None else 1 + depth(known[c.based_on])

    return sorted(chosen, key=depth)


def _new_stamp() -> str:
    """The time first, so that IDs sort by time; then four random hex digits, so that two runs
    started at the same moment never share a folder. No "_": it separates the parts of a run_id."""
    return f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S.%fZ}-{secrets.token_hex(2)}"


def _stamp(resume: str | None,chosen: list[Configuration], question_set: str, folder: Path) -> str:
    if resume is None:
        return _new_stamp()
    stamp = resume.partition("_")[0]
    if resume not in {f"{stamp}_{c.name}_{question_set}" for c in chosen}:
        raise ValueError(f"{resume} is not a run of these configurations on {question_set}; use the"
                         " same configurations and question set as when it was started")
    if not (folder / "runs" / resume).is_dir():
        raise ValueError(f"there is no run {resume} in {folder / 'runs'}")
    return stamp


def _questions_for(mode: str, questions: list[EvalQuestion], name: str) -> list[EvalQuestion]:
    """Search can only be scored on questions with an answer key in a filing."""
    if mode == "search_only":
        questions = [q for q in questions if q.sections or q.quotes]
    if not questions:
        raise ValueError(f"no question of {name} has an answer key for {mode}")
    return questions


def _run_one(job: _Job) -> ResultRow:
    print(f"\n{job.configuration.name} on {job.question_set}, {job.mode}: {len(job.questions)}"
          f" questions (run {job.run_id})", flush=True)
    job.folder.mkdir(parents=True, exist_ok=True)
    note = _check_same_setup(job)
    if reason := _cannot_run(job):
        return _not_run(job, reason)
    done = {r["id"]: r for r in _records(job) if r["error"] is None}
    if done:
        print(f"  {len(done)} questions already done", flush=True)
    writer = TraceWriter(job.folder, file=job.folder / "traces.jsonl")
    for i, question in enumerate(job.questions, start=1):
        if question.id in done:
            continue
        try:
            record = _ask_one(job, question, writer)
        except _CANNOT_RUN as error:
            return _not_run(job, f"{type(error).__name__}: {error}")
        with (job.folder / "questions.jsonl").open("a", encoding="utf-8") as out:
            out.write(json_line(record))
        done[question.id] = record
        what = f"FAILED: {record['error']}" if record["error"] else _short(record)
        print(f"  {i}/{len(job.questions)} {question.id}: {what}", flush=True)
    records = [done[q.id] for q in job.questions]
    if all(r["error"] for r in records):
        return _not_run(job, f"every question failed; the first error: {records[0]['error']}")
    return _finished(job, records, note)


def _short(record: dict) -> str:
    names = ("recall_at_10", "answer_hit_at_10", "as_expected")
    scores = ", ".join(f"{n} {record['scores'][n]:.2f}" for n in names if n in record["scores"])
    return f"{scores} ({record['total_ms'] / 1000:.1f} s)"


# ---- before the first question ----


def _check_same_setup(job: _Job) -> str:
    """A row never mixes two setups: a resumed run must match what it started with."""
    path = job.folder / "run.json"
    setup = {"configuration": job.configuration.as_dict(), "mode": job.mode,
             "question_set_sha256": job.sha256, "models": job.models.names(),
             "code_version": code_version()}
    if not path.exists():
        path.write_text(json.dumps(setup | {"settings": job.settings.public_dict()}, indent=1),
                        encoding="utf-8")
        return ""
    before = json.loads(path.read_text(encoding="utf-8"))
    changed = [k for k in setup if k != "code_version" and before.get(k) != setup[k]]
    if changed:
        raise ValueError(f"cannot resume {job.run_id}: changed since it started: {', '.join(changed)}."
                         " Start a new run")
    if before["code_version"] != setup["code_version"]:
        return f"started with code {before['code_version']}, finished with {setup['code_version']}"
    return ""


def _changes_only_the_answer(c: Configuration) -> bool:
    """True if a search-only run would just repeat the parent's scores and look like proof that
    the change makes no difference. The router does not change what is searched for either: the
    companies always come from the same code."""
    if c.based_on is None:
        return False
    mine, parent = c.as_dict(), get_configuration(c.based_on).as_dict()
    changed = {k for k in mine if mine[k] != parent[k]} - {"name", "based_on"}
    return bool(changed) and changed <= {"generate", "check", "agent", "graph", "router"}


def _cannot_run(job: _Job) -> str | None:
    c, m = job.configuration, job.models
    if job.search and _changes_only_the_answer(c):
        return f"it searches exactly like {c.based_on}; only MODE=full can show its effect"
    if missing := missing_models(c, job.settings, m, search_only=job.search):
        return f"not configured: {', '.join(missing)}"
    uses_llm = (c.rewrite_needs_llm or c.router == "model") if job.search else c.needs_llm
    used = [m.embedder, *([m.reranker] if c.needs_reranker else []), *([m.llm] if uses_llm else [])]
    searches = job.search or any(q.sections or q.quotes for q in job.questions)
    try:
        if unwell := [h for h in (model.health() for model in used) if not h.ok]:
            return "; ".join(f"{h.name} at {h.address} is not ready: {h.detail}" for h in unwell)
        if searches:
            chunk_set = load_chunk_set(job.conn, c.chunk_set, m.embedder.identity)
            sparse = c.keyword == "learned_sparse"
            if sparse and not chunk_set.has_sparse:
                return (f"chunk set {c.chunk_set!r} has no sparse vectors;"
                        f" run `make index SET={c.chunk_set} SPARSE=1`")
            print("  loading models (waits if another process holds one)", flush=True)
            m.embedder.embed(["warm up"], sparse=sparse)
            if c.needs_reranker:
                m.reranker.score("warm up", ["warm up"])
    except (*_CANNOT_RUN, ModelError) as error:
        return f"{type(error).__name__}: {error}"
    return None


# ---- one question ----


def _ask_one(job: _Job, question: EvalQuestion, writer: TraceWriter) -> dict:
    options = {"as_of": question.as_of, "configuration": job.configuration, "settings": job.settings,
               "models": job.models, "strict": True, "writer": writer, "stages": job.stages}
    try:
        if job.search:
            found = search_only(job.conn, question.question, **options)
            return _record(question, found.trace, *_score_search(job, question, found))
        result = ask(job.conn, question.question, **options)
        scores, counts = _score_answer(job, question, result)
        return _record(question, result.trace, scores, counts) | {
            "status": result.status, "route": result.route, "reason": result.reason,
            "judge_input": _judge_input(job, question, result)}
    except (*_CANNOT_RUN, ModelQuotaExceeded, ModelUnavailable):
        raise
    except Exception as error:  # this question failed; the others may not
        if job.conn.closed:
            raise
        if job.conn.info.transaction_status == psycopg.pq.TransactionStatus.INERROR:
            job.conn.rollback()
        return {"id": question.id, "group": question.group, "trace_id": None,
                "error": f"{type(error).__name__}: {error}", "counts": {}, "stage_ms": {},
                "scores": _zeros(job, question), "total_ms": 0.0, "tokens": [0, 0]}


def _record(question: EvalQuestion, trace: Trace, scores: dict, counts: dict) -> dict:
    stage_ms: dict[str, float] = {}
    for stage in trace.stages:
        stage_ms[stage.stage] = round(stage_ms.get(stage.stage, 0.0) + stage.ms, 1)
    return {"id": question.id, "group": question.group, "trace_id": trace.trace_id, "error": None,
            "scores": scores, "counts": counts, "stage_ms": stage_ms, "total_ms": trace.total_ms,
            "tokens": [sum(c["prompt_tokens"] for c in trace.llm_calls),
                       sum(c["completion_tokens"] for c in trace.llm_calls)]}


def _zeros(job: _Job, question: EvalQuestion) -> dict[str, float]:
    """The scores this question would have had, all 0: a failure must not raise an average."""
    if job.search:
        names = ["recall_at_10", "mrr", "ndcg_at_10"] if question.sections else []
        if question.quotes:
            names += ["answer_hit_at_5", "answer_hit_at_10", "answer_in_passages"]
    else:
        names = ["as_expected", *_answer_score_names(job, question)]
    return dict.fromkeys(names, 0.0)


def _score_search(job: _Job, question: EvalQuestion, found) -> tuple[dict, dict]:
    retrieved = found.retrieved
    chunks = [(c.accession, c.section, c.text) for c in retrieved.ranked]
    scores = {k: v for k, v in vars(search_scores(question, chunks)).items() if v is not None}
    cutoff = to_cutoff(question.as_of)
    seen = {("chunk", c.chunk_id): c.knowledge_time for c in retrieved.candidates}
    seen |= {("passage", p.passage_id): p.knowledge_time for p in retrieved.passages}
    counts = {"lookahead_leaks": sum(known > cutoff for known in seen.values())}
    if question.quotes:
        scores["answer_in_passages"] = answer_hit_at_k(
            [(p.accession, p.text) for p in retrieved.passages], question.quotes,
            max(1, len(retrieved.passages)))
        counts |= {"quotes": len(question.quotes),
                   "answers_in_no_chunk": _split_answers(job, question, found.trace)}
    return scores, counts


def _split_answers(job: _Job, question: EvalQuestion, trace: Trace) -> int:
    """How many quotes of this question are in no single chunk of the set that was searched."""
    table = (trace.chunk_set or {}).get("table_name")
    if table is None:  # stand-in stages
        return 0
    rows = job.conn.execute(
        sql.SQL("SELECT accession, text FROM {} WHERE accession = ANY(%s) AND knowledge_time <= %s")
        .format(sql.Identifier(table)),
        ([q.accession for q in question.quotes], question.as_of)).fetchall()
    chunks = [(accession, normalized(text)) for accession, text in rows]
    return sum(not any(accession == q.accession and contains_normalized(text, normalized(q.quote))
                       for accession, text in chunks) for q in question.quotes)


def _answer_score_names(job: _Job, question: EvalQuestion) -> list[str]:
    names = []
    if question.numbers:
        names.append("exact_match")
    if question.entities:
        names.append("entities_found")
    if question.expected_status in DECLINED:
        names.append("refusal_correct")
    elif question.expected_status == "clarify":
        names.append("clarify_correct")
    else:
        names.append("answered_when_expected")
    if _route_label(job, question):
        names.append("router_accuracy")
    return names


def _route_label(job: _Job, question: EvalQuestion) -> str | None:
    """With the agent off, a multi-step question cannot reach its best lane. It is then scored
    against `route_without_agent`, or not at all."""
    if question.route == "agent" and not job.configuration.agent:
        return question.route_without_agent
    return question.route


def _score_answer(job: _Job, question: EvalQuestion, result) -> tuple[dict, dict]:
    correct = float(is_correct(question, result))
    status = float(status_matches(question.expected_status, result.status))
    values = {"exact_match": correct, "refusal_correct": status, "clarify_correct": status,
              "answered_when_expected": status}
    if question.entities:
        values["entities_found"] = entities_found(question.entities, result)
    if label := _route_label(job, question):
        values["router_accuracy"] = float(route_matches(label, result.trace.routing["route"]))
    scores = {"as_expected": correct} | {n: values[n] for n in _answer_score_names(job, question)}
    checks = result.trace.checks
    if checks:
        scores["rejection_rate"] = float(any(not c["ok"] for c in checks))
    if result.trace.agent_steps:
        scores["agent_steps_mean"] = float(len(result.trace.agent_steps))
    return scores, {"lookahead_leaks": _leaks_in_trace(job, question, result.trace)}


def _leaks_in_trace(job: _Job, question: EvalQuestion, trace: Trace) -> int:
    """Looks the found chunks up again by ID, so this does not trust the search code."""
    ids = {c["chunk_id"] for s in trace.stages if s.stage == "search"
           for c in s.output.get("candidates", [])}
    if not ids or not trace.chunk_set:
        return 0
    return job.conn.execute(
        sql.SQL("SELECT count(*) FROM {} WHERE chunk_id = ANY(%s) AND knowledge_time > %s")
        .format(sql.Identifier(trace.chunk_set["table_name"])),
        (list(ids), to_cutoff(question.as_of))).fetchone()[0]


def _judge_input(job: _Job, question: EvalQuestion, result) -> dict | None:
    """What the judge needs, saved now so that judging can happen on another day. None when
    there is nothing for it to grade: no answer, exact numbers, or passages repeated as they are."""
    if result.status != "answered" or result.route == "metric" or (result.reason or "").endswith(
            ("no_llm", "passages_only")):
        return None
    found = _passage_texts(job, question, result.trace)
    passages, sources = list(found), list(found.values())
    passages += [f"Looked-up figure: {getattr(n, 'label', None) or getattr(n, 'metric_key', '')}"
                 f" = {getattr(n, 'value', n)} {getattr(n, 'unit', '')}" for n in result.numbers]
    sources += ["looked-up figure"] * len(result.numbers)
    return {"question": question.question, "passages": passages, "sources": sources,
            "answer": result.text.replace(POSTURE, "").strip()}


def _passage_texts(job: _Job, question: EvalQuestion, trace: Trace) -> dict[str, str]:
    """The passages the writer was given, read back by the IDs in the trace, each with its source
    as a citation names it."""
    used = [p for s in trace.stages if s.stage == "context" for p in s.output.get("passages", [])]
    if not used or not trace.chunk_set:
        return {}
    parents = job.configuration.context == "parent_expansion"

    def texts(table: str, column: str, ids: set[int]) -> dict[int, str]:
        return dict(job.conn.execute(
            sql.SQL("SELECT {column}, text FROM {table} WHERE {column} = ANY(%s)"
                    " AND knowledge_time <= %s")
            .format(column=sql.Identifier(column), table=sql.Identifier(table)),
            (list(ids), question.as_of)).fetchall())

    chunk = texts(trace.chunk_set["table_name"], "chunk_id", {i for p in used for i in p["chunk_ids"]})
    parent = (texts("parent_passages", "parent_id", {p["parent_id"] for p in used if p["parent_id"]})
              if parents else {})
    found: dict[str, str] = {}
    for p in used:
        text = parent.get(p["parent_id"]) or "\n".join(chunk[i] for i in p["chunk_ids"] if i in chunk)
        found.setdefault(text, f"{p['accession']} · {p['section']}")
    return found


# ---- the row ----


def _records(job: _Job) -> list[dict]:
    return _read_records(job.folder)


def _read_records(folder: Path) -> list[dict]:
    path = folder / "questions.jsonl"
    if not path.exists():
        return []
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return list({r["id"]: r for r in lines}.values())  # a retried question: the last line counts


def _base_row(job: _Job) -> ResultRow:
    return ResultRow(
        run_id=job.run_id, configuration=job.configuration.name,
        compared_with=job.configuration.based_on, question_set=job.question_set,
        question_set_sha256=job.sha256, mode=job.mode, code_version=code_version(),
        models=job.models.names(),
        embedder_identity=job.models.embedder.identity if job.models.embedder else "",
        finished_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        answer_keys="confirmed" if all(q.confirmed for q in job.questions) else "draft",
        key_state=job.key_state)


def _not_run(job: _Job, reason: str) -> ResultRow:
    print(f"  NOT RUN: {reason}", flush=True)
    return replace(_base_row(job), status="not_run", reason=reason)


def _finished(job: _Job, records: list[dict], note: str) -> ResultRow:
    answered = [r for r in records if r["error"] is None]
    groups = {g: _averages([r for r in records if r["group"] == g])
              for g in dict.fromkeys(r["group"] for r in records)}
    stages = dict.fromkeys(s for r in answered for s in r["stage_ms"])
    latency = {s: _p50_p95([r["stage_ms"][s] for r in answered if s in r["stage_ms"]]) for s in stages}
    latency["total"] = _p50_p95([r["total_ms"] for r in answered])
    prompt, completion = (sum(r["tokens"][i] for r in records) for i in (0, 1))
    cost, cost_note = _cost(job.settings, prompt, completion)
    parent, comparisons = _against_parent(job, records)
    main = next(iter(comparisons.values()), None)
    return replace(
        _base_row(job), scores=_averages(records), by_group=groups, questions=len(records),
        errors=len(records) - len(answered), latency_ms=latency,
        tokens={"prompt": prompt, "completion": completion}, cost_usd_estimate=cost,
        compared_run_id=parent, comparisons=comparisons,
        versus_parent=main and {"better": len(main["better"]), "worse": len(main["worse"]),
                                "same": main["same"]},
        notes=" | ".join(n for n in (note, cost_note) if n))


def _averages(records: list[dict]) -> dict[str, Score]:
    scores = {}
    for name in SCORES:
        if values := [r["scores"][name] for r in records if name in r["scores"]]:
            scores[name] = Score(sum(values) / len(values), len(values))
    if checked := [r["counts"] for r in records if "lookahead_leaks" in r["counts"]]:
        scores["lookahead_leaks"] = Score(sum(c["lookahead_leaks"] for c in checked), len(checked))
    if quoted := [r["counts"] for r in records if "quotes" in r["counts"]]:
        scores["answers_in_no_chunk"] = Score(sum(c["answers_in_no_chunk"] for c in quoted),
                                              sum(c["quotes"] for c in quoted))
    return scores


def _p50_p95(values: list[float]) -> dict[str, float]:
    return {"p50": percentile(values, 50), "p95": percentile(values, 95)}


def _cost(settings: Settings, prompt: int, completion: int) -> tuple[float | None, str]:
    """Prices are settings, because they change and traces do not. A model of our own costs
    nothing per token; for an outside service without a price the cost is unknown, not 0."""
    if prompt + completion == 0:
        return 0.0, ""
    per_prompt, per_completion = settings.llm_price_prompt, settings.llm_price_completion
    if per_prompt is None or per_completion is None:
        if settings.llm_provider == "gemini":
            return None, ("cost not known: set LLM_PRICE_PROMPT_PER_MILLION and"
                          " LLM_PRICE_COMPLETION_PER_MILLION")
        return 0.0, "the LLM is counted as our own, at no cost per token"
    return prompt / 1e6 * per_prompt + completion / 1e6 * per_completion, ""


def _against_parent(job: _Job, records: list[dict]) -> tuple[str | None, dict[str, dict]]:
    """Question by question against the newest finished run of the parent configuration on the
    same questions and in the same mode. Trial runs are only compared with this command's."""
    name = job.configuration.based_on
    rows = [r for r in read_rows(job.settings.eval_dir)
            if (r.configuration, r.question_set, r.question_set_sha256, r.mode, r.status)
            == (name, job.question_set, job.sha256, job.mode, "complete")]
    stamp = job.run_id.partition("_")[0]
    sibling = f"{stamp}_{name}_{job.question_set}"
    sibling_row = job.settings.eval_dir / "runs" / sibling / "row.json"
    if (sibling_row.exists()
            and row_from_json(sibling_row.read_text(encoding="utf-8")).status == "complete"):
        run_id = sibling
    elif rows:
        run_id = max(r.run_id for r in rows)
    else:
        return None, {}
    theirs = {r["id"]: r["scores"] for r in _read_records(job.settings.eval_dir / "runs" / run_id)}
    comparisons = {}
    for score in COMPARED[job.mode]:
        mine = {r["id"]: r["scores"][score] for r in records if score in r["scores"]}
        other = {i: s[score] for i, s in theirs.items() if score in s}
        c = compare(mine, other)
        if c.better or c.worse or c.same:
            comparisons[score] = {"better": list(c.better), "worse": list(c.worse), "same": c.same}
    return (run_id, comparisons) if comparisons else (None, {})


# ---- the command ----


def write_report(folder: Path) -> str:
    text = render_report(read_rows(folder), known_configurations=list(load_configurations()),
                         current_sha=_current_shas(), key_states=read_states(golden_folder()))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.md").write_text(text, encoding="utf-8")
    return text


def _current_shas() -> dict[str, str]:
    names = [n for name in QUESTION_SETS for n in (name, *(f"{name}_{half}" for half in HALVES))]
    return {name: question_set_sha256(name) for name in names}


def most_llm_calls(c: Configuration, settings: Settings, mode: str, questions: int) -> int:
    """The most LLM calls a run can make, said before it starts."""
    each = int(c.rewrite_needs_llm) + int(c.router == "model")
    if mode == "full":
        each += 2 * (int(c.generate == "written") + int(c.check == "with_groundedness"))
        each += (2 * settings.agent_max_steps) if c.agent else 0
    return each * questions


def main(argv: Sequence[str] | None = None) -> int:
    """Arguments: --config NAME..., --set NAME, --mode search_only|full, --limit N,
    --resume RUN_ID, --max-calls N, --check-quotes, --report (write and print the table and the
    slowest stages; run nothing). Exit code 0: finished, 2: wrong input, 3: stopped, resume."""
    from us_rag.db import connect_ro

    parser = argparse.ArgumentParser(description="Evaluate configurations on a question set")
    parser.add_argument("--config", nargs="+", default=["today"], metavar="NAME")
    parser.add_argument("--set", dest="question_set", metavar="NAME",
                        help=", ".join(QUESTION_SETS) + "; one half: NAME_tuning, NAME_final")
    parser.add_argument("--mode", choices=MODES, default="search_only")
    parser.add_argument("--limit", type=int, help="only the first N questions; adds no row")
    parser.add_argument("--resume", metavar="RUN_ID")
    parser.add_argument("--max-calls", type=int, help="stop cleanly after N LLM calls")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--check-quotes", action="store_true",
                        help="is every answer key in the stored filing text? runs nothing")
    args = parser.parse_args(argv)
    settings = load_settings()
    if args.report:
        print(write_report(settings.eval_dir))
        print(f"Saved in {settings.eval_dir / 'report.md'}")
        return 0
    if not args.question_set:
        parser.error("--set is required")
    try:
        with connect_ro(autocommit=True) as conn:
            if args.check_quotes:
                return _print_quotes(conn, args.question_set)
            return _run_and_report(conn, args, settings)
    except (ValueError, ConfigurationError) as error:
        print(f"Error: {error}")
        return 2


def _print_quotes(conn: psycopg.Connection, question_set: str) -> int:
    checks = check_quotes(conn, load_question_set(question_set))
    missing = [c for c in checks if not c.found]
    print(f"{question_set}: {len(checks) - len(missing)} of {len(checks)} quotes found word for word"
          f" in the stored text ({len({c.question_id for c in checks})} questions)")
    for c in missing:
        print(f"  {c.question_id} {c.quote.accession} {c.quote.section}: {c.problem}: {c.quote.quote[:80]}")
    return 1 if missing else 0


def _run_and_report(conn: psycopg.Connection, args: argparse.Namespace, settings: Settings) -> int:
    models = build_models(settings)
    if models.llm and args.max_calls is not None:
        models = replace(models, llm=CappedLLM(models.llm, args.max_calls))
    count = len(_questions_for(args.mode, load_question_set(args.question_set),
                               args.question_set)[:args.limit])
    calls = sum(most_llm_calls(get_configuration(c), settings, args.mode, count) for c in args.config)
    cap = f"; stops at {args.max_calls}" if args.max_calls is not None else ""
    print(f"{len(args.config)} configuration(s), {count} questions each, at most {calls} LLM calls{cap}",
          flush=True)
    code = 0
    try:
        rows = run(conn, args.config, args.question_set, mode=args.mode, settings=settings,
                   models=models, limit=args.limit, resume=args.resume)
    except RunStopped as stopped:
        rows, code = stopped.rows, 3
        print(f"\nSTOPPED: {stopped}\nEverything so far is saved. Continue with the same command"
              f" plus RESUME={stopped.run_id}")
    if args.limit is not None:
        print("\n" + render_report(rows, trial=True, key_states=read_states(golden_folder())))
    else:
        write_report(settings.eval_dir)
        print(f"\nReport: {settings.eval_dir / 'report.md'}   Table: "
              f"{settings.eval_dir / 'results.jsonl'}")
    return code


if __name__ == "__main__":
    sys.exit(main())
