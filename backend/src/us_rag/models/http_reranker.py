"""STUB (engineer A): the reranker on a model server, reached over HTTP."""

from __future__ import annotations

from collections.abc import Sequence

from us_rag.models.base import Health


class HttpReranker:
    """Calls `POST {url}/v1/rerank` with {"model", "query", "documents"}.

    score() must:
    - accept both reply shapes: {"results": [{"index", "relevance_score"}]} (vLLM) and
      [{"index", "score"}] (Text Embeddings Inference), which arrive sorted by score, and put
      the scores back into input order;
    - raise ModelBadReply if any passage has no score;
    - map errors exactly as HttpEmbedder does.
    """

    def __init__(self, *, url: str, model: str, timeout: float):
        self.name = model
        self._url, self._timeout = url, timeout

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        raise NotImplementedError("engineer A: HttpReranker.score")

    def health(self) -> Health:
        """Scores one tiny pair with a 5-second limit. Never raises."""
        raise NotImplementedError("engineer A: HttpReranker.health")
