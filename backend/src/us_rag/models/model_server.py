"""`ModelServer`: the one place that sends HTTP requests to model servers. The embedder,
reranker and LLM clients all use it."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit

import httpx

from us_rag.models.base import (
    ModelBadReply,
    ModelError,
    ModelQuotaExceeded,
    ModelTimeout,
    ModelUnavailable,
)

HEALTH_TIMEOUT = 5.0  # seconds
# An idle connection is dropped after this many seconds. It must be less than the 5 after which the
# servers (uvicorn, and vLLM on top of it) hang up, or a request could meet a closing connection.
IDLE_LIMIT = 4.0
TRANSPORT: httpx.BaseTransport | None = None  # tests put an httpx.MockTransport here


class ModelServer:
    """One server: sends JSON, returns JSON, and turns every failure into a ModelError.

    Messages never contain the API key or a password written in the URL. Texts of library
    exceptions are left out (only their type is named), because some quote request headers;
    `from None` keeps them out of tracebacks as well.

    The connection stays open between requests. Opening one takes several round trips, which
    through a tunnel is more time than the model needs for a question.
    """

    def __init__(self, *, model: str, url: str, timeout: float, api_key: str | None = None):
        self.model, self.timeout = model, timeout
        self._api_key = api_key
        # the settings file says "no /v1 at the end", many servers' own docs say the opposite
        self._root = (url or "").rstrip("/").removesuffix("/v1").rstrip("/")
        self.address = _without_password(self._root)
        self._client = httpx.Client(transport=TRANSPORT,
                                    limits=httpx.Limits(keepalive_expiry=IDLE_LIMIT))

    def request(self, method: str, path: str, body: dict | None = None, *,
                timeout: float | None = None) -> Any:
        """The decoded reply to `{method} {url}/v1/{path}`. One request, never retried."""
        limit = timeout or self.timeout
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            reply = self._client.request(method, f"{self._root}/v1/{path}", json=body,
                                         headers=headers, timeout=limit)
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
