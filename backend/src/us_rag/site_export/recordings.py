"""The recorded questions: asked through the API's own code, saved with their traces.

    question -> POST /query, inside this process -> clean -> schema and scan -> one file

A question that needs an LLM counts against a limit, is asked once and is saved at once. If the
model cannot answer, an older real run may stand in, with a label; otherwise the index says why
there is no recording.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date

import psycopg

from us_rag.db import connect_ro
from us_rag.env import repo_root
from us_rag.models.base import Embedder, LLMReply, ModelSet, ModelUnavailable
from us_rag.models.factory import build_models
from us_rag.serve.api import create_app
from us_rag.serve.common import clean, clean_all, sendable, without_model_text
from us_rag.settings import Settings
from us_rag.site_export.common import (
    RECORDINGS,
    Exported,
    ExportError,
    chunks,
    database_source,
    existing,
    file_source,
    filings,
    write,
)
from us_rag.site_export.secret_scan import EMAIL_LEFT_OUT, without_emails
from us_rag.trace import TraceWriter, json_line

MAX_LLM_CALLS = 10
AS_OF = date(2026, 3, 1)
FOLDER = "traces/site_export"
RISKS = "What risks did Apple disclose about its supply chain and manufacturing concentration?"
GROWTH = "How fast did NVIDIA's revenue grow in fiscal 2025?"
NAMED = "Which companies name Costco as a competitor?"
JNJ = "What was Johnson & Johnson's revenue for the second quarter of fiscal 2024?"
RUNS = "evaluation_results/runs"


@dataclass(frozen=True)
class OldRun:
    """A run from before, for a question that needs an LLM."""

    run_id: str
    label: str


@dataclass(frozen=True)
class Spec:
    id: str
    question: str
    group: str
    teaches: str
    configuration: str = "today"
    as_of: date = AS_OF
    llm_calls: int = 0           # the most it may make; 0: asked without an LLM
    old_run: OldRun | None = None
    only_old: bool = False       # what it teaches is in the old run only


GROUPS = {"figures": "Exact figures", "passages": "What the filings say",
          "agent": "Several steps", "graph": "Who names whom",
          "declined": "Asked back or refused"}
SPECS = (
    Spec("aapl-net-sales-fy2025", "What was Apple's total net sales for fiscal year 2025?",
         "figures", "An exact figure"),
    Spec("cat-q4-2024", "What did Caterpillar report as its fourth-quarter 2024 revenue?",
         "figures", "A subtraction, with four sources"),
    Spec("jpm-revenue", "What was JPMorgan Chase's total net revenue for fiscal year 2025?",
         "figures", "A warning beside the figure"),
    Spec("aapl-msft", "Compare Apple's and Microsoft's total revenue for fiscal year 2025.",
         "figures", "Two companies"),
    Spec("aapl-cash-q3", "What was Apple's operating cash flow in the third quarter of fiscal 2025?",
         "figures", "A quarter calculated from filed totals"),
    Spec("aapl-before", "What was Apple's revenue for fiscal year 2025?",
         "figures", "Nothing was public yet", as_of=date(2025, 10, 1)),
    Spec("jnj-q2-2024-before", JNJ, "figures", "Asked before the quarterly report was public",
         as_of=date(2024, 7, 20)),
    Spec("jnj-q2-2024", JNJ, "figures", "The same question, after the report was public",
         as_of=date(2024, 7, 26)),
    Spec("aapl-risks", RISKS, "passages", "The best passages, without an LLM"),
    Spec("aapl-risks-anyword", RISKS, "passages", "Two lists, by meaning and by words",
         configuration="keyword_any_words"),
    Spec("aapl-risks-written", RISKS, "passages", "An answer that was written and checked",
         llm_calls=2),
    Spec("msft-ai-risks", "What risks did Microsoft disclose related to artificial intelligence?",
         "passages", "The best passages, without an LLM"),
    Spec("cat-april", "As of late April 2024, what quarterly revenue had Caterpillar reported for the"
         " first quarter of 2024?", "passages",
         "The press release was public, the quarterly report was not", as_of=date(2024, 4, 28)),
    Spec("aapl-iphone", "What was Apple's iPhone revenue in fiscal 2025?", "passages",
         "A company total is never given for a part"),
    Spec("nvda-growth", GROWTH, "agent", "An agent plans, code calculates",
         configuration="with_agent", llm_calls=6, old_run=OldRun(
             "20261224T112755Z_with_agent_multi_step",
             "Recorded on 24 December 2026 with an earlier version of the code. The rules of the"
             " agent's check have become stricter since.")),
    Spec("nvda-growth-noagent", GROWTH, "agent", "Without the agent the system does less, and says so",
         configuration="with_agent"),
    Spec("nvda-suppliers", "Who are NVIDIA's suppliers?", "graph", "Links that carry a quote",
         configuration="with_graph"),
    Spec("cost-named", NAMED, "graph", "The direction of a link", configuration="with_graph"),
    Spec("cost-suppliers", "Who are Costco's suppliers?", "graph",
         "No stored link, so no answer", configuration="with_graph"),
    Spec("cost-named-text", NAMED, "graph", "The same question from passages: the direction is lost",
         only_old=True, old_run=OldRun(
             "20261223T223029Z_today_relationships",
             "Recorded on 23 December 2026 with an earlier version of the code. An LLM wrote it from"
             " passages, and it answers the question the wrong way round: these are the companies"
             " that Costco names.")),
    Spec("aapl-q3", "What was Apple's Q3 2024 revenue?", "declined", "Fiscal or calendar quarter?"),
    Spec("jpm-margin", "Compare JPMorgan's gross margin to Apple's for fiscal 2025.", "declined",
         "A bank has no gross margin"),
    Spec("aapl-cusip", "What is Apple's CUSIP number?", "declined", "Not stored"),
    Spec("xom-cvx", "Compare ExxonMobil's revenue to Chevron's for fiscal 2024.", "declined",
         "One of the two companies is not covered"),
    Spec("tsla", "What was Tesla's revenue for fiscal year 2025?", "declined",
         "Not one of the ten companies"),
    Spec("nvda-price", "What was NVIDIA's stock price at 2 p.m. yesterday?", "declined",
         "Share prices are not covered"),
)
BY_ID = {spec.id: spec for spec in SPECS}


def chosen(ids: str) -> list[Spec]:
    """`IDS=all`, `IDS=no-llm`, or a list with commas."""
    if ids == "all":
        return list(SPECS)
    if ids == "no-llm":
        return [spec for spec in SPECS if not spec.llm_calls]
    wanted = [i for i in ids.split(",") if i]
    if unknown := [i for i in wanted if i not in BY_ID]:
        raise ExportError(f"unknown questions: {', '.join(unknown)}; known: {', '.join(BY_ID)}")
    return [BY_ID[i] for i in wanted]


class LimitedLLM:
    """Passes calls on until the limit is reached. A failed call counts, and after a failure no
    further call is made: a used-up quota does not come back by asking again."""

    def __init__(self, llm, limit: int):
        self._llm, self._left, self.used, self.failed = llm, limit, 0, None
        self.name = llm.name

    def complete(self, prompt: str, **options) -> LLMReply:
        if self.failed or self._left <= 0:
            raise ModelUnavailable(self.name, "site export", self.failed or "the limit is reached")
        self._left -= 1
        self.used += 1
        try:
            return self._llm.complete(prompt, **options)
        except Exception as error:
            self.failed = type(error).__name__
            raise

    def health(self):
        return self._llm.health()


def record(specs: Sequence[Spec], settings: Settings, *, max_calls: int = MAX_LLM_CALLS,
           connect: Callable[[], psycopg.Connection] = connect_ro, models: ModelSet | None = None,
           report: Callable[[str], None] = print) -> int:
    """Asks and saves each question, those without an LLM first. Returns how many LLM calls it
    made. `max_calls` can only lower the limit."""
    base = replace(settings, rerank_provider="none", rerank_url=None)  # no question uses it
    models = models or build_models(base)
    llm = LimitedLLM(models.llm, min(max_calls, MAX_LLM_CALLS)) if models.llm else None
    if models.embedder and any(spec.question == RISKS for spec in specs):
        # first, so that no recorded time holds the loading of the model
        save_question_vector(models.embedder, RISKS)
    for spec in sorted(specs, key=lambda s: s.llm_calls > 0):
        reason = None
        if spec.only_old:
            made = from_old_run(spec, base, connect)
        else:
            made, reason = _ask(spec, base, models, llm, connect)
            if made is None and spec.old_run:
                made = from_old_run(spec, base, connect)
        if made:
            write(made, secrets=secrets_of(settings))
        report(f"{spec.id}: " + (made.body["response"]["status"] if made else "not recorded")
               + (f" ({reason})" if reason else ""))
        write(index({spec.id: reason} if reason else {}), secrets=secrets_of(settings))
    return llm.used if llm else 0


def secrets_of(settings: Settings) -> list[str]:
    return [key for key in (settings.gemini_api_key, settings.llm_api_key) if key]


def _ask(spec: Spec, settings: Settings, models: ModelSet, llm: LimitedLLM | None,
         connect: Callable) -> tuple[Exported | None, str | None]:
    """(the recording, None), or (None, why there is none)."""
    # Starlette's client runs the application without a network: the code of POST /query, whole
    from fastapi.testclient import TestClient

    if spec.llm_calls and llm is None:
        return None, "no LLM is configured"
    if spec.llm_calls and (llm.failed or llm._left < 1):
        return None, _why(llm.failed)
    file = repo_root() / FOLDER / f"{spec.id}.jsonl"
    file.unlink(missing_ok=True)  # one file, one trace: its hash is the source of the recording
    own = replace(models, llm=llm if spec.llm_calls else None)
    settings = replace(settings, agent_enabled=True)
    app = create_app(settings, own, connect, TraceWriter(file.parent, file=file))
    reply = TestClient(app).post("/query", json={
        "question": spec.question, "as_of": spec.as_of.isoformat(),
        "configuration": spec.configuration, "include_trace": True})
    if reply.status_code != 200:
        if spec.llm_calls:
            return None, _why(llm.failed)
        raise ExportError(f"{spec.id}: HTTP {reply.status_code}: {reply.json()['detail']}")
    response = reply.json()
    # without its LLM the system falls back and still answers, which is not what this one shows
    if spec.llm_calls and (llm.failed or response["trace"]["fallbacks"]):
        return None, _why(llm.failed)
    return _exported(spec, response, None, file_source(f"{FOLDER}/{spec.id}.jsonl"), connect), None


def _why(failure: str | None) -> str:
    kinds = {"ModelQuotaExceeded": "the free quota of the LLM was used up",
             "ModelTimeout": "the LLM did not reply in time",
             "ModelUnavailable": "the LLM could not be reached",
             None: "the limit of LLM calls was reached"}
    return kinds.get(failure, "the LLM gave no usable reply")


def from_old_run(spec: Spec, settings: Settings, connect: Callable) -> Exported:
    """An earlier real run in the shape of the API's reply, cleaned as the API cleans it."""
    return _from_trace(spec, f"{RUNS}/{spec.old_run.run_id}/traces.jsonl", spec.old_run.label,
                       settings, connect)


