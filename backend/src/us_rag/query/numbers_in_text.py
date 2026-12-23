"""Reading numbers out of written text (R1_lld.md §9).

One reader, used by the text lane's check stage and the agent's final check, so both agree
on what counts as a number. No model is involved and nothing is computed for an answer: a
number is only recognised and compared.

Not treated as numbers: document labels (Item 7, Part II, Note 5, 10-K, Exhibit 99.1, Q3),
citation markers, filing IDs, list numbering and ordinals (3rd). Known limit: numbers written
as words ("two") are not seen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

_SCALE_WORDS = {
    "thousand": "thousand", "million": "million", "billion": "billion", "trillion": "trillion",
    "k": "thousand", "m": "million", "b": "billion", "bn": "billion", "mm": "million",
    "%": "percent", "percent": "percent", "percentage point": "percent",
    "percentage points": "percent", "basis point": "basis_points",
    "basis points": "basis_points", "bps": "basis_points",
}
_FACTORS = {
    None: Decimal(1), "thousand": Decimal(10) ** 3, "million": Decimal(10) ** 6,
    "billion": Decimal(10) ** 9, "trillion": Decimal(10) ** 12,
    "percent": Decimal("0.01"), "basis_points": Decimal("0.0001"),
}
_RATIO_SCALES = ("percent", "basis_points")

_ITEM = r"\d{1,2}[A-C]?\b"
_LABELS = re.compile(
    r"\[[^\[\]]*\d{10}-\d{2}-\d{6}[^\[\]]*\]"             # [filing ID · section]
    r"|\b\d{10}-\d{2}-\d{6}\b"                            # a bare filing ID
    r"|\[\s*[pr]\d+(?:\s*,\s*[pr]\d+)*\s*\]"              # [p1], [r2, p3]
    rf"|\bItems?\s+{_ITEM}(?:\s*(?:,|and|or)\s*{_ITEM})*"
    r"|\bPart\s+(?:[IVX]+|\d+)\b"
    r"|\bNotes?\s+\d+\b"
    r"|\b(?:Form\s+)?(?:10-K|10-Q|8-K)(?:/A)?\b"
    r"|\b(?:Exhibit|Ex\.?)[\s-]*\d+(?:\.\d+)?"
    r"|\bQ[1-4]\b"
    r"|^\s*\d{1,2}[.)]\s"                                 # "1. " at the start of a line
    r"|\b\d+(?:st|nd|rd|th)\b",
    re.IGNORECASE | re.MULTILINE,
)
_NUMBER = re.compile(
    r"(?<![\w.,])(?:FY\s?)?(?P<currency>\$)?\s?"
    r"(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d])"
    r"(?:\)?[\s-]?(?P<scale>%|(?:percentage\s+points?|basis\s+points?|percent|bps|thousand"
    r"|million|billion|trillion|bn|mm|(?-i:[KMB]))\b))?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NumberMention:
    raw: str
    value: Decimal       # as written, without the scale: "$416.2 billion" -> 416.2
    scale: str | None    # thousand | million | billion | trillion | percent | basis_points
    is_year: bool        # a bare 19xx or 20xx


def extract_numbers(text: str) -> list[NumberMention]:
    """Every number in `text`, in order, after labels and citations are set aside."""
    cleaned = _LABELS.sub(lambda m: " " * len(m.group()), text)
    found = []
    for match in _NUMBER.finditer(cleaned):
        written = match.group("number")
        suffix = match.group("scale")
        scale = _SCALE_WORDS[" ".join(suffix.lower().split())] if suffix else None
        is_year = (scale is None and not match.group("currency")
                   and re.fullmatch(r"(?:19|20)\d\d", written) is not None)
        found.append(NumberMention(match.group().strip(), Decimal(written.replace(",", "")),
                                   scale, is_year))
    return found


def is_non_claim(mention: NumberMention, question: str, as_of: date) -> bool:
    """True for a year repeated from the question or the as-of date. Only years are excused:
    an amount taken from the question ("was it $500 billion?") still needs a source."""
    if not mention.is_year:
        return False
    years = {m.value for m in extract_numbers(question) if m.is_year} | {Decimal(as_of.year)}
    return mention.value in years


def matches_text(mention: NumberMention, source: str) -> bool:
    """The strict rule, for text sources: the same digits must appear in the source. Commas,
    trailing zeros and sign notation do not matter. If both sides state a scale, the scales
    must agree; if only one does (table cells never do), the digits decide."""
    for candidate in extract_numbers(source):
        if candidate.value != mention.value:
            continue
        if candidate.scale is None or mention.scale is None or candidate.scale == mention.scale:
            return True
    return False


def matches_value(mention: NumberMention, value: Decimal, unit: str) -> bool:
    """The rounding rule, for exact tool results: true when `value`, expressed in the
    mention's scale and rounded to its number of decimals, gives the mention. Sign is
    ignored, because prose carries it in words ("fell by 1.2 points")."""
    if (unit == "ratio") != (mention.scale in _RATIO_SCALES):
        # a ratio may also be written plainly ("0.47"); an amount is never a percentage
        if unit != "ratio" or mention.scale is not None:
            return False
    exact = abs(value) / _FACTORS[mention.scale]
    places = max(0, -mention.value.as_tuple().exponent)
    return exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP) == mention.value
