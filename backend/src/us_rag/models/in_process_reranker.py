"""STUB (engineer A): bge-reranker-v2-m3 running inside this process."""

from __future__ import annotations

from collections.abc import Sequence

from us_rag.models.base import Health


class InProcessReranker:
    """Wraps `sentence_transformers.CrossEncoder(model, device=..., max_length=max_tokens)`.

    score() must load the model on first use (once per process, behind a lock), import
    sentence_transformers inside the function, and return plain floats in input order.
    `max_tokens` covers the question plus the longest chunk (1,634 tokens), so nothing is cut.
    An import or load failure raises ModelUnavailable.
    """

    def __init__(self, *, model: str, device: str, max_tokens: int, batch_size: int):
        self.name = model
        self._device, self._max_tokens, self._batch = device, max_tokens, batch_size

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        raise NotImplementedError("engineer A: InProcessReranker.score")

    def health(self) -> Health:
        """Checks that the library is installed, without loading the weights."""
        raise NotImplementedError("engineer A: InProcessReranker.health")
