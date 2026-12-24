"""Gemini through the google-genai library. It is the working LLM only if the settings select it,
and a second way to grade answers (`JUDGE=gemini`); by default a Claude Code agent grades."""

from __future__ import annotations

import time

from us_rag.models.base import (
    Health,
    LLMReply,
    ModelBadReply,
    ModelError,
    ModelQuotaExceeded,
    ModelTimeout,
    ModelUnavailable,
)
from us_rag.models.model_server import redact
from us_rag.tokens import estimate_tokens

_ADDRESS = "Gemini API"
_BY_STATUS = {429: ModelQuotaExceeded, 408: ModelTimeout, 504: ModelTimeout, 503: ModelUnavailable}


class GeminiLLM:
    """Wraps `google.genai.Client(api_key=...).models.generate_content`.

    One request per call, never retried, not even after HTTP 429: the free tier allows few
    calls a day, and a retry spends another. The key never appears in an error message.
    """

    def __init__(self, *, model: str, api_key: str, timeout: float, max_output_tokens: int):
        self.name = model
        self._api_key, self._timeout = api_key, timeout
        self._max_output_tokens = max_output_tokens

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int | None = None,
                 temperature: float = 0.0, json_mode: bool = False) -> LLMReply:
        if not self._api_key:
            raise self._error(ModelUnavailable, "GEMINI_API_KEY is not set")
        import httpx
        from google import genai
        from google.genai import errors, types

        started = time.perf_counter()
        try:
            client = genai.Client(api_key=self._api_key, http_options=types.HttpOptions(
                timeout=int(self._timeout * 1000),  # milliseconds
                retry_options=types.HttpRetryOptions(attempts=1)))
            reply = client.models.generate_content(
                model=self.name, contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system or None, temperature=temperature,
                    max_output_tokens=max_tokens or self._max_output_tokens,
                    response_mime_type="application/json" if json_mode else None))
        except errors.APIError as exc:
            kind = _BY_STATUS.get(exc.code, ModelBadReply)
            detail = " ".join(str(exc.message or exc.status or "").split())[:300]
            raise self._error(kind, f"HTTP {exc.code}: {detail}") from None
        except httpx.TimeoutException:
            raise self._error(ModelTimeout, f"no reply within {self._timeout:g} seconds") from None
        except (httpx.HTTPError, OSError) as exc:
            raise self._error(ModelUnavailable, f"cannot connect ({type(exc).__name__})") from None
        except ValueError as exc:  # raised by the library itself; its text may quote the request
            raise self._error(ModelBadReply, f"request failed ({type(exc).__name__})") from None
        return self._read(reply, f"{system}\n\n{prompt}" if system else prompt,
                          (time.perf_counter() - started) * 1000)

    def _read(self, reply, sent: str, latency_ms: float) -> LLMReply:
        if not reply.candidates:
            blocked = getattr(reply.prompt_feedback, "block_reason", None)
            raise self._error(ModelBadReply, f"no reply (prompt blocked: {_name(blocked)})")
        finish = _name(reply.candidates[0].finish_reason)
        if finish not in ("STOP", "MAX_TOKENS", "FINISH_REASON_UNSPECIFIED", "none"):
            raise self._error(ModelBadReply, f"the reply was stopped ({finish})")
        text = reply.text or ""
        if not text.strip():
            raise self._error(ModelBadReply, "empty reply: the output limit was used up before any "
                              "text; raise LLM_MAX_OUTPUT_TOKENS" if finish == "MAX_TOKENS"
                              else f"empty reply ({finish})")
        usage = reply.usage_metadata
        prompt_tokens = getattr(usage, "prompt_token_count", None)
        written = getattr(usage, "candidates_token_count", None)
        thinking = getattr(usage, "thoughts_token_count", None) or 0  # hidden, but counted
        return LLMReply(
            text=text, model=self.name,
            prompt_tokens=estimate_tokens(sent) if prompt_tokens is None else prompt_tokens,
            completion_tokens=(estimate_tokens(text) if written is None else written) + thinking,
            latency_ms=latency_ms, finish_reason="length" if finish == "MAX_TOKENS" else "stop")

    def _error(self, kind: type[ModelError], cause: str) -> ModelError:
        return kind(self.name, _ADDRESS, redact(cause, self._api_key))

    def health(self) -> Health:
        """Reports whether a key is configured. Makes NO call: a health check must not spend quota."""
        if self._api_key:
            return Health(self.name, _ADDRESS, True, "key configured; not contacted")
        return Health(self.name, _ADDRESS, False, "GEMINI_API_KEY is not set")


def _name(value) -> str:
    return getattr(value, "name", None) or str(value or "none")