def from_saved_trace(spec: Spec, settings: Settings, connect: Callable) -> Exported:
    """The last time this question was asked, exported again. No model takes part, so an LLM call
    is never lost because its recording could not be written."""
    return _from_trace(spec, f"{FOLDER}/{spec.id}.jsonl", None, settings, connect)


def _from_trace(spec: Spec, path: str, label: str | None, settings: Settings,
                connect: Callable) -> Exported:
    if not (repo_root() / path).exists():
        raise ExportError(f"{spec.id}: {path} does not exist")
    trace = read_trace(path, spec.question)
    if spec.llm_calls and trace["fallbacks"]:
        raise ExportError(f"{spec.id}: the saved run did without its LLM")
    done = trace["outcome"]
    response = {
        "status": done["status"], "route": done["route"], "text": sendable(done["text"]),
        "citations": done["citations"],
        "reason": clean(done["reason"], settings) if done["reason"] else None,
        "trace_id": trace["trace_id"], "trace": clean_all(without_model_text(trace), settings)}
    return _exported(spec, response, label, file_source(path), connect)


def read_trace(path: str, question: str) -> dict:
    for line in (repo_root() / path).read_text(encoding="utf-8").splitlines():
        if (trace := json.loads(line))["question"] == question:
            return trace
    raise ExportError(f"{path} has no trace of {question!r}")


