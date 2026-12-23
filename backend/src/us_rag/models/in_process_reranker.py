"""bge-reranker-v2-m3 running inside this process."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from functools import lru_cache

from us_rag.models.base import Health, ModelBadReply, ModelError, ModelUnavailable

_LOCK = threading.Lock()  # one load and one scoring run at a time: memory is short


@lru_cache(maxsize=1)
def load_cross_encoder(model: str, device: str, max_tokens: int):
    """The loaded model, once per process."""
    from sentence_transformers import CrossEncoder  # heavy import, on purpose

    from us_rag.models.process_lock import hold_model_lock

    hold_model_lock(model)  # 8 GB laptop: one process at a time holds a real model
    return CrossEncoder(model, device=device, max_length=max_tokens)


class InProcessReranker:
    """Wraps `sentence_transformers.CrossEncoder`, which reads question and passage together
    and returns one score between 0 and 1.

    `max_tokens` covers the question plus the longest chunk (1,634 tokens). The library would
    silently cut a longer pair and judge only its first part, so the pairs are measured first
    and one that does not fit raises ModelBadReply.
    """

    def __init__(self, *, model: str, device: str, max_tokens: int, batch_size: int):
        self.name = model
        self._device, self._max_tokens, self._batch = device, max_tokens, batch_size

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []
        with _LOCK:
            try:
                model = load_cross_encoder(self.name, self._device, self._max_tokens)
            except ModelError:
                raise
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                raise ModelUnavailable(self.name, "in-process", f"cannot load: {exc}") from exc
            self._check_lengths(model, question, passages)
            try:
                scores = model.predict([(question, p) for p in passages],
                                       batch_size=self._batch, show_progress_bar=False)
            except RuntimeError as exc:  # for example, the device is out of memory
                raise ModelUnavailable(self.name, "in-process", f"scoring failed: {exc}") from exc
        return [float(s) for s in scores]

    def _check_lengths(self, model, question: str, passages: Sequence[str]) -> None:
        ids = model.tokenizer([question] * len(passages), list(passages),
                              truncation=False, verbose=False)["input_ids"]
        longest = max(map(len, ids))
        if longest > self._max_tokens:
            raise ModelBadReply(
                self.name, "in-process",
                f"question and passage together have {longest} tokens, over the limit of "
                f"{self._max_tokens}; raise RERANK_MAX_TOKENS (this model reads up to 8192)")

    def health(self) -> Health:
        """Checks that the library is installed, without loading the weights."""
        from importlib.util import find_spec

        try:
            ok = find_spec("sentence_transformers") is not None
        except ValueError:  # a half-imported module
            ok = False
        return Health(self.name, "in-process", ok, "" if ok else "run `uv sync --group embed`")
