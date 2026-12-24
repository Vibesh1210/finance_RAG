"""The model gateway's interfaces (HLD §8.8). The rest of the code sees only these types,
so moving a model to another machine changes a setting and nothing else.

Every implementation must:
- load or connect lazily: constructing it is cheap and never touches the network;
- raise only the ModelError family, so callers have one thing to handle;
- be safe to call from several threads (the API serves requests in parallel).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

DENSE_DIMENSIONS = 1024     # bge-m3; the width of every `embedding` column
SPARSE_DIMENSIONS = 250002  # bge-m3 vocabulary size; the width of every `sparse` column


class ModelError(RuntimeError):
    """A model could not do its job. The message names the model, the address and the cause."""

    def __init__(self, model: str, address: str, cause: str):
        super().__init__(f"{model} at {address}: {cause}")
        self.model, self.address, self.cause = model, address, cause
        self.adjustments: tuple[str, ...] = ()  # as in LLMReply


class ModelUnavailable(ModelError):
    """Not configured, or not reachable (for example a closed SSH tunnel)."""


class ModelTimeout(ModelError):
    """No reply within the time limit."""


class ModelQuotaExceeded(ModelError):
    """The provider's usage limit is reached (HTTP 429). Evaluation pauses on this one."""


class ModelBadReply(ModelError):
    """The model answered, but the reply is unusable or the request was refused."""


@dataclass(frozen=True)
class Health:
    name: str
    address: str
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class Embedding:
    dense: list[float]                      # normalised to length 1
    sparse: dict[int, float] | None = None  # token id (0-based) -> weight above zero


@dataclass(frozen=True)
class LLMReply:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    finish_reason: str = "stop"  # "stop" | "length" (cut off by the output limit)
    # what the client changed in a refused request before it sent it again; the trace records it
    adjustments: tuple[str, ...] = ()


class Embedder(Protocol):
    name: str
    identity: str           # recorded with each chunk set; vectors compare only within one identity

    def embed(self, texts: Sequence[str], *, sparse: bool = False) -> list[Embedding]:
        """One Embedding per text, in order. `sparse=True` on a model that cannot do it
        raises ModelBadReply; it is never silently ignored."""

    def check_sparse(self) -> None:
        """Before a long job: raises a ModelError if sparse vectors cannot be had. Asks a model
        server, but never loads a model into this process."""

    def health(self) -> Health: ...


class Reranker(Protocol):
    name: str

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        """One relevance score per passage, in the order given. Higher is better."""

    def health(self) -> Health: ...


class LLM(Protocol):
    name: str

    def complete(
        self, prompt: str, *, system: str | None = None, max_tokens: int | None = None,
        temperature: float = 0.0, json_mode: bool = False,
    ) -> LLMReply:
        """One reply to one prompt. `json_mode` asks the server for valid JSON where it can;
        callers must still parse defensively."""

    def health(self) -> Health: ...


@dataclass(frozen=True)
class ModelSet:
    """The models one process uses. None means "not configured"."""

    embedder: Embedder | None = None
    reranker: Reranker | None = None
    llm: LLM | None = None
    judge: LLM | None = None

    def names(self) -> dict[str, str | None]:
        return {
            "embedder": self.embedder.identity if self.embedder else None,
            "reranker": self.reranker.name if self.reranker else None,
            "llm": self.llm.name if self.llm else None,
        }
