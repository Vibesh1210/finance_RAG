"""STUB (engineer A): the embedder on a model server, reached over HTTP."""

from __future__ import annotations

from collections.abc import Sequence

from us_rag.models.base import Embedding, Health


class HttpEmbedder:
    """Calls `POST {url}/v1/embeddings` (the OpenAI embeddings format, which both vLLM and
    Text Embeddings Inference accept) with {"model": model, "input": [texts]}.

    embed() must:
    - send at most `batch_size` texts per request and return results in input order;
    - normalise each vector to length 1, and raise ModelBadReply unless it has 1,024 numbers;
    - map connection failure -> ModelUnavailable (mention the SSH tunnel), time limit ->
      ModelTimeout, HTTP 429 -> ModelQuotaExceeded, any other non-200 -> ModelBadReply;
    - never let the server shorten a text silently: treat its "too long" reply as ModelBadReply.
    `supports_sparse` stays False until the server's sparse output is verified (R1_lld §2, V1);
    embed(sparse=True) then raises ModelBadReply.
    """

    supports_sparse = False

    def __init__(self, *, url: str, model: str, max_tokens: int, timeout: float,
                 batch_size: int = 32):
        self.name = model
        self.identity = f"{model}/http/{max_tokens}/normalized"
        self._url, self._timeout, self._batch = url, timeout, batch_size

    def embed(self, texts: Sequence[str], *, sparse: bool = False) -> list[Embedding]:
        raise NotImplementedError("engineer A: HttpEmbedder.embed")

    def health(self) -> Health:
        """Embeds the word "health" with a 5-second limit. Never raises."""
        raise NotImplementedError("engineer A: HttpEmbedder.health")
