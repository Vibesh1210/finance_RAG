"""The embedder on a model server, reached over HTTP; and `ModelServer`, the one place that
sends HTTP requests to model servers (the reranker and LLM clients use it too)."""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit

import httpx

from us_rag.models.base import (
    DENSE_DIMENSIONS,
    Embedding,
    Health,
    ModelBadReply,
    ModelError,
    ModelQuotaExceeded,
    ModelTimeout,
    ModelUnavailable,
)

HEALTH_TIMEOUT = 5.0  # seconds
TRANSPORT: httpx.BaseTransport | None = None  # tests put an httpx.MockTransport here


class ModelServer:
    """One server: sends JSON, returns JSON, and turns every failure into a ModelError.

    Messages never contain the API key or a password written in the URL. Texts of library
    exceptions are left out (only their type is named), because some quote request headers;
    `from None` keeps them out of tracebacks as well.
    """

    def __init__(self, *, model: str, url: str, timeout: float, api_key: str | None = None):
        self.model, self.timeout = model, timeout
        self._api_key = api_key
        # the settings file says "no /v1 at the end", many servers' own docs say the opposite
        self._root = (url or "").rstrip("/").removesuffix("/v1").rstrip("/")
        self.address = _without_password(self._root)

    def request(self, method: str, path: str, body: dict | None = None, *,
                timeout: float | None = None) -> Any:
        """The decoded reply to `{method} {url}/v1/{path}`. One request, never retried."""
        limit = timeout or self.timeout
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            with httpx.Client(transport=TRANSPORT, timeout=limit) as client:
                reply = client.request(method, f"{self._root}/v1/{path}", json=body,
                                       headers=headers)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise self._error(ModelUnavailable, f"cannot connect ({type(exc).__name__}); is the "
                              "server running and the SSH tunnel open?") from None
        except httpx.TimeoutException:
            raise self._error(ModelTimeout, f"no reply within {limit:g} seconds") from None
        except (httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            raise self._error(ModelUnavailable, f"connection failed ({type(exc).__name__}); is "
                              "the server running behind the SSH tunnel?") from None
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
            raise self._error(ModelUnavailable, f"cannot send the request ({type(exc).__name__});"
                              " check the URL and the key in the settings") from None
        if reply.status_code != 200:
            kind = ModelQuotaExceeded if reply.status_code == 429 else ModelBadReply
            detail = _error_text(reply)
            raise self._error(kind, f"HTTP {reply.status_code}" + (f": {detail}" if detail else ""))
        try:
            return reply.json()
        except ValueError:
            raise self.bad_reply("the reply is not JSON") from None

    def bad_reply(self, cause: str) -> ModelBadReply:
        return self._error(ModelBadReply, cause)

    def _error(self, kind: type[ModelError], cause: str) -> ModelError:
        return kind(self.model, self.address, redact(cause, self._api_key))


def redact(text: str, secret: str | None) -> str:
    return text.replace(secret, "[key]") if secret else text


def _without_password(url: str) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return "(malformed URL)"
    return parts._replace(netloc=parts.netloc.rpartition("@")[2]).geturl()


def _error_text(reply: httpx.Response) -> str:
    """The server's own explanation, whichever common shape it uses."""
    try:
        body = reply.json()
    except ValueError:
        body = reply.text
    if isinstance(body, dict):
        body = body.get("error") or body.get("message") or body.get("detail") or body
    if isinstance(body, dict):
        body = body.get("message") or body
    text = body if isinstance(body, str) else json.dumps(body)
    return " ".join(text.split())[:300]


def in_input_order(server: ModelServer, items: Any, count: int, what: str) -> list[dict]:
    """`items` put back into input order. Each must carry an "index", and every index from 0
    to count-1 must appear exactly once: otherwise results would land on the wrong text."""
    found: dict[int, dict] = {}
    if not isinstance(items, list):
        raise server.bad_reply(f"the reply has no list of {what}s")
    for item in items:
        index = item.get("index") if isinstance(item, dict) else None
        if type(index) is not int or not 0 <= index < count or index in found:
            raise server.bad_reply(f"the reply has a {what} with a missing, unknown or repeated index")
        found[index] = item
    if len(found) != count:
        raise server.bad_reply(f"the reply has {len(found)} {what}s for {count} texts")
    return [found[i] for i in range(count)]


class HttpEmbedder:
    """Calls `POST {url}/v1/embeddings`, the OpenAI embeddings format, which both vLLM and
    Text Embeddings Inference accept.

    A text that is too long must be refused by the server (vLLM's default), never cut: the
    client cannot see a silent cut. `supports_sparse` stays False until the server's sparse
    output is verified (HLD V1).
    """

    supports_sparse = False

    def __init__(self, *, url: str, model: str, max_tokens: int, timeout: float,
                 batch_size: int = 32):
        self.name = model
        self.identity = f"{model}/http/{max_tokens}/normalized"
        self._server = ModelServer(model=model, url=url, timeout=timeout)
        self._batch = batch_size

    def embed(self, texts: Sequence[str], *, sparse: bool = False) -> list[Embedding]:
        if sparse:
            raise self._server.bad_reply("sparse vectors are not available over HTTP")
        results: list[Embedding] = []
        for start in range(0, len(texts), self._batch):
            results += self._embed_batch(list(texts[start:start + self._batch]))
        return results

    def _embed_batch(self, texts: list[str], timeout: float | None = None) -> list[Embedding]:
        reply = self._server.request("POST", "embeddings", {"model": self.name, "input": texts},
                                     timeout=timeout)
        items = reply.get("data") if isinstance(reply, dict) else None
        return [Embedding(self._normalised(item.get("embedding")))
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

    def health(self) -> Health:
        """Embeds the word "health" with a 5-second limit. Never raises."""
        try:
            self._embed_batch(["health"], timeout=HEALTH_TIMEOUT)
        except ModelError as error:
            return Health(self.name, self._server.address, False, error.cause)
        return Health(self.name, self._server.address, True)
