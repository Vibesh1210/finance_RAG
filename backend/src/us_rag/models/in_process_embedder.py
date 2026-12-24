"""bge-m3 running inside this process: today's embedder behind the gateway interface.

Dense vectors come from the same sentence-transformers call that built the stored chunks
(ADR-0011), so they can be compared with them. Sparse vectors are the model's own learned
keyword weights: a small extra layer (`sparse_linear.pt`, published with the model) turns
each token's hidden state into one weight, and a token that occurs several times keeps its
highest. sentence-transformers does not apply that layer, so it is applied here.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from functools import lru_cache

from us_rag.models.base import Embedding, Health, ModelBadReply, ModelUnavailable

_LOCK = threading.Lock()  # one encode at a time: the model does not fit in memory twice


@lru_cache(maxsize=1)
def load_sentence_transformer(model: str, device: str, max_tokens: int):
    """The loaded model, once per process and shared with `query/retrieve.py`."""
    from sentence_transformers import SentenceTransformer  # heavy import, on purpose

    from us_rag.models.process_lock import hold_model_lock

    hold_model_lock(model)  # 8 GB laptop: one process at a time holds a real model
    loaded = SentenceTransformer(model, device=device)
    loaded.max_seq_length = max_tokens
    return loaded


@lru_cache(maxsize=1)
def _load_sparse_layer(model: str, device: str):
    import torch
    from huggingface_hub import hf_hub_download

    state = torch.load(hf_hub_download(model, "sparse_linear.pt"), map_location=device,
                       weights_only=True)
    layer = torch.nn.Linear(state["weight"].shape[1], 1)
    layer.load_state_dict(state)
    return layer.to(device).eval()


class InProcessEmbedder:
    def __init__(self, *, model: str = "BAAI/bge-m3", device: str = "cpu",
                 max_tokens: int = 2048, batch_size: int = 8):
        self.name = model
        self.identity = f"{model}/in-process/{max_tokens}/normalized"
        self._device, self._max_tokens, self._batch = device, max_tokens, batch_size

    def embed(self, texts: Sequence[str], *, sparse: bool = False) -> list[Embedding]:
        if not texts:
            return []
        with _LOCK:
            try:
                model = load_sentence_transformer(self.name, self._device, self._max_tokens)
                layer = _load_sparse_layer(self.name, self._device) if sparse else None
            except (ImportError, OSError) as exc:
                raise ModelUnavailable(self.name, "in-process", f"cannot load: {exc}") from exc
            if layer is None:
                vectors = model.encode(list(texts), batch_size=self._batch,
                                       normalize_embeddings=True, show_progress_bar=False)
                return [Embedding([float(v) for v in vector]) for vector in vectors]
            return self._dense_and_sparse(model, layer, list(texts))

    def _dense_and_sparse(self, model, layer, texts: list[str]) -> list[Embedding]:
        """One pass through the model gives both. It is run directly because
        `encode(output_value=None)` of sentence-transformers 5.6 fails on text input."""
        import torch

        special = set(model.tokenizer.all_special_ids)
        results: list[Embedding | None] = [None] * len(texts)
        # texts of similar length together: a batch is padded to its longest text
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        model.eval()
        for start in range(0, len(order), self._batch):
            batch = order[start:start + self._batch]
            features = model.preprocess([texts[i] for i in batch])
            features = {k: v.to(self._device) if hasattr(v, "to") else v
                        for k, v in features.items()}
            ids, mask = features["input_ids"], features["attention_mask"]
            with torch.no_grad():
                out = model.forward(features)
                states = out["token_embeddings"].float()
                if states.shape[:2] != ids.shape:
                    raise ModelBadReply(self.name, "in-process", "tokens and hidden states differ")
                weights = torch.relu(layer(states)).squeeze(-1)
                dense = torch.nn.functional.normalize(out["sentence_embedding"].float(), dim=1)
            for row, index in enumerate(batch):
                used = mask[row].bool()
                results[index] = Embedding(
                    dense[row].tolist(),
                    _highest_weights(ids[row][used].tolist(), weights[row][used].tolist(), special))
        return results

    def check_sparse(self) -> None:
        """Always possible: the layer is published with the model and loaded with it."""

    def health(self) -> Health:
        """Checks that the library is installed, without loading 2 GB of weights."""
        from importlib.util import find_spec

        ok = find_spec("sentence_transformers") is not None
        return Health(self.name, "in-process", ok,
                      "" if ok else "run `uv sync --group embed`")


def _highest_weights(ids: list[int], weights: list[float], special: set[int]) -> dict[int, float]:
    best: dict[int, float] = {}
    for token, weight in zip(ids, weights):
        if weight > 0 and token not in special and weight > best.get(token, 0.0):
            best[token] = weight
    return best