def _exported(spec: Spec, response: dict, label: str | None, source: dict,
              connect: Callable) -> Exported:
    trace = response["trace"]
    used = passage_ids(trace)
    with connect() as conn:
        texts = chunks(conn, used)
        named = filings(conn, accessions_of(trace) | {c["accession"] for c in texts.values()})
    passages = {str(i): {key: texts[i][key] for key in ("text", "accession", "section")}
                for i in used}
    cleaned = without_emails({"response": response, "passages": passages})
    notes = [f"An e-mail address in the text is shown as '{EMAIL_LEFT_OUT}'."] if cleaned != {
        "response": response, "passages": passages} else []
    calls = trace["llm_calls"]
    body = {
        "id": spec.id, "group": spec.group, "teaches": spec.teaches,
        "request": {"question": spec.question, "as_of": spec.as_of.isoformat(),
                    "configuration": spec.configuration},
        "response": cleaned["response"], "filings": named, "passages": cleaned["passages"],
        "recorded_at": trace["started_at"], "code_version": trace["code_version"],
        "llm": calls[0]["model"] if calls else None, "label": label, "notes": notes}
    return Exported(RECORDINGS / f"{spec.id}.json", "recording", body,
                    [source, database_source("chunks, documents")])


def passage_ids(trace: dict) -> list[int]:
    """The chunks that were handed on for the answer, best first."""
    found = [i for stage in trace["stages"] for p in stage["output"].get("passages", [])
             for i in p["chunk_ids"]]
    return list(dict.fromkeys(found))


