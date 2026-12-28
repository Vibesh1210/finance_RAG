"""Answer objects shared by the old entry point (`generate.answer`) and the new one (`ask`)."""

from __future__ import annotations

from dataclasses import dataclass, field

from us_rag.trace import Trace

POSTURE = "This is sourced information for decision support, not investment advice."


@dataclass
class Answer:
    """What `query/generate.py:answer()` returns. Unchanged since M0."""

    status: str  # answered | abstained | refused | clarify
    route: str
    text: str
    citations: list[str] = field(default_factory=list)
    numbers: list = field(default_factory=list)  # verified executor results backing the answer
    reason: str | None = None


@dataclass
class AskResult:
    """What `query/ask.py:ask()` returns: the answer object of R1."""

    status: str           # answered | abstained | refused | clarify
    route: str            # the lane that produced it: metric | narrative | agent | graph | ...
    text: str
    citations: list[str]
    reason: str | None    # why it refused, abstained, asked back, or answered in reduced form
    trace: Trace
    numbers: list = field(default_factory=list)
