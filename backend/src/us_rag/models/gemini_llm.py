"""STUB (engineer A): Gemini through the google-genai library. Used as the judge, and as the
working LLM while the GPU server is unreachable."""

from __future__ import annotations

from us_rag.models.base import Health, LLMReply


class GeminiLLM:
    """Wraps `google.genai.Client(api_key=...).models.generate_content`.

    complete() must pass system text as `system_instruction`, `json_mode` as
    response_mime_type="application/json", read token counts from `usage_metadata`, and map
    HTTP 429 to ModelQuotaExceeded WITHOUT retrying: the free tier allows few calls a day, and
    a retry spends another. Import google.genai inside the function. The key must never appear
    in an error message.
    """

    def __init__(self, *, model: str, api_key: str, timeout: float, max_output_tokens: int):
        self.name = model
        self._api_key, self._timeout = api_key, timeout
        self._max_output_tokens = max_output_tokens

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int | None = None,
                 temperature: float = 0.0, json_mode: bool = False) -> LLMReply:
        raise NotImplementedError("engineer A: GeminiLLM.complete")

    def health(self) -> Health:
        """Reports whether a key is configured. Makes NO call: a health check must not spend quota."""
        raise NotImplementedError("engineer A: GeminiLLM.health")
