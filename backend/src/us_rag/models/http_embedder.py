"""The embedder on a model server, reached over HTTP."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from us_rag.models.base import (
    DENSE_DIMENSIONS,
    SPARSE_DIMENSIONS,
    Embedding,
    Health,
    ModelBadReply,
    ModelError,
)
from us_rag.models.model_server import HEALTH_TIMEOUT, ModelServer, in_input_order


class HttpEmbedder:
    """Calls `POST {url}/v1/embeddings`, the OpenAI embeddings format, which both vLLM and
    Text Embeddings Inference accept.

    A text that is too long must be refused by the server (vLLM's default), never cut: the
    client cannot see a silent cut.

    Sparse vectors need our own server, `serve_models.py`, which also describes the format:
    `"sparse": true` in the request, `"sparse_embedding"` in the reply. The field is sent only
    when sparse vectors are wanted, so dense vectors work with every server.
    """

    def __init__(self, *, url: str, model: str, max_tokens: int, timeout: float,
                 batch_size: int = 32):
        self.name = model
        self.identity = f"{model}/http/{max_tokens}/normalized"
        self._server = ModelServer(model=model, url=url, timeout=timeout)
        self._batch = batch_size

    def embed(self, texts: Sequence[str], *, sparse: bool = False) -> list[Embedding]:
        results: list[Embedding] = []
        for start in range(0, len(texts), self._batch):
            results += self._embed_batch(list(texts[start:start + self._batch]), sparse=sparse)
        return results

    def _embed_batch(self, texts: list[str], *, sparse: bool = False,
                     timeout: float | None = None) -> list[Embedding]:
        body = {"model": self.name, "input": texts} | ({"sparse": True} if sparse else {})
        reply = self._server.request("POST", "embeddings", body, timeout=timeout)
        items = reply.get("data") if isinstance(reply, dict) else None
        return [Embedding(self._normalised(item.get("embedding")),
                          self._weights(item.get("sparse_embedding")) if sparse else None)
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

    def _weights(self, sparse: Any) -> dict[int, float]:
        if sparse is None:
            raise self._server.bad_reply("the reply has no sparse vectors: the server does not offer"
                                         " them")
        indices, values = (sparse.get("indices"), sparse.get("values")) if isinstance(
            sparse, dict) else (None, None)
        if not (isinstance(indices, list) and isinstance(values, list)
                and len(indices) == len(values)
                and all(type(i) is int and 0 <= i < SPARSE_DIMENSIONS for i in indices)
                and len(set(indices)) == len(indices)
                and all(type(v) in (int, float) and 0 < v < math.inf for v in values)):
            raise self._server.bad_reply("a sparse vector is not a list of different token IDs and"
                                         " a list of as many weights above zero")
        return {i: float(v) for i, v in zip(indices, values)}

    def check_sparse(self) -> None:
        """Asks the server for one sparse vector."""
        try:
            self._embed_batch(["health"], sparse=True)
        except ModelBadReply as error:
            raise self._server.bad_reply(
                f"this server gives no sparse vectors ({error.cause}). `make serve-models` starts"
                " one that does") from None

    def health(self) -> Health:
        """Embeds the word "health" with a 5-second limit. Never raises."""
        try:
            self._embed_batch(["health"], timeout=HEALTH_TIMEOUT)
        except ModelError as error:
            return Health(self.name, self._server.address, False, error.cause)
        return Health(self.name, self._server.address, True)
