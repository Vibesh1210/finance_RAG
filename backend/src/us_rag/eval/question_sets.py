"""The question sets of R1 as one type (R1_lld.md §14). Owner: engineer H.

The existing files factual_v0.yaml and quant_v0.yaml stay as they are. New facts about the
same questions (quotes, routes) live in new files that refer to the question's id.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

QUESTION_SETS = {  # name -> files in golden/ that make it up
    "golden_text": ("factual_v0.yaml", "quotes_v0.yaml", "routes_v0.yaml"),
    "golden_numbers": ("quant_v0.yaml", "routes_v0.yaml"),
    "multi_step": ("multi_step_v0.yaml",),
    "generated": ("generated_v1.yaml",),
}


@dataclass(frozen=True)
class Quote:
    """An answer key: a sentence in a filing. Never a chunk ID, which changes with chunking."""

    accession: str
    section: str
    quote: str


@dataclass(frozen=True)
class ExpectedNumber:
    value: str  # exact decimal in base units; a ratio as 0.4691
    unit: str   # USD | USD/shares | ratio


@dataclass(frozen=True)
class EvalQuestion:
    id: str
    question: str
    as_of: date
    group: str                                 # category, or for generated: plain | copied_wording
    expected_status: str                       # answered | abstained | refused | clarify
    sections: tuple[tuple[str, str], ...] = ()  # right (accession, section) pairs
    quotes: tuple[Quote, ...] = ()
    numbers: tuple[ExpectedNumber, ...] = ()
    route: str | None = None                   # None: not labelled, so not scored


def load_question_set(name: str) -> list[EvalQuestion]:
    """STUB. Merge the files of one set. `expected` maps retrieve/answer -> answered, abstain ->
    abstained, typed_refusal -> refused, clarify -> clarify. A missing quotes or routes file
    is allowed; an id that matches no question, or an unknown set name, is a ValueError."""
    raise NotImplementedError("engineer H: load_question_set")
