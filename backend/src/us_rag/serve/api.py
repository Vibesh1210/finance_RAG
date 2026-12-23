"""The HTTP API: a thin layer over ask() (R1_lld.md §13). Owner: engineer I.

Start it with `make serve`. The request and response shapes below are final.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from contextlib import closing
from typing import Any, Literal

import psycopg
import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.exceptions import HTTPException

from us_rag.configurations import ConfigurationError, load_configurations
from us_rag.db import connect_ro
from us_rag.env import load_env
from us_rag.models.base import ModelError, ModelSet
from us_rag.models.factory import build_models
from us_rag.query.ask import NotReadyError, ask
from us_rag.query.types import AskResult
from us_rag.serve.common import (
    DATABASE_DOWN,
    AsOf,
    clean,
    clean_all,
    describe_model_error,
    storable_text,
    without_model_text,
)
from us_rag.settings import Settings, SettingsError, load_settings
from us_rag.store.chunksets import ChunkSetError
from us_rag.trace import NullTraceWriter, TraceWriter

log = logging.getLogger(__name__)

# The longest allowed question, with every character escaped, is about 24 KB of JSON.
MAX_BODY_BYTES = 64 * 1024
GROUNDEDNESS_NOT_CHECKED = "groundedness_not_checked"


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)
    as_of: AsOf  # YYYY-MM-DD; required on purpose: there is no default date
    configuration: str | None = Field(default=None, max_length=100)
    include_trace: bool = False

    @field_validator("question")
    @classmethod
    def _has_text(cls, question: str) -> str:
        if not question.strip():
            raise ValueError("must not be empty")
        return storable_text(question)


class QueryResponse(BaseModel):
    status: Literal["answered", "abstained", "refused", "clarify"]
    route: str
    text: str
    citations: list[str]
    reason: str | None
    trace_id: str
    trace: dict[str, Any] | None = None  # without the text of the language model


class ModelHealth(BaseModel):
    role: Literal["embedder", "reranker", "llm"]
    name: str
    ok: bool
    detail: str


class HealthResponse(BaseModel):
    database: bool
    models: list[ModelHealth]  # only the models that are configured


class ErrorResponse(BaseModel):
    # model_unavailable | database_unavailable | bad_configuration | not_ready
    # | invalid_request | request_too_large | internal_error
    error: str
    detail: str  # names the model or setting; never an address with a password, never a key


def _error(status: int, error: str, detail: str) -> JSONResponse:
    return JSONResponse(ErrorResponse(error=error, detail=detail).model_dump(), status)


class _LimitBody:
    """Refuses a request body over MAX_BODY_BYTES before it is all in memory. It counts what
    arrives, because a chunked request does not announce its size."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        messages, size = [], 0
        while True:
            message = await receive()
            messages.append(message)
            size += len(message.get("body", b""))
            if size > MAX_BODY_BYTES:
                refusal = _error(413, "request_too_large",
                                 f"the request body may be at most {MAX_BODY_BYTES} bytes")
                return await refusal(scope, receive, send)
            if not message.get("more_body", False):
                break

        async def replay():
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, send)


def _explain_invalid(error: RequestValidationError) -> str:
    """One sentence per problem. The value sent is not repeated."""
    problems = []
    for item in error.errors():
        name = ".".join(str(part) for part in item["loc"] if part != "body") or "body"
        if name == "as_of" and item["type"] == "missing":
            problems.append("as_of is required: the date to answer for, as YYYY-MM-DD "
                            "(there is no default)")
        elif item["type"] == "json_invalid":
            problems.append("the body is not valid JSON")
        else:
            problems.append(f"{name}: {item['msg'].removeprefix('Value error, ')}")
    return "; ".join(problems)


