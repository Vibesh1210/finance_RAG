"""What the API and the MCP server share: the as-of date rule, and text made safe to send out."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Any

from pydantic import BeforeValidator

from us_rag.models.base import (
    ModelBadReply,
    ModelError,
    ModelQuotaExceeded,
    ModelTimeout,
    ModelUnavailable,
)
from us_rag.settings import Settings

DATABASE_DOWN = "the database cannot be reached"


def _iso_date(value: Any) -> date:
    """Only YYYY-MM-DD. Pydantic alone would also read the number 20260301 as seconds since
    1970, and answer for a day in August 1970 without a word."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("must be a real date written as YYYY-MM-DD")


AsOf = Annotated[date, BeforeValidator(_iso_date)]

# "HTTP 500: <what the model server wrote>": the status is useful, the quoted reply is internal
_SERVER_REPLY = re.compile(r"\b(HTTP \d{3}): .*", re.DOTALL)
_ADDRESS = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s\"'<>]+", re.IGNORECASE)
_FILE_PATH = re.compile(r"(?<![\w/.:~-])~?(?:/[\w.@+~-]+){2,}")


def clean(text: str, settings: Settings) -> str:
    """`text` without addresses, file paths, keys and what a model server wrote. For messages,
    not for answers."""
    for secret in (settings.llm_api_key, settings.gemini_api_key):
        if secret:
            text = text.replace(secret, "[key]")
    text = _SERVER_REPLY.sub(r"\1", text)
    return _FILE_PATH.sub("[path]", _ADDRESS.sub("[address]", text))


def clean_all(value: Any, settings: Settings) -> Any:
    """`clean` for every text inside a JSON value (a trace)."""
    if isinstance(value, str):
        return clean(value, settings)
    if isinstance(value, list):
        return [clean_all(item, settings) for item in value]
    if isinstance(value, dict):
        return {key: clean_all(item, settings) for key, item in value.items()}
    return value


def describe_model_error(error: ModelError, settings: Settings) -> str:
    """Which model failed and how. The server's address and raw reply stay in the trace file."""
    kinds = {
        ModelUnavailable: "is not available (not configured, or its server cannot be reached)",
        ModelTimeout: "did not reply within the time limit",
        ModelQuotaExceeded: "has reached its usage limit",
        ModelBadReply: "gave a reply that cannot be used",
    }
    what = next((text for kind, text in kinds.items() if isinstance(error, kind)), "failed")
    return clean(f"the model {error.model} {what}", settings)
