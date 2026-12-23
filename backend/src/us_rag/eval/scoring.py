"""New scores computed by code (R1_lld.md §14).

Recall, MRR and nDCG already exist in eval/metrics.py and are reused. Everything here is a
pure function, so it is tested without a database or a model.
"""

from __future__ import annotations

import math
import re
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from us_rag.eval.metrics import ndcg_at_k, recall_at_k, reciprocal_rank
from us_rag.eval.question_sets import EvalQuestion, ExpectedNumber, Quote
from us_rag.query.types import AskResult

DECLINED = ("refused", "abstained")  # both mean "I will not answer that", and say why

_SAME = str.maketrans(
    {c: "'" for c in "‘’‚‛′"} | {c: '"' for c in "“”„‟″"} | {c: "-" for c in "‐‑‒–—―−"}
    # invisible characters that filings put between table cells
    | {c: " " for c in "\u200b\u200c\u200d\u2060\ufeff\u00a0"} | {"\u00ad": None})


def normalized(text: str) -> str:
    """Spacing, case, and the kinds of quotation mark and dash made equal; nothing else."""
    return " ".join(text.translate(_SAME).casefold().split())


def contains_quote(chunk_text: str, quote: str) -> bool:
    """Is the quote in the text word for word, ignoring spacing, case and the difference
    between straight and curly quotation marks or dash types?

    The match must begin and end at a word: "5.1 billion" is not in "35.1 billion"."""
    return contains_normalized(normalized(chunk_text), normalized(quote))


def contains_normalized(text: str, quote: str) -> bool:
    if not quote or quote not in text:
        return False
    before = r"(?<!\w)(?<!\d[.,])" if re.match(r"\w", quote) else ""
    after = r"(?!\w)(?![.,]\d)" if re.search(r"\w$", quote) else ""
    return re.search(before + re.escape(quote) + after, text) is not None


def _alternatives(quotes: Sequence[Quote]) -> dict[str, list[Quote]]:
    """The same sentence in several filings is ONE answer that may be found in any of them."""
    groups: dict[str, list[Quote]] = {}
    for quote in quotes:
        groups.setdefault(normalized(quote.quote), []).append(quote)
    return groups


def answer_hit_at_k(chunks: Sequence[tuple[str, str]], quotes: Sequence[Quote], k: int) -> float:
    """Share of the quotes contained in one of the first k chunks. `chunks` holds
    (accession, text), best first; the chunk must come from the quote's filing."""
    if not quotes:
        raise ValueError("answer_hit_at_k needs at least one quote")
    top = [(accession, normalized(text)) for accession, text in chunks[:k]]
    groups = _alternatives(quotes)
    found = sum(
        any(accession in {q.accession for q in same} and contains_normalized(text, words)
            for accession, text in top)
        for words, same in groups.items())
    return found / len(groups)


@dataclass(frozen=True)
class SearchScores:
    recall_at_10: float | None
    mrr: float | None
    ndcg_at_10: float | None
    answer_hit_at_5: float | None
    answer_hit_at_10: float | None


def search_scores(question: EvalQuestion, chunks: Sequence[tuple[str, str, str]]) -> SearchScores:
    """All search scores of one question. `chunks` holds (accession, section, text), best
    first. Chunks of one section are merged before sections are ranked; None: no key."""
    same_as = _canonical_sections(question)
    right = {same_as.get(key, key) for key in question.sections}
    ranked: list[Hashable] = list(dict.fromkeys(
        same_as.get((accession, section), (accession, section)) for accession, section, _ in chunks))
    hits = {k: answer_hit_at_k([(a, t) for a, _, t in chunks], question.quotes, k)
            if question.quotes else None for k in (5, 10)}
    return SearchScores(
        recall_at_10=recall_at_k(ranked, right, 10),
        mrr=reciprocal_rank(ranked, right) if right else None,
        ndcg_at_10=ndcg_at_k(ranked, right, 10),
        answer_hit_at_5=hits[5], answer_hit_at_10=hits[10])


