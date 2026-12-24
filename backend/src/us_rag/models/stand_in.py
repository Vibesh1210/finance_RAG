"""Stand-in models: fake, instant and deterministic. Tests and gates use only these.

They are crude but not random: texts that share words get similar vectors and higher rerank
scores, so a test can tell a sensible ranking from a broken one.
"""

from __future__ import annotations

import math
import re
import zlib
from collections import Counter
from collections.abc import Callable, Sequence

from us_rag.models.base import (
    DENSE_DIMENSIONS,
    SPARSE_DIMENSIONS,
    Embedding,
    Health,
    LLMReply,
    ModelBadReply,
)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _slot(word: str, size: int) -> int:
    return zlib.crc32(word.encode()) % size  # not hash(): that differs between runs


class StandInEmbedder:
    """Each word adds 1 to one position of the vector; the vector is then normalised."""

    def __init__(self, *, identity: str = "stand-in", supports_sparse: bool = True,
                 error: Exception | None = None):
        self.name = "stand-in-embedder"
        self.identity = identity
        self.supports_sparse = supports_sparse
        self.error = error
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str], *, sparse: bool = False) -> list[Embedding]:
        self.calls.append(list(texts))
        if self.error:
            raise self.error
        if sparse:
            self.check_sparse()
        return [self._one(text, sparse) for text in texts]

    def check_sparse(self) -> None:
        if not self.supports_sparse:
            raise ModelBadReply(self.name, "in-process", "cannot produce sparse vectors")

    def _one(self, text: str, sparse: bool) -> Embedding:
        counts = Counter(_words(text)) or Counter({"": 1})
        dense = [0.0] * DENSE_DIMENSIONS
        for word, n in counts.items():
            dense[_slot(word, DENSE_DIMENSIONS)] += n
        length = math.sqrt(sum(v * v for v in dense))
        weights: dict[int, float] = {}
        for word, n in counts.items():
            slot = _slot(word, SPARSE_DIMENSIONS)
            weights[slot] = weights.get(slot, 0.0) + float(n)
        return Embedding([v / length for v in dense], weights if sparse else None)

    def health(self) -> Health:
        return Health(self.name, "in-process", self.error is None, str(self.error or ""))


class StandInReranker:
    """Score = the share of the question's words that appear in the passage."""

    def __init__(self, *, error: Exception | None = None):
        self.name = "stand-in-reranker"
        self.error = error

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        if self.error:
            raise self.error
        wanted = set(_words(question))
        return [len(wanted & set(_words(p))) / max(1, len(wanted)) for p in passages]

    def health(self) -> Health:
        return Health(self.name, "in-process", self.error is None, str(self.error or ""))


class StandInLLM:
    """Replies from a fixed list, in order, or from a function of the prompt. An exception in
    the list is raised instead of returned. Running out of replies is an error, so a test
    notices a call it did not expect. `prompts` keeps every prompt for assertions."""

    def __init__(self, replies: Sequence[str | Exception] | Callable[[str], str] = ()):
        self.name = "stand-in-llm"
        self._function = replies if callable(replies) else None
        self._replies = [] if callable(replies) else list(replies)
        self.prompts: list[str] = []
        self.systems: list[str | None] = []

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int | None = None,
                 temperature: float = 0.0, json_mode: bool = False) -> LLMReply:
        self.prompts.append(prompt)
        self.systems.append(system)
        if self._function:
            reply: str | Exception = self._function(prompt)
        elif self._replies:
            reply = self._replies.pop(0)
        else:
            raise AssertionError(f"StandInLLM got an unexpected call #{len(self.prompts)}")
        if isinstance(reply, Exception):
            raise reply
        return LLMReply(reply, self.name, len(_words(prompt)), len(_words(reply)), 0.0)

    def health(self) -> Health:
        return Health(self.name, "in-process", True)
