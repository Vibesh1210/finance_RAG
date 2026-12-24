"""Our own model server: the in-process embedder and reranker, offered over HTTP.

    make serve-models                               both models on http://127.0.0.1:8001
    make serve-models PORT=8002 MODELS=reranker     only one of them

It runs on the GPU server; the laptop reaches it through an SSH tunnel with EMBED_URL and
RERANK_URL (both the same address if one server offers both). `HttpEmbedder` and `HttpReranker`
are the clients; `model_server.py` is their shared sending code, not a server.

    POST /v1/embeddings  {"model", "input": [text, ...], "sparse": true}
      -> {"data": [{"index": 0, "embedding": [1024 numbers],
                    "sparse_embedding": {"indices": [5, 901], "values": [0.21, 0.07]}}, ...]}
    POST /v1/rerank      {"model", "query", "documents": [text, ...]}
      -> {"results": [{"index": 0, "relevance_score": 0.93}, ...]}
    GET  /v1/models      -> {"data": [{"id": name}, ...]}

This is the OpenAI embeddings format plus two fields of our own. `sparse` (default false) asks
for the learned word weights, and `sparse_embedding` holds them: `values[i]` is the weight,
above zero, of the token with ID `indices[i]` in the model's vocabulary, counted from 0. Tokens
that are not listed weigh nothing, and a text without any gives two empty lists.

A text that is too long is refused, never cut: a silent cut would store a vector for only a
part of the text. THERE IS NO LOGIN, so it listens on this machine only unless told otherwise.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from us_rag.models.base import Embedder, ModelBadReply, ModelError, Reranker
from us_rag.models.in_process_embedder import InProcessEmbedder
from us_rag.models.in_process_reranker import InProcessReranker
from us_rag.settings import SettingsError, load_settings
from us_rag.tokens import count_tokens

MARKERS = 2  # tokens the embedder adds around every text


class EmbeddingsRequest(BaseModel):
    model: str
    input: list[str]
    sparse: bool = False


class RerankRequest(BaseModel):
    model: str
    query: str
    documents: list[str]


class _Refused(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def create_app(embedder: Embedder | None, reranker: Reranker | None, *, max_tokens: int = 2048,
               count: Callable[[str], int] = count_tokens) -> FastAPI:
    """None: that model is not served. `max_tokens` is the embedder's limit for one text; the
    reranker checks its own. The endpoints are plain `def`, so FastAPI runs them in threads."""
    app = FastAPI(title="US filings RAG: models")

    @app.exception_handler(_Refused)
    def refused(request: Request, error: _Refused) -> JSONResponse:
        return _error(error.status, str(error))

    @app.exception_handler(ModelError)
    def model_error(request: Request, error: ModelError) -> JSONResponse:
        return _error(400 if isinstance(error, ModelBadReply) else 503, error.cause)

    @app.get("/v1/models")
    def models() -> dict:
        return {"object": "list", "data": [{"id": m.name, "object": "model"}
                                           for m in (embedder, reranker) if m]}

    @app.post("/v1/embeddings")
    def embeddings(body: EmbeddingsRequest) -> JSONResponse:
        _check_model(embedder, "embedder", body.model)
        for i, text in enumerate(body.input):
            if (tokens := count(text) + MARKERS) > max_tokens:
                raise _Refused(400, f"text {i} has {tokens} tokens, over the limit of {max_tokens}")
        data = []
        for i, vector in enumerate(embedder.embed(body.input, sparse=body.sparse)):
            item = {"object": "embedding", "index": i, "embedding": vector.dense}
            if body.sparse:
                item["sparse_embedding"] = {"indices": list(vector.sparse),
                                            "values": list(vector.sparse.values())}
            data.append(item)
        return JSONResponse({"object": "list", "model": embedder.name, "data": data})

    @app.post("/v1/rerank")
    def rerank(body: RerankRequest) -> JSONResponse:
        _check_model(reranker, "reranker", body.model)
        scores = reranker.score(body.query, body.documents)
        return JSONResponse({"model": reranker.name, "results": [
            {"index": i, "relevance_score": s} for i, s in enumerate(scores)]})

    return app


def _check_model(model: Embedder | Reranker | None, role: str, wanted: str) -> None:
    if model is None:
        raise _Refused(404, f"no {role} is served here")
    if wanted != model.name:  # the caller would store the results under the wrong name
        raise _Refused(404, f"this server serves {model.name}, not {wanted}")


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message}}, status_code=status)


def main(argv: Sequence[str] | None = None) -> int:
    """Load the models, then listen. Model names, devices and limits come from the settings of
    the machine it runs on (EMBED_MODEL, US_RAG_EMBED_DEVICE, ...); the providers and URLs there
    are ignored, because this program is the server. What cannot load stops the start."""
    parser = argparse.ArgumentParser(description="Serve the embedder and the reranker over HTTP")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--models", choices=("both", "embedder", "reranker"), default="both")
    args = parser.parse_args(argv)
    embedder = reranker = None
    try:
        s = load_settings()
        if args.models != "reranker":
            embedder = InProcessEmbedder(model=s.embed_model, device=s.embed_device,
                                         max_tokens=s.embed_max_tokens, batch_size=s.embed_batch)
            print(f"loading {embedder.name}", flush=True)
            embedder.embed(["warm up"], sparse=True)
        if args.models != "embedder":
            reranker = InProcessReranker(model=s.rerank_model, device=s.rerank_device,
                                         max_tokens=s.rerank_max_tokens, batch_size=s.rerank_batch)
            print(f"loading {reranker.name}", flush=True)
            reranker.score("warm up", ["warm up"])
    except (ModelError, SettingsError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    app = create_app(embedder, reranker, max_tokens=s.embed_max_tokens,
                     count=lambda text: count_tokens(text, model=s.embed_model))
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
