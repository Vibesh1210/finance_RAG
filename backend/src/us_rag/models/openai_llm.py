"""STUB (engineer A): any LLM behind an OpenAI-compatible server (vLLM, llama.cpp, Ollama)."""

from __future__ import annotations

from us_rag.models.base import Health, LLMReply


class OpenAICompatibleLLM:
    """Calls `POST {url}/chat/completions`; `url` already ends in /v1.

    complete() must:
    - send `system` as a system message when given. Some Gemma chat templates reject that
      role: on HTTP 400 naming it, retry once with the system text put before the prompt;
    - send "response_format": {"type": "json_object"} only when json_mode is true, and drop it
      and retry once if the server rejects it (JSON output is useful, not required);
    - send the Authorization header only when api_key is set;
    - fill LLMReply from `usage`; use tokens.estimate_tokens() when the server omits it;
    - map errors exactly as HttpEmbedder does; empty text raises ModelBadReply.
    The API key must never appear in an error message.
    """

    def __init__(self, *, url: str, model: str, timeout: float, max_output_tokens: int,
                 api_key: str | None = None):
        self.name = model
        self._url, self._timeout = url, timeout
        self._max_output_tokens, self._api_key = max_output_tokens, api_key

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int | None = None,
                 temperature: float = 0.0, json_mode: bool = False) -> LLMReply:
        raise NotImplementedError("engineer A: OpenAICompatibleLLM.complete")

    def health(self) -> Health:
        """`GET {url}/models` with a 5-second limit; also checks the model is listed. Never raises."""
        raise NotImplementedError("engineer A: OpenAICompatibleLLM.health")
