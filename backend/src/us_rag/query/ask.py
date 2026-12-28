"""`ask()`: the one entry point of R1. The API, the MCP search tool, the evaluation runner and
the R1 gate all come through here (R1_lld.md §3).

    question + as-of date + configuration name -> AskResult(status, route, text, citations,
                                                            reason, trace, numbers)

`search_only()` runs routing for the companies and then stages 1 to 4, whichever lane the
question would take. Evaluation uses it to score search without spending LLM calls.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from datetime import date, datetime

import psycopg

from us_rag.configurations import Configuration, get_configuration
from us_rag.entities import resolve_one
from us_rag.models.base import ModelError, ModelSet
from us_rag.models.factory import build_models
from us_rag.query import router
from us_rag.query.numbers import answer_metric
from us_rag.query.router import RouteDecision
from us_rag.query.stages.pipeline import Retrieved, retrieve_passages, run_text_lane
from us_rag.query.stages.registry import StageSet
from us_rag.query.stages.types import LaneResult, QuestionContext
from us_rag.query.types import AskResult
from us_rag.settings import Settings, load_settings
from us_rag.trace import NullTraceWriter, Trace, TraceWriter


class NotReadyError(RuntimeError):
    """Strict mode: something the configuration needs is not configured."""


@dataclass(frozen=True)
class SearchResult:
    retrieved: Retrieved
    decision: RouteDecision
    trace: Trace


def ask(
    conn: psycopg.Connection, question: str, *, as_of: date | datetime,
    configuration: str | Configuration | None = None, settings: Settings | None = None,
    models: ModelSet | None = None, strict: bool = False,
    writer: TraceWriter | NullTraceWriter | None = None, stages: StageSet | None = None,
) -> AskResult:
    """Answer one question from what was public on `as_of` (required; there is no default).

    `configuration`: a name, a Configuration, or None for RAG_CONFIGURATION. `strict`: any
    fallback is an error (evaluation). `writer`: where the trace goes; None writes to
    TRACE_DIR. `stages`: replaces the six text stages, for tests.

    Raises ModelError when a model with no fallback is unavailable (the embedder, or any model
    in strict mode), ConfigurationError, ChunkSetError or NotReadyError. The trace is written
    in every case. Pass a read-only connection (`db.connect_ro`).
    """
    ctx, writer = _start(conn, question, as_of, configuration, settings, models, strict, writer)
    if strict:
        _require_ready(ctx, search_only=False)
    status, route, text, citations, reason, numbers = "error", "", "", [], None, []
    try:
        decision = _route(ctx)
        route, result = _dispatch(ctx, decision, stages)
        status, text, citations = result.status, result.text, result.citations
        reason, numbers = result.reason, result.numbers
        ctx.trace.numbers = [{"type": type(n).__name__, "result": n} for n in numbers]
    except Exception as error:
        reason = f"{type(error).__name__}: {error}"
        raise
    finally:
        ctx.trace.finish(status=status, route=route, text=text, citations=citations, reason=reason)
        writer.write(ctx.trace)
    return AskResult(status, route, text, citations, reason, ctx.trace, numbers)


def search_only(
    conn: psycopg.Connection, question: str, *, as_of: date | datetime,
    configuration: str | Configuration | None = None, settings: Settings | None = None,
    models: ModelSet | None = None, strict: bool = False,
    writer: TraceWriter | NullTraceWriter | None = None, stages: StageSet | None = None,
) -> SearchResult:
    """Stages 1 to 4 only, with the companies the router found. Outcome status: `searched`."""
    ctx, writer = _start(conn, question, as_of, configuration, settings, models, strict, writer)
    if strict:
        _require_ready(ctx, search_only=True)
    status, reason = "error", None
    try:
        decision = _route(ctx)
        retrieved = retrieve_passages(ctx, stages)
        status = "searched"
    except Exception as error:
        reason = f"{type(error).__name__}: {error}"
        raise
    finally:
        ctx.trace.finish(status=status, route="search_only", text="", citations=[], reason=reason)
        writer.write(ctx.trace)
    return SearchResult(retrieved, decision, ctx.trace)


def missing_models(configuration: Configuration, settings: Settings, models: ModelSet, *,
                   search_only: bool = False) -> list[str]:
    """What this configuration needs and does not have. The evaluation runner calls it before
    a run and then each model's health(), so a row never mixes two setups."""
    c = configuration
    missing = []
    if models.embedder is None:
        missing.append("embedder")
    if c.needs_reranker and models.reranker is None:
        missing.append("reranker (RERANK_URL or RERANK_PROVIDER)")
    needs_llm = (c.rewrite_needs_llm or c.router == "model") if search_only else c.needs_llm
    if needs_llm and models.llm is None:
        missing.append("LLM (LLM_URL or LLM_PROVIDER)")
    if c.agent and not search_only and not settings.agent_enabled:
        missing.append("AGENT_ENABLED=true")
    return missing