def accessions_of(value) -> set[str]:
    """Every filing ID anywhere in a trace."""
    return set(re.findall(r"\b\d{10}-\d{2}-\d{6}\b", json.dumps(value)))


# ---- index.json ----


def index(reasons: dict[str, str] | None = None) -> Exported:
    """Every question of the list, recorded or not. A reason that is not given again is kept."""
    old = existing(RECORDINGS / "index.json") or {"recordings": []}
    kept = {e["id"]: e["reason_not_recorded"] for e in old["recordings"]} | (reasons or {})
    entries, sources = [], []
    for spec in SPECS:
        path = RECORDINGS / f"{spec.id}.json"
        made = existing(path)
        entry = {"id": spec.id, "group": spec.group, "teaches": spec.teaches,
                 "question": spec.question, "as_of": spec.as_of.isoformat(),
                 "configuration": spec.configuration, "recorded": made is not None}
        entry |= {"status": made["response"]["status"], "route": made["response"]["route"],
                  "recorded_at": made["recorded_at"], "code_version": made["code_version"],
                  "llm": made["llm"], "label": made["label"], "reason_not_recorded": None,
                  } if made else {
                      **dict.fromkeys(("status", "route", "recorded_at", "code_version", "llm",
                                       "label")),
                      "reason_not_recorded": kept.get(spec.id) or "it has not been asked yet"}
        entries.append(entry)
    return Exported(RECORDINGS / "index.json", "recordings-index", {
        "groups": [{"id": key, "title": title} for key, title in GROUPS.items()],
        "recordings": entries}, sources)


# ---- the vector of the question in the text flow ----

VECTOR_FILE = f"{FOLDER}/question_vector.json"


def save_question_vector(embedder: Embedder, question: str) -> None:
    """`make site-data` runs no model, and the distances of the text flow need this vector."""
    vector = embedder.embed([question])[0].dense
    path = repo_root() / VECTOR_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json_line({"question": question, "embedder_identity": embedder.identity,
                               "vector": [float(f"{v:.7f}") for v in vector]}), encoding="utf-8")


def stale_passages(conn: psycopg.Connection, documents: Iterable[dict]) -> list[str]:
    """Recordings whose passages or filings no longer agree with the database."""
    wrong = []
    for made in documents:
        now = chunks(conn, [int(i) for i in made["passages"]])
        texts = without_emails({str(i): c["text"] for i, c in now.items()})
        if texts != {i: p["text"] for i, p in made["passages"].items()}:
            wrong.append(f"recording {made['id']}: a passage differs from the database")
        if made["filings"] != filings(conn, made["filings"]):
            wrong.append(f"recording {made['id']}: a filing differs from the database")
    return wrong
