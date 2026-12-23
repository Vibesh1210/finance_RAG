"""The reranker on a model server, reached over HTTP."""

from __future__ import annotations

import math
from collections.abc import Sequence

from us_rag.models.base import Health, ModelError
from us_rag.models.http_embedder import HEALTH_TIMEOUT, ModelServer, in_input_order


class HttpReranker:
    """Calls `POST {url}/v1/rerank` with {"model", "query", "documents"}.

    Two reply shapes are accepted: {"results": [{"index", "relevance_score"}]} (vLLM) and
    [{"index", "score"}] (Text Embeddings Inference). Both arrive sorted by score, so the
    scores are put back into input order. A passage without a score raises ModelBadReply.
    """

    def __init__(self, *, url: str, model: str, timeout: float):
        self.name = model
        self._server = ModelServer(model=model, url=url, timeout=timeout)

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        return self._score(question, list(passages)) if passages else []

    def _score(self, question: str, passages: list[str],
               timeout: float | None = None) -> list[float]:
        reply = self._server.request(
            "POST", "rerank", {"model": self.name, "query": question, "documents": passages},
            timeout=timeout)
        items = reply.get("results") if isinstance(reply, dict) else reply
        scores = [item.get("relevance_score", item.get("score"))
                  for item in in_input_order(self._server, items, len(passages), "score")]
        if not all(type(s) in (int, float) and math.isfinite(s) for s in scores):
            raise self._server.bad_reply("a passage came back without a usable score")
        return [float(s) for s in scores]

    def health(self) -> Health:
        """Scores one tiny pair with a 5-second limit. Never raises."""
        try:
            self._score("health", ["health"], timeout=HEALTH_TIMEOUT)
        except ModelError as error:
            return Health(self.name, self._server.address, False, error.cause)
        return Health(self.name, self._server.address, True)
