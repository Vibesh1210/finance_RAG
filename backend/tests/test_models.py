"""Model gateway: stand-ins and the factory. No model is loaded and nothing is contacted."""

from __future__ import annotations

import math

import pytest

from us_rag.models.base import DENSE_DIMENSIONS, SPARSE_DIMENSIONS, ModelBadReply, ModelTimeout
from us_rag.models.factory import build_models
from us_rag.models.gemini_llm import GeminiLLM
from us_rag.models.http_embedder import HttpEmbedder
from us_rag.models.http_reranker import HttpReranker
from us_rag.models.in_process_embedder import InProcessEmbedder
from us_rag.models.in_process_reranker import InProcessReranker
from us_rag.models.openai_llm import OpenAICompatibleLLM
from us_rag.models.stand_in import StandInEmbedder, StandInLLM, StandInReranker
from us_rag.settings import Settings
from us_rag.tokens import estimate_tokens


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def test_stand_in_embedder_is_normalised_repeatable_and_sensible():
    model = StandInEmbedder()
    query, near, far = model.embed(["supply chain risk", "risk in the supply chain", "net income"])
    assert len(query.dense) == DENSE_DIMENSIONS
    assert math.isclose(_dot(query.dense, query.dense), 1.0)
    assert _dot(query.dense, near.dense) > _dot(query.dense, far.dense)
    assert model.embed(["supply chain risk"])[0] == query
    assert query.sparse is None


def test_stand_in_sparse_vectors_are_in_range_and_never_silently_missing():
    sparse = StandInEmbedder().embed(["cost cost risk"], sparse=True)[0].sparse
    assert sorted(sparse.values()) == [1.0, 2.0]
    assert all(0 <= i < SPARSE_DIMENSIONS for i in sparse)
    with pytest.raises(ModelBadReply):
        StandInEmbedder(supports_sparse=False).embed(["x"], sparse=True)


def test_stand_in_reranker_prefers_shared_words():
    assert StandInReranker().score("supply risk", ["net income", "supply risk grew"]) == [0.0, 1.0]


def test_stand_in_llm_replies_in_order_raises_and_records():
    llm = StandInLLM(["first", ModelTimeout("m", "a", "slow")])
    assert llm.complete("one two").text == "first"
    with pytest.raises(ModelTimeout):
        llm.complete("again")
    with pytest.raises(AssertionError, match="unexpected call #3"):
        llm.complete("too many")
    assert llm.prompts == ["one two", "again", "too many"]


def test_factory_defaults_to_in_process_with_no_llm():
    models = build_models(Settings.from_env({}))
    assert isinstance(models.embedder, InProcessEmbedder)
    assert models.reranker is None and models.llm is None and models.judge is None
    assert models.names()["embedder"] == "BAAI/bge-m3/in-process/2048/normalized"


def test_moving_to_servers_is_a_settings_change_only():
    models = build_models(Settings.from_env({
        "EMBED_URL": "http://localhost:1", "RERANK_URL": "http://localhost:2",
        "LLM_URL": "http://localhost:3/v1", "LLM_MODEL": "gemma",
    }))
    assert isinstance(models.embedder, HttpEmbedder)
    assert isinstance(models.reranker, HttpReranker)
    assert isinstance(models.llm, OpenAICompatibleLLM)


def test_tonight_settings_in_process_reranker_and_gemini():
    models = build_models(Settings.from_env({
        "RERANK_PROVIDER": "in_process", "LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k",
    }))
    assert isinstance(models.reranker, InProcessReranker)
    assert isinstance(models.llm, GeminiLLM) and isinstance(models.judge, GeminiLLM)


def test_server_and_in_process_vectors_have_different_identities():
    http = HttpEmbedder(url="http://x", model="BAAI/bge-m3", max_tokens=2048, timeout=1)
    assert http.identity != InProcessEmbedder().identity


def test_token_estimate_is_on_the_high_side():
    assert estimate_tokens("") == 1
    assert estimate_tokens("a" * 4170) > 1000  # about 1,000 real tokens


def test_in_process_sparse_vectors_from_a_tiny_model(monkeypatch):
    """Order is kept across batches, padding and special tokens are left out, and a repeated
    token keeps its highest weight. Needs torch, so CI skips it."""
    torch = pytest.importorskip("torch")
    import us_rag.models.in_process_embedder as module

    class TinyModel:  # token = number in the text; its weight = its position + 1
        class tokenizer:
            all_special_ids = [0]

        def eval(self):
            return self

        def preprocess(self, texts):
            rows = [[0, *map(int, t.split())] for t in texts]
            width = max(map(len, rows))
            return {"input_ids": torch.tensor([r + [9] * (width - len(r)) for r in rows]),
                    "attention_mask": torch.tensor(
                        [[1] * len(r) + [0] * (width - len(r)) for r in rows])}

        def forward(self, features):
            rows, width = features["input_ids"].shape
            states = torch.arange(1.0, width + 1).repeat(rows, 1).unsqueeze(-1)
            return {"token_embeddings": states, "sentence_embedding": torch.full((rows, 2), 3.0)}

    monkeypatch.setattr(module, "load_sentence_transformer", lambda *a: TinyModel())
    monkeypatch.setattr(module, "_load_sparse_layer", lambda *a: torch.nn.Identity())
    embedder = module.InProcessEmbedder(batch_size=2)
    long, short, middle = embedder.embed(["5 6 5 7", "8", "5 6"], sparse=True)
    assert long.sparse == {5: 4.0, 6: 3.0, 7: 5.0}
    assert short.sparse == {8: 2.0} and middle.sparse == {5: 2.0, 6: 3.0}
    assert sum(x * x for x in short.dense) == pytest.approx(1.0)