def _start(conn, question, as_of, configuration, settings, models, strict, writer):
    if not isinstance(as_of, date):  # a datetime is a date too
        raise TypeError(f"as_of must be a date, got {as_of!r}")
    if not question.strip():
        raise ValueError("the question is empty")
    settings = settings or load_settings()
    if not isinstance(configuration, Configuration):
        configuration = get_configuration(configuration or settings.configuration)
    models = models or build_models(settings)
    trace = Trace(question, as_of, configuration=configuration.as_dict(), models=models.names())
    ctx = QuestionContext(conn=conn, question=question, as_of=as_of, configuration=configuration,
                          settings=settings, models=models, trace=trace, strict=strict)
    return ctx, writer or TraceWriter(settings.trace_dir)


def _require_ready(ctx: QuestionContext, *, search_only: bool) -> None:
    if missing := missing_models(ctx.configuration, ctx.settings, ctx.models, search_only=search_only):
        raise NotReadyError(f"{ctx.configuration.name} needs: {', '.join(missing)}")


def _route(ctx: QuestionContext) -> RouteDecision:
    """Choose the lane and fix the companies for the rest of the question."""
    version, started = ctx.configuration.router, time.perf_counter()
    try:
        decision = router.VERSIONS[version](ctx)
    except ModelError as error:
        if ctx.strict:
            raise
        ctx.fallback(f"router: {version} -> rules ({error})")
        version, decision = "rules", router.rules(ctx)
    ctx.tickers = tuple(decision.tickers)
    ctx.company_ids = tuple(resolve_one(ctx.conn, t).company_id for t in decision.tickers)
    # `route` is where the question is sent in the end, `first_route` the router's own choice
    ctx.trace.routing = {"version": version, "route": decision.route,
                         "first_route": decision.route, "reason": decision.reason,
                         "confidence": decision.confidence, "tickers": list(decision.tickers)}
    ctx.segment = router.segment_named(ctx.question)  # whichever router version ran
    if ctx.segment:
        ctx.trace.routing["segment"] = ctx.segment
    ctx.trace.routing["ms"] = round((time.perf_counter() - started) * 1000, 1)
    return decision


def _dispatch(ctx: QuestionContext, decision: RouteDecision,
              stages: StageSet | None) -> tuple[str, LaneResult]:
    lane, reason = decision.route, decision.reason
    if lane == "graph" and ctx.configuration.graph:
        from us_rag.graph.answer import run_graph
        return lane, run_graph(ctx)
    if lane in ("unanswerable", "graph"):
        return lane, LaneResult("refused", f"I can't answer that — {reason}.", reason=reason)
    if lane == "clarify":
        return lane, LaneResult("clarify", f"That's ambiguous: {reason}. Could you specify?",
                                reason=reason)
    if lane == "metric":
        outcome = answer_metric(ctx.conn, ctx.question, decision, ctx.as_of)
        if outcome.missing:
            ctx.trace.routing["missing"] = list(outcome.missing)
        if outcome.escalate and _agent_available(ctx):
            ctx.trace.routing["escalated"] = outcome.escalate
            ctx.trace.routing["route"] = "agent"
            lane = "agent"  # at most once: the agent never hands a question back
        else:
            a = outcome.answer
            return lane, LaneResult(a.status, a.text, a.citations, a.reason, a.numbers)
    if lane == "agent":
        if _agent_available(ctx):
            from us_rag.agent.loop import run_agent
            try:
                return lane, run_agent(ctx)
            except ModelError as error:
                if ctx.strict:
                    raise
                ctx.fallback(f"agent: stopped -> text lane ({error})")
        else:
            ctx.fallback("agent: unavailable -> text lane")
        result = run_text_lane(ctx, stages)
        note = "agent_unavailable" + (f"; {result.reason}" if result.reason else "")
        return "narrative", replace(result, reason=note)
    return lane, run_text_lane(ctx, stages)


def _agent_available(ctx: QuestionContext) -> bool:
    return (ctx.configuration.agent and ctx.settings.agent_enabled
            and ctx.models.llm is not None)
