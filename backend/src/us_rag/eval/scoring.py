"""New scores computed by code (R1_lld.md §14). Owner: engineer H.

Recall, MRR and nDCG already exist in eval/metrics.py and are reused. Everything here is a
pure function, so it is tested without a database or a model.
"""

from __future__ import annotations

from collections.abc import Sequence

from us_rag.eval.question_sets import EvalQuestion, Quote
from us_rag.query.types import AskResult


def contains_quote(chunk_text: str, quote: str) -> bool:
    """STUB. Is the quote in the text word for word, ignoring spacing, case and the difference
    between straight and curly quotation marks or dash types?"""
    raise NotImplementedError("engineer H: contains_quote")


def answer_hit_at_k(chunks: Sequence[tuple[str, str]], quotes: Sequence[Quote], k: int) -> float:
    """STUB. Share of the quotes contained in one of the first k chunks. `chunks` holds
    (accession, text), best first; the chunk must come from the quote's filing."""
    raise NotImplementedError("engineer H: answer_hit_at_k")


def is_correct(question: EvalQuestion, result: AskResult) -> bool:
    """STUB. Status as expected and, where numbers are expected, each one present exactly in
    result.numbers. The answer's text is never searched for digits."""
    raise NotImplementedError("engineer H: is_correct")


def percentile(values: Sequence[float], p: float) -> float:
    """STUB. Nearest-rank percentile: percentile([1, 2, 3, 4], 50) == 2."""
    raise NotImplementedError("engineer H: percentile")
