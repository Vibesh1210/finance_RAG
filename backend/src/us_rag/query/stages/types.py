"""The data passed between the six stages of the text lane (R1_lld.md §8).

    question -> [SearchQuery] -> [Candidate] -> [Candidate] -> [Passage] -> Draft -> CheckResult
                 1 rewrite       2 search       3 rerank       4 context    5 generate  6 check

Every stage is a plain function that takes the QuestionContext first. Data objects are
frozen: a stage returns new ones (`dataclasses.replace`) and never edits its input.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

import psycopg

from us_rag.configurations import Configuration
from us_rag.models.base import LLM, Embedder, LLMReply, ModelSet, ModelUnavailable, Reranker
from us_rag.settings import Settings
from us_rag.trace import Trace


class StrictModeError(RuntimeError):
    """Something fell back to less than the configuration asked for during an evaluation."""


@dataclass(frozen=True)
class SearchQuery:
    """One text to search with."""

    text: str
    kind: str = "original"  # original | paraphrase | hypothetical | per_company
    company_ids: tuple[int, ...] | None = None  # None: use the companies in the context
    keyword: bool = True    # False: meaning search only (an imagined answer is not a word list)


@dataclass(frozen=True)
class Candidate:
    """One chunk found by search. Ranks count from 1; None means "not in that list"."""

    chunk_id: int
    accession: str
    company_id: int
    doc_type: str
    section: str
    knowledge_time: datetime
    text: str
    fused_score: float
    fused_rank: int
    dense_rank: int | None = None      # best rank over all search queries
    keyword_rank: int | None = None
    parent_id: int | None = None
    token_count: int | None = None     # exact if the chunk set stores it
    rerank_score: float | None = None
    rerank_rank: int | None = None


@dataclass(frozen=True)
class Passage:
    """One piece of source text the answer may use, labelled p1, p2, ... in order."""

    passage_id: str
    accession: str
    company_id: int
    doc_type: str
    section: str
    knowledge_time: datetime
    text: str
    chunk_ids: tuple[int, ...]
    token_count: int
    parent_id: int | None = None

    @property
    def citation(self) -> str:
        return f"[{self.accession} · {self.section}]"


@dataclass(frozen=True)
class Draft:
    """What the generate stage wrote. In a written draft, citations are passage labels such
    as [p2]; the pipeline turns them into [accession · section] after the check."""

    text: str
    mode: str                      # written | passages (no LLM involved)
    cited: tuple[str, ...] = ()    # passage labels in order of first use, as written
    no_answer: bool = False        # the LLM said the passages do not contain the answer
    prompt_version: str | None = None
    reply: LLMReply | None = None


@dataclass(frozen=True)
class CheckFailure:
    kind: str    # citation | number | groundedness | cut_off
    detail: str  # shown to the LLM on the retry, so it must say what to fix


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    failures: tuple[CheckFailure, ...] = ()
    numbers_checked: int = 0
    numbers_excused: tuple[str, ...] = ()  # numbers not treated as claims, as written

    def feedback(self) -> str:
        return "\n".join(f"- {f.detail}" for f in self.failures)


@dataclass(frozen=True)
class LaneResult:
    """What every lane returns to `ask()`."""

    status: str  # answered | abstained | clarify
    text: str
    citations: list[str] = field(default_factory=list)
    reason: str | None = None
    numbers: list = field(default_factory=list)  # results from query/metrics.py behind the answer


@dataclass
class QuestionContext:
    """Everything fixed for one question. `as_of` is set here by our code and is the only
    date any stage or tool may use."""

    conn: psycopg.Connection
    question: str
    as_of: date | datetime
    configuration: Configuration
    settings: Settings
    models: ModelSet
    trace: Trace
    tickers: tuple[str, ...] = ()
    company_ids: tuple[int, ...] = ()  # empty: no company filter
    strict: bool = False               # evaluation: any fallback is an error
    segment: str | None = None         # the product or segment whose figure is asked for

    def require_embedder(self) -> Embedder:
        if self.models.embedder is None:
            raise ModelUnavailable("embedder", "not configured", "set EMBED_URL or EMBED_PROVIDER")
        return self.models.embedder

    def require_reranker(self) -> Reranker:
        if self.models.reranker is None:
            raise ModelUnavailable("reranker", "not configured", "set RERANK_URL or RERANK_PROVIDER")
        return self.models.reranker

    def require_llm(self) -> LLM:
        if self.models.llm is None:
            raise ModelUnavailable("LLM", "not configured", "set LLM_URL or LLM_PROVIDER")
        return self.models.llm

    def fallback(self, note: str) -> None:
        """Record that the system did less than the configuration asked for. In strict mode that
        is an error: an evaluation row must never hold another configuration's results."""
        if self.strict:
            raise StrictModeError(f"strict mode allows no fallback: {note}")
        self.trace.fallbacks.append(note)
