"""Reading numbers out of written text (R1_lld.md §9).

One reader, used by the text lane's check stage and the agent's final check, so both agree
on what counts as a number. No model is involved and nothing is computed for an answer: a
number is only recognised and compared.

Not treated as numbers: document labels (Item 7, Part II, Note 5, 10-K, Exhibit 99.1, Q3),
citation markers, filing IDs, the numbering of a real list (1., 2., ...) and ordinals (3rd).

Known limits: numbers written as words ("two") are not seen; sign and direction are not
compared; nothing here knows what a figure refers to.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

_SCALE_WORDS = {
    "thousand": "thousand", "million": "million", "billion": "billion", "trillion": "trillion",
    "k": "thousand", "m": "million", "b": "billion", "t": "trillion", "bn": "billion",
    "mm": "million", "mln": "million", "mil": "million", "bln": "billion", "bil": "billion",
    "tn": "trillion", "trn": "trillion",
    "%": "percent", "percent": "percent", "per cent": "percent", "pct": "percent",
    "percentage point": "percent", "basis point": "basis_points", "bps": "basis_points",
}
_FACTORS = {
    None: Decimal(1), "thousand": Decimal(10) ** 3, "million": Decimal(10) ** 6,
    "billion": Decimal(10) ** 9, "trillion": Decimal(10) ** 12,
    "percent": Decimal("0.01"), "basis_points": Decimal("0.0001"),
}
_RATIO_SCALES = ("percent", "basis_points")

# ---- tidying: one way of writing, so that a number and its scale stand together ----

_TIDY: tuple[tuple[re.Pattern, str], ...] = tuple(
    (re.compile(pattern), new) for pattern, new in (
        ("[\u00ad\u200b-\u200f\u2060\ufeff]", ""),              # invisible characters
        (r"[^\S\n]+", " "), (r"(?: ?\n)+ ?", "\n"),              # long gaps (slow to search)
        (r"(?<=\d)[*_`]+(?=\d)", " "), (r"[*_`]+", ""),          # **47** billion
        (r"\b[A-Z]{1,3}(?=[$€£¥])", ""),                         # US$500
        (r"\b(?:USD|EUR|GBP|JPY|CAD|AUD|CHF|CNY|RMB|INR|HKD) ?(?=\d)", "$"),  # USD500
        (r"(?<![\w.,])\.(?=\d)", "0."),                          # .5%
        (r"[.,]{2,}(?=\d)|(?<!\w),(?=\d)", " "),                 # ...500
    ))

# ---- labels, blanked out before numbers are read ----

_WORD_SCALE = (r"(?:percentage points?|basis points?|percent|per cent|pct|bps|thousands?|millions?"
               r"|billions?|trillions?|mln|mil|bln|bil|trn|tn|bn|mm)\b")
_NOT_AN_AMOUNT = rf"(?!\d|[.,]\d|\)?[ -]?\(?(?:in )?(?:%|{_WORD_SCALE}))"
_ITEM = rf"\d{{1,2}}(?:\.\d\d)?[A-C]?\b{_NOT_AN_AMOUNT}"
_ID = r"\d{10}-\d{2}-\d{6}"
_LABELS = re.compile(
    rf"\[ ?{_ID}(?: ?· ?(?:Item {_ITEM}|(?:Q[1-4] )?FY\d{{4}}|as.of \d{{4}}-\d\d-\d\d))* ?\]"
    rf"|\b{_ID}\b"
    r"|\[\s*[pr]\d+(?:\s*,\s*[pr]\d+)*\s*\]"              # [p1], [r2, p3]
    rf"|\bItems? {_ITEM}(?: ?(?:,|and|or) ?(?:and |or )?{_ITEM})*"
    r"|\bPart [IVX]+\b"
    rf"|\b(?:Part|Notes?) \d{{1,2}}\b{_NOT_AN_AMOUNT}"
    r"|\b(?:Form\s+)?(?:10-K|10-Q|8-K)(?:/A)?\b"
    rf"|\b(?:Exhibit|Ex\.?)[ -]?\d{{1,3}}(?:\.\d+)?\b{_NOT_AN_AMOUNT}"
    r"|\bQ[1-4]\b"
    r"|(?<![\d.,])\d{1,2}(?:st|nd|rd|th)\b",
    re.IGNORECASE,
)
_LIST_NUMBER = re.compile(r"^ ?(\d{1,2})[.)](?=\s)", re.MULTILINE)

# ---- numbers ----

_NUMBER = re.compile(
    r"(?<![\w.,])(?:FY ?)?(?P<currency>[$€£¥])?\s?"
    r"(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![.,]?\d)|\d+(?:\.\d+)?(?![.,]?\d)"
    r"|(?P<irregular>\d+(?:[.,]\d+)+))"
    r"(?:\)?(?: |-|\n(?=%\s*(?:\n|$)))?(?P<percent>%)"    # "78\n%" yes, "78\n% Change" no
    r"|\)?(?:[ -]?(?P<apart>\(?(?:in )?)|\n(?=(?:thousand|million|billion|trillion|percent)\b))"
    rf"(?P<word>{_WORD_SCALE})"
    r"| ?(?P<letter>(?(currency)[kmbt]|(?-i:[KMBT]))\b(?![&'’])))?",
    re.IGNORECASE,
)
_COUNTED = (
    "employees|associates|workers|people|customers|clients|members|subscribers|users|households"
    "|stores|shops|restaurants|warehouses|clubs|branches|locations|sites|offices|facilities"
    "|plants|countries|shares|units|vehicles|aircraft|barrels|tons|megawatts|patents|products"
    "|contracts|loans|dollars|cents|days|weeks|months|years|hours|times|square feet")
_QUANTITY = re.compile(
    r" (?:(?:new|additional|more|total|other|retail|company-operated|full-time) )?"
    rf"(?:{_COUNTED})\b|-(?:store|employee|unit|share|day|week|month|year|hour|member)\b",
    re.IGNORECASE)
_YEAR_WORD = re.compile(r"\b(?:fiscal|calendar|years?) ?$", re.IGNORECASE)

_JOINED = re.compile(r"\w[\w.,]*")
_LETTER_THEN_DIGIT = re.compile(r"[^\W\d][.,]*\d")
_FISCAL_YEAR = re.compile(r"FY\d[\d,.]*", re.IGNORECASE)  # read as a number

# ---- notes that give the scale of a table: "(in millions, except per share data)" ----

_PLURAL_SCALE = r"(thousand|million|billion|trillion)s\b"
_NOTE = re.compile(
    rf"\bin\s(?:US )?\$? ?{_PLURAL_SCALE}"                # in millions, $ in millions
    rf"|[($] ?(?:US )?\$? ?{_PLURAL_SCALE}"               # (millions of dollars), ($ millions)
    rf"|^{_PLURAL_SCALE} of (?:US |U\.S\. )?(?:dollars|shares)\b"
    r"|\( ?(?:in )?\$? ?(000)['’]?s?(?: omitted)? ?\)"
    r"|\( ?\$ ?(k|m|mm|b|bn) ?\)",
    re.IGNORECASE | re.MULTILINE)
_SAME_NOTE = re.compile(r"[^\n)\d]{0,120}")               # "..., except shares, in thousands"
_WORDS = re.compile(r"[^\W\d_]{3,}")
_CELL = re.compile(r"\s*[$(—–-]*\s*(?!(?:19|20)\d\d\b)\d")
_PERCENT_TITLE = re.compile(r"(?<![\d)—–-])(?<![\d)—–-] )%|\bpercent", re.IGNORECASE)
_BASIS_POINT_TITLE = re.compile(r"\bbasis points?\b|\bbps\b", re.IGNORECASE)
_SHORT_LINE = 80  # a table's title, row name or cell; a longer line is prose

ABSENT = "does not contain it"


@dataclass(frozen=True)
class NumberMention:
    raw: str
    value: Decimal       # as written, without the scale: "$416.2 billion" -> 416.2
    scale: str | None    # thousand | million | billion | trillion | percent | basis_points
    is_year: bool        # a 19xx or 20xx that is not written as a quantity ("2026 stores")
    irregular: str | None = None  # "416,1612": the value is NaN, and only the same text matches


@dataclass(frozen=True)
class _Note:
    start: int
    line_end: int
    scales: tuple[str, ...]  # the first one is for money
    one_row: bool            # "Customers (in thousands)" followed by that row's own figures


@dataclass(frozen=True)
class _Reading:
    text: str  # tidied, labels blanked
    mentions: tuple[tuple[int, NumberMention], ...]  # with the position of each

    def line_of(self, position: int) -> str:
        end = self.text.find("\n", position)
        return self.text[self.text.rfind("\n", 0, position) + 1:end if end >= 0 else None]


def _tidy(text: str) -> str:
    for pattern, new in _TIDY:
        text = pattern.sub(new, text)
    return text


def _blank(match: re.Match) -> str:
    return " " * len(match.group())


def _blank_list_numbers(text: str) -> str:
    """Only the numbering of a real list: 1, 2, ... with at least two entries. "42. " alone at
    the start of a line may be the answer itself."""
    runs: list[list[re.Match]] = []
    for match in _LIST_NUMBER.finditer(text):
        number = int(match[1])
        if number == 1 or not runs or number != int(runs[-1][-1][1]) + 1:
            runs.append([match])
        else:
            runs[-1].append(match)
    real = {m.start() for run in runs if len(run) > 1 and int(run[0][1]) == 1 for m in run}
    return _LIST_NUMBER.sub(lambda m: _blank(m) if m.start() in real else m.group(), text)


@lru_cache(maxsize=256)  # the check compares every number of an answer with the same passages
def _read(source: str) -> _Reading:
    text = _LABELS.sub(_blank, _blank_list_numbers(_tidy(source)))
    return _Reading(text, tuple((m.start("number"), _mention(m, text))
                                for m in _NUMBER.finditer(text)))


def _mention(match: re.Match, text: str) -> NumberMention:
    written, suffix = match["number"], match["percent"] or match["word"] or match["letter"]
    raw = " ".join(match.group().split())
    scale = None
    if suffix:
        suffix = " ".join(suffix.lower().split())
        scale = _SCALE_WORDS.get(suffix) or _SCALE_WORDS[suffix.removesuffix("s")]
    year_shaped = not match["currency"] and re.fullmatch(r"(?:19|20)\d\d", written) is not None
    if year_shaped and (match["apart"] or (match["letter"] and match["letter"].isupper()
                                          and text[match.end("number")] == " ")):
        scale, raw = None, written  # "2025 (in millions)" is a title, "2024 B" a name
    is_year = year_shaped and scale is None and (
        _QUANTITY.match(text, match.end("number")) is None
        or raw.upper().startswith("FY")
        or _YEAR_WORD.search(text, max(0, match.start("number") - 12), match.start("number"))
        is not None)
    if match["irregular"]:
        return NumberMention(raw, Decimal("NaN"), scale, False, written)
    return NumberMention(raw, Decimal(written.replace(",", "")), scale, is_year)


def extract_numbers(text: str) -> list[NumberMention]:
    """Every number in `text`, in order, after labels and citations are set aside."""
    return [mention for _, mention in _read(text).mentions]


def joined_numbers(text: str) -> list[str]:
    """Digits joined to letters ("H100", "approx.500", "1.5e9"), which extract_numbers does not
    read or reads in part. Names look the same as hidden figures, so the only safe comparison
    is letter for letter: `contains_joined`."""
    words = [w.rstrip(".,") for w in _JOINED.findall(_read(text).text)]
    return [w for w in words if _LETTER_THEN_DIGIT.search(w) and not _FISCAL_YEAR.fullmatch(w)]


def contains_joined(word: str, source: str) -> bool:
    return re.search(rf"(?<!\w)(?<!\d[.,]){re.escape(word)}(?!\w|[.,]\d)", _tidy(source),
                     re.IGNORECASE) is not None


def is_non_claim(mention: NumberMention, question: str, as_of: date) -> bool:
    """True for a year repeated from the question or the as-of date. Only years are excused:
    an amount taken from the question ("was it $500 billion?") still needs a source."""
    if not mention.is_year:
        return False
    years = {m.value for m in extract_numbers(question) if m.is_year} | {Decimal(as_of.year)}
    return mention.value in years


def matches_text(mention: NumberMention, source: str) -> bool:
    """The strict rule, for text sources; see `text_mismatch`."""
    return text_mismatch(mention, source) is None


def text_mismatch(mention: NumberMention, source: str) -> str | None:
    """None if the source supports the number, otherwise what is wrong, to follow the name of
    the source: ABSENT, "states it in million" or "states no scale for it".

    The same digits must appear in the source. Commas, trailing zeros and sign notation do not
    matter. A number written without a scale needs no more than that. A scale (million, %) must
    be stated by the source too: beside the number, or in the note that governs its table."""
    reading, stated, seen = _read(source), None, False
    for position, candidate in reading.mentions:
        if (candidate.value != mention.value if mention.irregular is None
                else candidate.irregular != mention.irregular):
            continue
        if mention.scale is None or candidate.scale == mention.scale:
            return None
        seen = True
        if candidate.scale is not None:
            stated = candidate.scale
        elif mention.scale in _RATIO_SCALES:
            if _under_a_ratio_title(reading, position, candidate, mention.scale):
                return None
        elif scales := _governing_scales(source, reading, position):
            is_money = mention.raw[0] in "$€£¥"
            if mention.scale in (scales[:1] if is_money else scales):
                return None
            stated = scales[0]
    if not seen:
        return ABSENT
    return f"states it in {stated.replace('_', ' ')}" if stated else "states no scale for it"


@lru_cache(maxsize=256)
def _notes(source: str) -> tuple[_Note, ...]:
    text = _read(source).text
    notes: list[_Note] = []
    previous_end = -1
    for match in _NOTE.finditer(text):
        word = next(group for group in match.groups() if group).lower()
        scale = "thousand" if word == "000" else _SCALE_WORDS[word]
        if notes and _SAME_NOTE.fullmatch(text, previous_end, match.start()):
            last = notes[-1]
            notes[-1] = _Note(last.start, last.line_end, (*last.scales, scale), last.one_row)
        else:
            line_start = text.rfind("\n", 0, match.start()) + 1
            line_end = text.find("\n", match.end())
            line_end = len(text) if line_end < 0 else line_end
            one_row = (_WORDS.search(text, line_start, match.start()) is not None
                       and _CELL.match(text, line_end) is not None)
            notes.append(_Note(match.start(), line_end, (scale,), one_row))
        previous_end = match.end()
    return tuple(notes)


def stated_scales(text: str) -> set[str]:
    """The scales a text announces for figures elsewhere in it ("in billions")."""
    return {scale for note in _notes(text) for scale in note.scales}


def _governing_scales(source: str, reading: _Reading, position: int) -> tuple[str, ...]:
    """The scales of the nearest note above the number. A note on one row is passed over once
    another row begins, and never counts for other rows. With no note above, the first table
    note below counts: a chunk may start in the middle of a table."""
    notes = _notes(source)
    above = [note for note in notes if note.start < position]
    for note in reversed(above):
        if not (note.one_row and _WORDS.search(reading.text, note.line_end, position)):
            return note.scales
    if above:
        return ()
    return next((note.scales for note in notes if not note.one_row), ())


def _under_a_ratio_title(reading: _Reading, position: int, candidate: NumberMention,
                         scale: str) -> bool:
    """True if a bare table cell may be a percentage: a short line at or above it has a title
    such as "% Change". A chunk does not keep the columns, so which cells stand under that
    title cannot be known. Money, numbers with thousands commas and prose are never accepted."""
    if (candidate.raw[0] in "$€£¥" or "," in candidate.raw
            or len(reading.line_of(position)) > _SHORT_LINE):
        return False
    title: Callable = (_PERCENT_TITLE if scale == "percent" else _BASIS_POINT_TITLE).search
    return any(len(line) <= _SHORT_LINE and _WORDS.search(line) and title(line)
               for line in reading.text[:position].split("\n"))


def matches_value(mention: NumberMention, value: Decimal, unit: str) -> bool:
    """The rounding rule, for exact tool results: true when `value`, expressed in the
    mention's scale and rounded to its number of decimals, gives the mention. Sign is
    ignored, because prose carries it in words ("fell by 1.2 points")."""
    if mention.irregular is not None:
        return False
    if (unit == "ratio") != (mention.scale in _RATIO_SCALES):
        # a ratio may also be written plainly ("0.47"); an amount is never a percentage
        if unit != "ratio" or mention.scale is not None:
            return False
    exact = abs(value) / _FACTORS[mention.scale]
    places = max(0, -mention.value.as_tuple().exponent)
    return exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP) == mention.value
