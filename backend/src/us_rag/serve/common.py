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


def storable_text(text: str) -> str:
    """Refuses the two characters that PostgreSQL or the trace file cannot store."""
    if "\x00" in text:
        raise ValueError("must not contain a NUL character")
    if any("\ud800" <= char <= "\udfff" for char in text):
        raise ValueError("must not contain half of a character pair")
    return text


def sendable(text: str) -> str:
    """Half of a character pair, which a model's reply can hold, cannot be written as UTF-8: the
    whole reply would fail. It becomes the replacement character. A NUL is fine in JSON."""
    return _HALF_CHARACTER.sub("\ufffd", text)


_HALF_CHARACTER = re.compile("[\ud800-\udfff]")
# "HTTP 500: <what the model server wrote>": the status is useful, the quoted reply is internal
_SERVER_REPLY = re.compile(r"\b(HTTP \d{3}): .*", re.DOTALL)
_ADDRESS = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s\"'<>]+", re.IGNORECASE)
_FILE_PATH = re.compile(r"(?<![\w/.:~-])~?(?:/[\w.@+~-]+){2,}")


def clean(text: str, settings: Settings) -> str:
    """`text` without addresses, file paths, keys and what a model server wrote, and sendable.
    For messages, not for answers."""
    text = sendable(text)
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
        return {sendable(key): clean_all(item, settings) for key, item in value.items()}
    return value


LEFT_OUT = "[left out: unverified text of the language model; the trace file has it]"
# Errors of agent steps that our code words without quoting the model
_OWN_ERRORS = ("check failed: ", "repeated call: ", "the question stated a figure: ")


def without_model_text(trace: dict[str, Any]) -> dict[str, Any]:
    """The trace without anything a language model wrote that no check has accepted: raw
    replies, drafts (rejected ones included), the figures quoted in failure messages, rewritten
    queries, a model router's reason, and what an agent step typed in. They are left out rather
    than marked, because a program that shows a trace may not show the mark. What our code found
    stays: IDs, scores, tool results, the kind of each failure, tokens and times. The answer
    itself is in `outcome`.
    """
    def failures(items: list[dict]) -> list[dict]:
        return [item | {"detail": LEFT_OUT} for item in items]

    stages = []
    for stage in trace.get("stages", []):
        given, made = dict(stage.get("input") or {}), dict(stage.get("output") or {})
        if given.get("feedback"):
            given["feedback"] = LEFT_OUT
        if made.get("text"):
            made["text"] = LEFT_OUT
        if "failures" in made:
            made["failures"] = failures(made["failures"])
        if "queries" in made:
            # "original" is not enough: the agent's searches start from its own query
            made["queries"] = [q if q.get("text") == trace.get("question")
                               else q | {"text": LEFT_OUT} for q in made["queries"]]
        stages.append(stage | {"input": given, "output": made})
    steps = []
    for step in trace.get("agent_steps", []):
        error = step.get("error")
        found_something = error is None and step.get("results")
        steps.append(step | {
            # a call that worked names a real company, metric and period; a search is free text
            "arguments": step.get("arguments") if found_something and "query" not in step.get(
                "arguments", {}) else LEFT_OUT,
            "error": error if error is None or error.startswith(_OWN_ERRORS) else LEFT_OUT})
    routing = trace.get("routing")
    if routing and routing.get("version") == "model":
        routing = routing | {"reason": LEFT_OUT}
    return trace | {
        "routing": routing, "stages": stages, "agent_steps": steps,
        "llm_calls": [call | {"reply": LEFT_OUT} for call in trace.get("llm_calls", [])],
        "checks": [check | {"failures": failures(check.get("failures", []))}
                   for check in trace.get("checks", [])]}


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
