"""The contract between our HTTP clients and our model server: the real clients talk to the real
server over a local socket. Only the models behind the server are stand-ins."""

from __future__ import annotations

import time
from dataclasses import replace
from datetime import date

import httpx
import pytest
from fastapi import FastAPI
from local_server import running

from us_rag.configurations import get_configuration
from us_rag.ingest.chunksets import build_chunk_set
from us_rag.models import model_server, serve_models
from us_rag.models.base import ModelBadReply, ModelSet, ModelUnavailable
from us_rag.models.http_embedder import HttpEmbedder
from us_rag.models.http_reranker import HttpReranker
from us_rag.models.serve_models import create_app
from us_rag.models.stand_in import StandInEmbedder, StandInReranker
from us_rag.query.stages.search import search
from us_rag.query.stages.types import QuestionContext, SearchQuery
from us_rag.settings import Settings
from us_rag.store.chunksets import find_chunk_set
from us_rag.trace import Trace

TEXTS = ["supply chain risk", "net income grew", "risk risk"]


def _app(embedder=None, reranker=None, **options) -> FastAPI:
    return create_app(embedder or StandInEmbedder(), reranker or StandInReranker(),
                      **{"max_tokens": 50, "count": lambda text: len(text.split())} | options)


@pytest.fixture(scope="module")
def address():
    with running(_app()) as url:
        yield url


def _embedder(url: str, **options) -> HttpEmbedder:
    return HttpEmbedder(**{"url": url, "model": "stand-in-embedder", "max_tokens": 50,
                           "timeout": 10.0} | options)


def _reranker(url: str, **options) -> HttpReranker:
    return HttpReranker(**{"url": url, "model": "stand-in-reranker", "timeout": 10.0} | options)


# ---- client and server agree ----


@pytest.mark.parametrize("sparse", [False, True])
def test_vectors_over_http_are_the_models_own(address, sparse):
    found = _embedder(address, batch_size=2).embed(TEXTS, sparse=sparse)
    own = StandInEmbedder().embed(TEXTS, sparse=sparse)
    assert [e.dense for e in found] == [pytest.approx(e.dense) for e in own]
    assert [e.sparse for e in found] == [e.sparse for e in own]  # None each time if not asked for


def test_a_text_without_any_word_weight_gives_an_empty_vector_and_not_a_missing_one():
    class NoWeights(StandInEmbedder):
        def embed(self, texts, *, sparse=False):
            return [replace(e, sparse={}) for e in super().embed(texts, sparse=sparse)]

    with running(_app(NoWeights())) as url:
        assert _embedder(url).embed(["the"], sparse=True)[0].sparse == {}


def test_scores_over_http_are_the_models_own(address):
    passages = ["net income", "supply risk grew", "risk"]
    found = _reranker(address).score("supply risk", passages)
    assert found == StandInReranker().score("supply risk", passages) == [0.0, 1.0, 0.5]


def test_health_and_the_sparse_check_pass(address):
    assert _embedder(address).health().ok and _reranker(address).health().ok
    _embedder(address).check_sparse()
    served = httpx.get(f"{address}/v1/models").json()["data"]
    assert [m["id"] for m in served] == ["stand-in-embedder", "stand-in-reranker"]


# ---- one connection for many requests ----


@pytest.fixture
def ports():
    """Where each request came from: a connection keeps its port, a new one gets another."""
    return []


def _noting(ports: list[int]) -> FastAPI:
    app = _app()

    @app.middleware("http")
    async def note(request, call_next):
        ports.append(request.client.port)
        return await call_next(request)

    return app


def test_requests_of_one_client_share_a_connection(ports):
    """Through a tunnel a new connection costs more time than the model needs for a question."""
    with running(_noting(ports)) as url:
        embedder = _embedder(url, batch_size=1)
        embedder.embed(TEXTS)
        embedder.embed(TEXTS)
    assert len(ports) == 6 and len(set(ports)) == 1


def test_an_idle_connection_is_dropped_before_the_server_closes_it(ports, monkeypatch):
    """Otherwise a request could be sent just when the server hangs up, and fail."""
    assert model_server.IDLE_LIMIT < 5  # seconds; the default of uvicorn, which vLLM uses as well
    monkeypatch.setattr(model_server, "IDLE_LIMIT", 0.05)
    with running(_noting(ports)) as url:
        embedder = _embedder(url)
        embedder.embed(["x"])
        time.sleep(0.1)
        embedder.embed(["x"])
    assert len(set(ports)) == 2


# ---- the server refuses, and the client says why ----


def test_another_model_name_is_refused(address):
    """Its vectors would be stored under the wrong name."""
    with pytest.raises(ModelBadReply, match="HTTP 404.*serves stand-in-embedder, not bge"):
        _embedder(address, model="bge").embed(["x"])
    with pytest.raises(ModelBadReply, match="HTTP 404.*serves stand-in-reranker, not bge"):
        _reranker(address, model="bge").score("x", ["y"])


