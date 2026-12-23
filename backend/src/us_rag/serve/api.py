"""The HTTP API: a thin layer over ask() (R1_lld.md §13). Owner: engineer I.

Start it with `make serve`. The request and response shapes below are final.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any, Literal

import psycopg
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from us_rag.db import connect_ro
from us_rag.models.base import ModelSet
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter, TraceWriter


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)
    as_of: date  # required on purpose: there is no default date
    configuration: str | None = None
    include_trace: bool = False


class QueryResponse(BaseModel):
    status: Literal["answered", "abstained", "refused", "clarify"]
    route: str
    text: str
    citations: list[str]
    reason: str | None
    trace_id: str
    trace: dict[str, Any] | None = None


class ModelHealth(BaseModel):
    role: Literal["embedder", "reranker", "llm"]
    name: str
    ok: bool
    detail: str


class HealthResponse(BaseModel):
    database: bool
    models: list[ModelHealth]  # only the models that are configured


class ErrorResponse(BaseModel):
    error: str   # model_unavailable | database_unavailable | bad_configuration | not_ready
    detail: str  # names the model or setting; never an address with a password, never a key


def create_app(settings: Settings | None = None, models: ModelSet | None = None,
               connect: Callable[[], psycopg.Connection] = connect_ro,
               writer: TraceWriter | NullTraceWriter | None = None) -> FastAPI:
    """STUB. POST /query -> QueryResponse; GET /health -> HealthResponse.

    One read-only connection per request. All four statuses are HTTP 200. An unknown
    configuration name is 400; a ModelError, a missing chunk set or an unreachable database
    is 503 with ErrorResponse. /health is 200 whenever the process runs; the body says what
    is down. Use plain `def` endpoints (FastAPI then runs them in threads), because the
    database driver and the models block.
    """
    raise NotImplementedError("engineer I: create_app")


def main() -> None:
    """STUB. Load the settings once (a bad one stops here) and run uvicorn on 127.0.0.1:8000;
    API_HOST and API_PORT change that, and the container sets API_HOST=0.0.0.0."""
    raise NotImplementedError("engineer I: api main")


if __name__ == "__main__":
    main()
