"""The embedder on a model server, reached over HTTP."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from us_rag.models.base import DENSE_DIMENSIONS, Embedding, Health, ModelError
from us_rag.models.model_server import HEALTH_TIMEOUT, ModelServer, in_input_order


class HttpEmbedder:
    """Calls `POST {url}/v1/embeddings`, the OpenAI embeddings format, which both vLLM and
    Text Embeddings Inference accept.

    A text that is too long must be refused by the server (vLLM's default), never cut: the
    client cannot see a silent cut. `supports_sparse` stays False until the server's sparse
    output is verified (HLD V1).
    """

    supports_sparse = False

    def __init__(self, *, url: str, model: str, max_tokens: int, timeout: float,
                 batch_size: int = 32):
        self.name = model
        self.identity = f"{model}/http/{max_tokens}/normalized"
        self._server = ModelServer(model=model, url=url, timeout=timeout)
        self._batch = batch_size

    def embed(self, texts: Sequence[str], *, sparse: bool = False) -> list[Embedding]:
        if sparse:
            raise self._server.bad_reply("sparse vectors are not available over HTTP")
        results: list[Embedding] = []
        for start in range(0, len(texts), self._batch):
            results += self._embed_batch(list(texts[start:start + self._batch]))
        return results

    def _embed_batch(self, texts: list[str], timeout: float | None = None) -> list[Embedding]:
        reply = self._server.request("POST", "embeddings", {"model": self.name, "input": texts},
                                     timeout=timeout)
        items = reply.get("data") if isinstance(reply, dict) else None
        return [Embedding(self._normalised(item.get("embedding")))
                for item in in_input_order(self._server, items, len(texts), "vector")]

    def _normalised(self, vector: Any) -> list[float]:
        if not isinstance(vector, list) or len(vector) != DENSE_DIMENSIONS:
            size = len(vector) if isinstance(vector, list) else "no"
            raise self._server.bad_reply(f"a vector has {size} numbers, not {DENSE_DIMENSIONS}")
        try:
            length = math.sqrt(math.fsum(v * v for v in vector))
        except (TypeError, ValueError, OverflowError):
            length = math.nan
        if not math.isfinite(length) or length == 0:
            raise self._server.bad_reply("a vector is all zeros or not made of numbers")
        return [v / length for v in vector]

    def health(self) -> Health:
        """Embeds the word "health" with a 5-second limit. Never raises."""
        try:
            self._embed_batch(["health"], timeout=HEALTH_TIMEOUT)
        except ModelError as error:
            return Health(self.name, self._server.address, False, error.cause)
        return Health(self.name, self._server.address, True)
