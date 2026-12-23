"""Any LLM behind an OpenAI-compatible server (vLLM, llama.cpp, Ollama)."""

from __future__ import annotations

import re
import time
from dataclasses import replace
from typing import Any

from us_rag.models.base import Health, LLMReply, ModelBadReply, ModelError
from us_rag.models.model_server import HEALTH_TIMEOUT, ModelServer
from us_rag.tokens import estimate_tokens

# How servers word the two refusals that have a remedy
_SYSTEM_REJECTED = re.compile(r"system\W+(role|message|prompt|instruction)|role\W+system"
                              r"|roles must alternate", re.IGNORECASE)
_JSON_REJECTED = re.compile(r"response_format|json_object|json[ _]mode", re.IGNORECASE)


class OpenAICompatibleLLM:
    """Calls `POST {url}/v1/chat/completions`; `url` may be given with or without the /v1.

    Two HTTP 400 refusals are corrected and sent again, each at most once per call:
    - some Gemma chat templates reject the system role: its text then goes before the prompt;
    - some servers reject JSON mode: it is dropped (JSON output is useful, not required).
    Nothing else is ever sent twice, so one call makes at most three requests. What was changed
    is in the reply's `adjustments` (in the error's, if the changed request failed too), and from
    there in the trace.
    """

    def __init__(self, *, url: str, model: str, timeout: float, max_output_tokens: int,
                 api_key: str | None = None):
        self.name = model
        self._server = ModelServer(model=model, url=url, timeout=timeout, api_key=api_key)
        self._max_output_tokens = max_output_tokens

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int | None = None,
                 temperature: float = 0.0, json_mode: bool = False) -> LLMReply:
        started = time.perf_counter()
        joined = f"{system}\n\n{prompt}" if system else prompt
        body: dict[str, Any] = {
            "model": self.name, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens or self._max_output_tokens, "temperature": temperature}
        if system:
            body["messages"].insert(0, {"role": "system", "content": system})
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        adjustments: list[str] = []
        while True:
            try:
                reply = self._server.request("POST", "chat/completions", body)
                found = self._read(reply, joined, (time.perf_counter() - started) * 1000)
                return replace(found, adjustments=tuple(adjustments))
            except ModelError as error:
                error.adjustments = tuple(adjustments)
                if not isinstance(error, ModelBadReply) or not error.cause.startswith("HTTP 400"):
                    raise
                if len(body["messages"]) > 1 and _SYSTEM_REJECTED.search(error.cause):
                    body["messages"] = [{"role": "user", "content": joined}]
                    adjustments.append("system text moved into the prompt")
                elif "response_format" in body and _JSON_REJECTED.search(error.cause):
                    del body["response_format"]
                    adjustments.append("JSON mode dropped")
                else:
                    raise

    def _read(self, reply: Any, sent: str, latency_ms: float) -> LLMReply:
        try:
            choice = reply["choices"][0]
            text, finish = choice["message"].get("content"), choice.get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise self._server.bad_reply("the reply has no message") from None
        if finish == "content_filter":
            raise self._server.bad_reply("the server blocked the reply (content_filter)")
        if not isinstance(text, str) or not text.strip():
            raise self._server.bad_reply(
                "empty reply: the output limit was used up before any text; raise "
                "LLM_MAX_OUTPUT_TOKENS" if finish == "length" else f"empty reply ({finish})")
        usage = reply.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        return LLMReply(
            text=text, model=reply.get("model") or self.name,
            prompt_tokens=_count(usage.get("prompt_tokens"), sent),
            completion_tokens=_count(usage.get("completion_tokens"), text),
            latency_ms=latency_ms, finish_reason="length" if finish == "length" else "stop")

    def health(self) -> Health:
        """`GET {url}/v1/models` with a 5-second limit; also checks the model is listed.
        Never raises."""
        try:
            reply = self._server.request("GET", "models", timeout=HEALTH_TIMEOUT)
        except ModelError as error:
            return Health(self.name, self._server.address, False, error.cause)
        items = reply.get("data") if isinstance(reply, dict) else None
        served = [str(item.get("id")) for item in items if isinstance(item, dict)
                  ] if isinstance(items, list) else []
        if self.name in served:
            return Health(self.name, self._server.address, True)
        return Health(self.name, self._server.address, False,
                      f"the server does not list this model; it lists: {', '.join(served) or 'none'}")


def _count(reported: Any, text: str) -> int:
    return reported if type(reported) is int else estimate_tokens(text)