def _canonical_sections(question: EvalQuestion) -> dict[tuple[str, str], tuple[str, str]]:
    """Sections that hold the same quoted sentence count as one right section."""
    same_as: dict[tuple[str, str], tuple[str, str]] = {}
    for same in _alternatives(question.quotes).values():
        first = (same[0].accession, same[0].section)
        for quote in same:
            same_as.setdefault((quote.accession, quote.section), same_as.get(first, first))
    return same_as


def status_matches(expected: str, actual: str) -> bool:
    """`refused` (out of scope) and `abstained` (tried, not supported) both decline to answer,
    so either is right where the other was expected. The first bank uses them loosely: it says
    "abstain" for the CUSIP question, which the router refuses, and gate 5 accepts that."""
    return actual in DECLINED if expected in DECLINED else actual == expected


def is_correct(question: EvalQuestion, result: AskResult) -> bool:
    """Status as expected and, where numbers are expected, each one present exactly in
    result.numbers. The answer's text is never searched for digits."""
    return (status_matches(question.expected_status, result.status)
            and all(_is_present(n, result.numbers) for n in question.numbers))


def _is_present(expected: ExpectedNumber, results: Sequence[object]) -> bool:
    wanted = Decimal(expected.value)
    for result in results:
        if getattr(result, "unit", None) != expected.unit:
            continue
        try:
            value = Decimal(str(getattr(result, "value", None)))
        except InvalidOperation:
            continue
        if expected.unit == "ratio":  # a ratio never ends; compare at the key's own precision
            value = value.quantize(wanted)
        if value == wanted or (expected.either_sign and value == -wanted):
            return True
    return False


def entities_found(expected: Sequence[str], result: AskResult) -> float:
    """Share of the expected companies that the answer names. The graph lane states its result
    first and then repeats filing sentences; only the result counts, because a sentence also
    names companies that were not found as an answer."""
    if not expected:
        raise ValueError("entities_found needs at least one expected company")
    stated = result.text.partition("\n\n")[0] if result.route == "graph" else result.text
    # "Companies that name Costco ...: Walmart" - the part before the colon repeats the question
    if result.route == "graph":
        stated = "\n".join(line.rpartition(": ")[2] for line in stated.splitlines())
    text = normalized(stated)
    return sum(contains_normalized(text, normalized(e)) for e in expected) / len(expected)


def route_matches(label: str, actual: str) -> bool:
    """Did the question reach the right lane? `hybrid` ("unclear") is answered by the text
    lane, so it counts as `narrative`."""
    return label == ("narrative" if actual == "hybrid" else actual)


def percentile(values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile: percentile([1, 2, 3, 4], 50) == 2."""
    if not values:
        raise ValueError("no values")
    if not 0 < p <= 100:
        raise ValueError("p must be above 0 and at most 100")
    return sorted(values)[math.ceil(p / 100 * len(values)) - 1]


# ---- comparing two rows question by question (HLD §12.2) ----

SIGNIFICANT = 0.05


@dataclass(frozen=True)
class Comparison:
    better: tuple[str, ...]  # question ids where this row scored higher than the other
    worse: tuple[str, ...]
    same: int

    @property
    def p_value(self) -> float:
        """Exact two-sided sign test: how often would chance alone split the changed questions
        at least this unevenly? Ties say nothing and are left out."""
        n, k = len(self.better) + len(self.worse), min(len(self.better), len(self.worse))
        if n == 0:
            return 1.0
        return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n)

    @property
    def verdict(self) -> str:
        if not self.better and not self.worse:
            return "no difference"
        if self.p_value >= SIGNIFICANT:
            return "within noise"
        return "better" if len(self.better) > len(self.worse) else "worse"


def compare(mine: Mapping[str, float], other: Mapping[str, float]) -> Comparison:
    """Only questions both rows scored are compared."""
    shared = [i for i in mine if i in other]
    return Comparison(better=tuple(i for i in shared if mine[i] > other[i] + 1e-9),
                      worse=tuple(i for i in shared if mine[i] < other[i] - 1e-9),
                      same=sum(abs(mine[i] - other[i]) <= 1e-9 for i in shared))