def test_a_text_over_the_limit_is_refused_and_not_cut(address):
    assert _embedder(address).embed(["word " * 48])  # the model adds two markers: exactly 50
    with pytest.raises(ModelBadReply, match="HTTP 400: text 1 has 51 tokens, over the limit of 50"):
        _embedder(address).embed(["short", "word " * 49])


def test_a_model_that_is_not_served_is_named():
    with running(create_app(None, StandInReranker())) as url:
        with pytest.raises(ModelBadReply, match="HTTP 404: no embedder is served here"):
            _embedder(url).embed(["x"])
        assert not _embedder(url).health().ok and _reranker(url).health().ok


def test_a_model_failure_reaches_the_client():
    broken = ModelUnavailable("m", "in-process", "out of memory")
    with running(_app(StandInEmbedder(error=broken), StandInReranker(error=broken))) as url:
        with pytest.raises(ModelBadReply, match="HTTP 503: out of memory"):
            _embedder(url).embed(["x"])
        with pytest.raises(ModelBadReply, match="HTTP 503: out of memory"):
            _reranker(url).score("x", ["y"])


# ---- the index and the search, over HTTP ----


def _dense_only_app() -> FastAPI:
    """A server that ignores the fields it does not know, as many do."""
    app = FastAPI()

    @app.post("/v1/embeddings")
    def embeddings(body: dict) -> dict:
        return {"data": [{"index": i, "embedding": e.dense}
                         for i, e in enumerate(StandInEmbedder().embed(body["input"]))]}

    return app


@pytest.fixture
def corpus(conn, stand_in_chunks, monkeypatch):
    chunks = {text: stand_in_chunks("AAPL", "Item 1A", text) for text in TEXTS}
    monkeypatch.setattr(conn, "commit", lambda: None)  # the test database stays clean
    return chunks


def _search(conn, embedder) -> list[tuple[str, int | None]]:
    as_of = date(2026, 3, 1)
    context = QuestionContext(
        conn=conn, question="risk", as_of=as_of, settings=Settings(),
        configuration=get_configuration("keyword_learned_sparse"),
        models=ModelSet(embedder=embedder), trace=Trace("risk", as_of))
    return [(c.text, c.keyword_rank) for c in search(context, [SearchQuery("risk")])]


def test_a_sparse_index_is_built_and_searched_over_http(conn, corpus, address):
    embedder = _embedder(address)
    made = build_chunk_set(conn, "standard", embedder, sparse=True)
    assert (made.embedder_identity, made.status, made.has_sparse, made.chunk_count) == (
        "stand-in-embedder/http/50/normalized", "complete", True, 3)
    assert dict(_search(conn, embedder)) == {
        "risk risk": 1, "supply chain risk": 2, "net income grew": None}


def test_a_server_without_sparse_vectors_stops_the_build_before_any_work(conn, corpus):
    with running(_dense_only_app()) as url:
        embedder = _embedder(url)
        assert embedder.health().ok  # it is a good server for everything else
        with pytest.raises(ModelBadReply, match="no sparse vectors.*make serve-models"):
            build_chunk_set(conn, "standard", embedder, sparse=True)
        assert find_chunk_set(conn, "standard", embedder.identity) is None


def test_a_server_that_loses_sparse_vectors_stops_the_search(conn, corpus, address):
    build_chunk_set(conn, "standard", _embedder(address), sparse=True)
    with running(_dense_only_app()) as url, pytest.raises(ModelBadReply, match="no sparse vectors"):
        _search(conn, _embedder(url))


# ---- the command ----


def test_main_loads_the_models_before_it_listens(monkeypatch):
    embedder, seen = StandInEmbedder(), {}
    monkeypatch.setattr(serve_models, "load_settings", Settings)
    monkeypatch.setattr(serve_models, "InProcessEmbedder", lambda **options: embedder)
    monkeypatch.setattr(serve_models, "InProcessReranker", lambda **options: StandInReranker())
    monkeypatch.setattr(serve_models.uvicorn, "run",
                        lambda app, **options: seen.update(options, loaded=len(embedder.calls)))
    assert serve_models.main(["--port", "8009"]) == 0
    assert seen == {"host": "127.0.0.1", "port": 8009, "loaded": 1}


def test_main_does_not_listen_with_a_model_that_cannot_load(monkeypatch, capsys):
    broken = StandInEmbedder(error=ModelUnavailable("bge", "in-process", "cannot load: no file"))
    monkeypatch.setattr(serve_models, "load_settings", Settings)
    monkeypatch.setattr(serve_models, "InProcessEmbedder", lambda **options: broken)
    monkeypatch.setattr(serve_models.uvicorn, "run", None)  # calling it would fail
    assert serve_models.main(["--models", "embedder"]) == 1
    assert "cannot load" in capsys.readouterr().err