def create_app(settings: Settings | None = None, models: ModelSet | None = None,
               connect: Callable[[], psycopg.Connection] = connect_ro,
               writer: TraceWriter | NullTraceWriter | None = None) -> FastAPI:
    """POST /query -> QueryResponse; GET /health -> HealthResponse.

    One read-only connection per request. All four statuses are HTTP 200. An unknown
    configuration name is 400; a ModelError, a missing chunk set or an unreachable database
    is 503 with ErrorResponse. /health is 200 whenever the process runs; the body says what
    is down. The endpoints are plain `def` (FastAPI then runs them in threads), because the
    database driver and the models block.
    """
    settings = settings or load_settings()
    models = models or build_models(settings)
    writer = writer or TraceWriter(settings.trace_dir)  # one writer: its lock is shared
    configurations = load_configurations()  # read once, so a bad file stops the start
    if settings.configuration not in configurations:
        raise ConfigurationError(f"RAG_CONFIGURATION={settings.configuration!r} is unknown; "
                                 f"known: {', '.join(sorted(configurations))}")

    app = FastAPI(title="US filings RAG", description="Answers from what was public on a date.")
    app.add_middleware(_LimitBody)

    @app.exception_handler(RequestValidationError)
    def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        return _error(422, "invalid_request", _explain_invalid(error))

    @app.exception_handler(HTTPException)  # an unreadable body, an unknown path
    def http_error(request: Request, error: HTTPException) -> JSONResponse:
        return _error(error.status_code, "invalid_request", str(error.detail))

    @app.exception_handler(ModelError)
    def model_error(request: Request, error: ModelError) -> JSONResponse:
        detail = describe_model_error(error, settings)
        log.warning("503: %s: %s", detail, clean(str(error), settings))
        return _error(503, "model_unavailable", detail)

    @app.exception_handler(ChunkSetError)
    @app.exception_handler(NotReadyError)
    def not_ready(request: Request, error: Exception) -> JSONResponse:
        return _error(503, "not_ready", clean(str(error), settings))

    @app.exception_handler(psycopg.OperationalError)
    def database_error(request: Request, error: psycopg.OperationalError) -> JSONResponse:
        log.warning("503: database: %s", type(error).__name__)
        return _error(503, "database_unavailable", DATABASE_DOWN)

    @app.exception_handler(Exception)
    def unexpected(request: Request, error: Exception) -> JSONResponse:
        # the traceback goes to the server's log only
        return _error(500, "internal_error", "unexpected error; see the server log")

    errors = {code: {"model": ErrorResponse} for code in (400, 413, 422, 500, 503)}

    @app.post("/query", responses=errors)
    def query(body: QueryRequest) -> QueryResponse:
        name = body.configuration or settings.configuration
        if name not in configurations:
            return _error(400, "bad_configuration", f"unknown configuration; valid names: "
                                                    f"{', '.join(sorted(configurations))}")
        with closing(connect()) as conn:
            result = ask(conn, body.question, as_of=body.as_of, settings=settings, models=models,
                         configuration=configurations[name], writer=writer)
        trace = None
        if body.include_trace:
            trace = clean_all(without_model_text(result.trace.as_dict()), settings)
        reason = _with_check_note(result)
        return QueryResponse(
            status=result.status, route=result.route, text=result.text,
            citations=result.citations, trace_id=result.trace.trace_id, trace=trace,
            reason=clean(reason, settings) if reason else None)

    @app.get("/health")
    def health() -> HealthResponse:
        roles = {"embedder": models.embedder, "reranker": models.reranker, "llm": models.llm}
        return HealthResponse(
            database=_database_ok(connect),
            models=[_model_health(role, model, settings) for role, model in roles.items()
                    if model is not None])

    return app


def _with_check_note(result: AskResult) -> str | None:
    """The reason, plus a note if an answer passed only the weaker check: the configuration asks
    for the groundedness check, but its model failed on the draft that was accepted."""
    asked = result.trace.configuration.get("check")
    ran = [stage.version for stage in result.trace.stages if stage.stage == "check"]
    if result.status != "answered" or asked != "with_groundedness" or not ran or ran[-1] == asked:
        return result.reason
    return "; ".join(part for part in (result.reason, GROUNDEDNESS_NOT_CHECKED) if part)


def _database_ok(connect: Callable[[], psycopg.Connection]) -> bool:
    try:
        with closing(connect()) as conn:
            conn.execute("SELECT 1")
        return True
    except psycopg.Error as error:
        log.warning("health: database: %s", type(error).__name__)
        return False


def _model_health(role: str, model: Any, settings: Settings) -> ModelHealth:
    """health() never loads weights and never spends LLM quota: that is the gateway's rule."""
    try:
        found = model.health()
        ok, detail = found.ok, found.detail
    except Exception as error:  # one broken check must not hide the others
        log.warning("health: %s: %s", role, type(error).__name__)
        ok, detail = False, "the health check itself failed"
    return ModelHealth(role=role, name=clean(model.name, settings), ok=ok,
                       detail=clean(detail, settings))


def main() -> None:
    """Load the settings once (a bad one stops here) and run uvicorn on 127.0.0.1:8000.
    API_HOST and API_PORT change that; the container sets API_HOST=0.0.0.0."""
    load_env()
    host = os.environ.get("API_HOST", "").strip() or "127.0.0.1"
    port = os.environ.get("API_PORT", "").strip() or "8000"
    if not port.isdecimal() or not 0 < int(port) < 65536:
        raise SettingsError(f"API_PORT={port!r} must be a port number")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # it logs full addresses
    app = create_app()
    if host not in ("127.0.0.1", "::1", "localhost"):
        log.warning("listening on %s: the API has no login, so only this machine may reach it",
                    host)
    uvicorn.run(app, host=host, port=int(port))


if __name__ == "__main__":
    main()
