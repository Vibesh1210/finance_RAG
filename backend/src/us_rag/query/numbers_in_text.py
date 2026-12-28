"""Reading numbers out of written text (R1_lld.md §9).

One reader, used by the text lane's check stage and the agent's final check, so both agree
on what counts as a number. No model is involved and nothing is computed for an answer: a
number is only recognised and compared.

Not treated as numbers: document labels (Item 7, Part II, Note 5, 10-K, Exhibit 99.1, Q3),
citation markers, filing IDs, the numbering of a real list (1., 2., ...) and ordinals (3rd).

Number words are turned into digits before anything is read, in the answer and in the source
alike, so "nine hundred billion dollars" is 900 billion. Only words that form a quantity count
(`_WORD_FIGURE`): "one of the largest" and "three segments" are prose. Characters such as "¾"
and "⑨" become plain digits; one without an exact value ("⅓") counts as `joined_numbers`.

Known limits: small numbers in words without a unit ("two factories"), vague amounts ("billions
of dollars") and comparisons ("doubled", "a third of") are not seen; `text_mismatch` does not
compare sign and direction; nothing here knows what a figure refers to.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from functools import lru_cache
from itertools import groupby
from math import prod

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
        (r"\bEUR ?(?=\d)", "€"), (r"\bGBP ?(?=\d)", "£"), (r"\b(?:JPY|CNY|RMB) ?(?=\d)", "¥"),
        (r"\b(?:USD|CAD|AUD|CHF|INR|HKD) ?(?=\d)", "$"),          # USD500
        (r"(?<![\w.,])\.(?=\d)", "0."),                          # .5%
        (r"[.,]{2,}(?=\d)|(?<!\w),(?=\d)", " "),                 # ...500
    ))

# ---- characters that are numbers but not the digits 0 to 9 ----

_ODD_NUMBER = re.compile(r"[^\x00-\x7f]")
_FRACTION = re.compile(r"(?<![\d.,])(\d[\d,]*)?([¼½¾⅛⅜⅝⅞⅕⅖⅗⅘⅒⅙⅐⅑⅓⅔⅚↉])")
_RAISED_OR_LOWERED = ("<super>", "<sub>")  # m², CO₂: part of the word they are written on


def _plain_character(match: re.Match) -> str:
    char = match.group()
    if not char.isnumeric():
        return char
    if unicodedata.category(char) == "Nd":  # a digit of another script or width
        return str(unicodedata.digit(char))
    value = Fraction(unicodedata.numeric(char)).limit_denominator(1000)
    if value.denominator != 1 or unicodedata.category(char) not in ("No", "Nl"):
        return char  # a fraction, handled before; or a word of another script: no plain value
    if unicodedata.decomposition(char).startswith(_RAISED_OR_LOWERED):
        return str(value)
    return f" {value} "


def _plain_fraction(match: re.Match) -> str:
    """"2½" -> "2.5". A fraction that decimals cannot write exactly stays as it is."""
    value = Fraction(unicodedata.numeric(match[2])).limit_denominator(1000)
    if 1000 % value.denominator:
        return match.group()
    whole = Decimal((match[1] or "0").replace(",", ""))
    exact = whole + Decimal(value.numerator) / Decimal(value.denominator)
    return f"{'' if match[1] else ' '}{exact:f}"


# ---- number words ----

_UNITS = {word: n for n, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen"
    " sixteen seventeen eighteen nineteen".split())}
_TENS = {word: 10 * n for n, word in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), start=2)}
_BIG_VALUES = {"thousand": 10**3, "million": 10**6, "billion": 10**9, "trillion": 10**12}
_GAP = r"(?:[ \n]|[ ]?[-‐‑][ ]?)"
_GAP_BIG = r"(?:[ \n]|[ ]?[-‐‑–—][ ]?)"  # before "hundred" and up a long dash cannot be a range
_BIG = r"(?:thousand|million|billion|trillion)"
_UNIT = rf"(?:{'|'.join(sorted(_UNITS, key=len, reverse=True))})"
_TO_99 = rf"(?:(?:{'|'.join(_TENS)})(?:{_GAP}(?:one|two|three|four|five|six|seven|eight|nine))?|{_UNIT})\b"
_TO_999 = rf"(?:(?:{_TO_99}|an?){_GAP_BIG}hundred\b(?:{_GAP}(?:and{_GAP})?{_TO_99})?|{_TO_99})"
_DECIMALS = rf"(?:{_GAP}point(?:{_GAP}{_UNIT}\b)+|{_GAP}and{_GAP}a{_GAP}half\b)"
_COUNT = rf"(?:{_TO_999}{_DECIMALS}?|half{_GAP}an?|an?{_GAP}half|an?)"
# "one million, two hundred thousand" is one figure; "one million, two million" is two
_LOWER = "".join(
    rf"(?:(?:{'|'.join(f'(?<={big})' for big in above)}),?{_GAP}{_COUNT}{_GAP_BIG}{word}\b)?"
    for word, above in (("billion", ("trillion",)), ("million", ("trillion", "billion")),
                        ("thousand", ("trillion", "billion", "million"))))
_PERCENT_OR_DOLLARS = (
    r"(?=[ \n-]?(?:%|(?:percent|per cent|pct|percentage points?|basis points?|bps"
    r"|(?:U\.?S\.? )?dollars?|cents?)\b))")
_NO_ORDINAL = (rf"(?!{_GAP}(?:and{_GAP})?(?:first|second|third|fourth|fifth|sixth|seventh|eighth"
               r"|ninth)\b)")
_WORD_FIGURE = re.compile(
    # with million and so on: "nine hundred billion", "half a million", "two thousand and five"
    rf"\b(?P<big>{_COUNT}(?:{_GAP_BIG}{_BIG}\b)+{_LOWER}"
    rf"(?:(?<=thousand){_GAP}(?:and{_GAP})?{_TO_999})?)"
    # digits before several such words: "9 hundred billion"
    rf"|(?<![\w.,])(?P<digits>\d[\d,]*(?:\.\d+)?)(?P<powers>{_GAP_BIG}hundred\b(?:{_GAP_BIG}{_BIG}\b)*"
    rf"|(?:{_GAP_BIG}{_BIG}\b){{2,}})"
    # a unit: "five percent", "$ five"
    rf"|\b(?:{_TO_999}{_DECIMALS}?|half{_GAP}an?){_PERCENT_OR_DOLLARS}"
    rf"|(?:(?<=[$€£¥])|(?<=[$€£¥] )){_TO_999}{_DECIMALS}?"
    # the first half of a range: "five to seven percent"
    rf"|\b{_TO_999}(?={_GAP}(?:to|and|or){_GAP}{_TO_999}(?:{_GAP}{_BIG}\b|{_PERCENT_OR_DOLLARS}))"
    # no unit: only from _LEAST_PLAIN upwards
    rf"|\b(?P<plain>{_TO_999}){_NO_ORDINAL}",
    re.IGNORECASE)
_LEAST_PLAIN = 13  # "two of our ten segments" is prose, "forty-seven stores" is a figure
_GLUED = re.compile(rf"\b({_UNIT}|{'|'.join(_TENS)})(?=(?:hundred|{_BIG}|percent)\b)", re.IGNORECASE)
_LETTERS = re.compile(r"[a-z]+", re.IGNORECASE)


def _count_value(words: list[str]) -> Decimal:
    """Words without thousand, million and so on: "two hundred and five", "one point five"."""
    if "point" in words:
        at = words.index("point")
        return Decimal(f"{_count_value(words[:at])}.{''.join(str(_UNITS[w]) for w in words[at + 1:])}")
    if "half" in words:
        whole = words[:-3] if words[-3:] == ["and", "a", "half"] else []
        return _count_value(whole) + Decimal("0.5")
    value = 0
    for word in words:
        if word == "hundred":
            value *= 100
        elif word in ("a", "an"):
            value += 1
        elif word != "and":
            value += _UNITS.get(word, 0) + _TENS.get(word, 0)
    return Decimal(value)


def _word_figure(match: re.Match) -> str:
    """The figure in digits, with the scale word it ends with: "900 billion"."""
    words = [word.lower() for word in _LETTERS.findall(match["powers"] or match.group())]
    total, count, scale = Decimal(0), Decimal(0), None
    if match["digits"]:
        count = Decimal(match["digits"].replace(",", ""))
        if words[0] == "hundred":
            count, words = count * 100, words[1:]
    for is_big, group in groupby(words, key=lambda word: word in _BIG_VALUES):
        group = list(group)
        if is_big:
            total, count, scale = total + count * prod(_BIG_VALUES[w] for w in group), Decimal(0), group[-1]
        else:
            count, scale = _count_value(group), None
    value = total + count
    if match["plain"] and value < _LEAST_PLAIN:
        return match.group()
    written = f"{value / _BIG_VALUES[scale] if scale else value:f}"
    if "." in written:
        written = written.rstrip("0").rstrip(".")
    return f"{written} {scale}" if scale else written


# ---- labels, blanked out before numbers are read ----

_WORD_SCALE = (r"(?:percentage points?|basis points?|percent|per cent|pct|bps|thousands?|millions?"
               r"|billions?|trillions?|mln|mil|bln|bil|trn|tn|bn|mm)\b")
_NOT_AN_AMOUNT = rf"(?!\d|[.,]\d|\)?[ -]?\(?(?:in )?(?:%|{_WORD_SCALE}))"
_ITEM = rf"\d{{1,2}}(?:\.\d\d)?[A-C]?\b{_NOT_AN_AMOUNT}"
_ID = r"\d{10}-\d{2}-\d{6}"
_LABELS = re.compile(
    rf"\[ ?{_ID}(?: ?· ?(?:Item {_ITEM}|(?:Q[1-4] )?FY\d{{4}}|as.of \d{{4}}-\d\d-\d\d))* ?\]"
    rf"|\b{_ID}\b"
    r"|\[\s*[pr]\d+(?:\s*[,;]\s*[pr]\d+)*\s*\]"           # [p1], [r2, p3]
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
NO_SCALE = "states no scale for it"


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
    ends: tuple[tuple[int, int], ...]  # first and last position of each, with its $ and scale

    def line_of(self, position: int) -> str:
        end = self.text.find("\n", position)
        return self.text[self.text.rfind("\n", 0, position) + 1:end if end >= 0 else None]


def _tidy(text: str) -> str:
    if not text.isascii():
        text = _ODD_NUMBER.sub(_plain_character, _FRACTION.sub(_plain_fraction, text))
    for pattern, new in _TIDY:
        text = pattern.sub(new, text)
    return _WORD_FIGURE.sub(_word_figure, _GLUED.sub(r"\1 ", text))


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
    found = list(_NUMBER.finditer(text))
    return _Reading(text, tuple((m.start("number"), _mention(m, text)) for m in found),
                    tuple(m.span() for m in found))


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


@dataclass(frozen=True)
class PlacedNumber:
    mention: NumberMention
    start: int  # where it stands in `text_as_read`, with its currency sign and scale
    end: int


def text_as_read(text: str) -> str:
    """The text in the form its numbers are read from. Labels and citations are still there."""
    return _tidy(text)


def placed_numbers(text: str) -> list[PlacedNumber]:
    """`extract_numbers`, each with its place in `text_as_read(text)`."""
    reading = _read(text)
    return [PlacedNumber(mention, *span)
            for (_, mention), span in zip(reading.mentions, reading.ends, strict=True)]


def _has_no_plain_value(word: str) -> bool:
    """After tidying, a numeric character outside ASCII is one that `_tidy` could not convert."""
    return any(char.isnumeric() and not char.isascii() for char in word)


def joined_numbers(text: str) -> list[str]:
    """Digits joined to letters ("H100", "approx.500", "1.5e9") and numbers without a plain
    value ("⅓"), which extract_numbers does not read or reads in part. Names look the same as hidden figures, so the only safe comparison
    is letter for letter: `contains_joined`."""
    words = [w.rstrip(".,") for w in _JOINED.findall(_read(text).text)]
    return [w for w in words if (_LETTER_THEN_DIGIT.search(w) and not _FISCAL_YEAR.fullmatch(w))
            or _has_no_plain_value(w)]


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
    return f"states it in {stated.replace('_', ' ')}" if stated else NO_SCALE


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


# ---- a scale note above the passage, in the text of the same section ----

_TABLE_NOTE_END = re.compile(r"[:)]\s*$")
_LONG_LINE = 160         # no row name or table title is longer
_SENTENCE_END = re.compile(r"[.!?][\"'”’)]*$")
_INTRODUCES = re.compile(r"\b(?:was|were|is|are|follows?|following|below)\b.*:$", re.IGNORECASE)
_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
          r"|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
_PERIOD_LINE = re.compile(rf"(?:{_MONTH} \d{{1,2}}, ?|(?:Q[1-4] )?(?:FY|Fiscal )?)?(?:19|20)\d\d",
                          re.IGNORECASE)
_VALUE_LINE = re.compile(r"[$(—–-]*\s*\d[\d,.]*\s*\)?")
_NOT_MONEY = re.compile(
    r"\b(?:employees|associates|headcount|members|cardholders|customers|households|stores|warehouses"
    r"|clubs|shares|units?|counts?|number of|barrels|tons|acres|square feet|per|ratio|percent"
    r"|percentage|yield|tax rate|rate spread)\b|%",
    re.IGNORECASE)
_NOT_DOLLARS = re.compile(rf"\b{_PLURAL_SCALE} of (?!(?:US |U\.S\. )?dollars\b)", re.IGNORECASE)
_PER_UNIT = re.compile(r"(?: ?(?:to|and|or|[-–—]) ?\$ ?[\d.,]*\d)* ?(?:/|(?:per|an?|each|apiece)\b)",
                       re.IGNORECASE)
_ALL_AMOUNTS = re.compile(
    rf"\ball (?:dollar )?amounts\b[^.\n]{{0,60}}\bin {_PLURAL_SCALE}[^.\n]*", re.IGNORECASE)
_SOME_AMOUNTS = re.compile(r"\b(?:tables?|charts?|graphs?|schedules?|below|following)\b", re.IGNORECASE)


def scale_stated_above(mention: NumberMention, source: str, above: str) -> bool:
    """For a figure that is in `source` without a scale (`text_mismatch`: "states no scale for
    it"): does `above`, the text of the same section before `source`, state the figure's scale?

    1. The note of the same table, for a table cell. Going up from the figure, the first note
       decides, and the search ends where the table can no longer be the same one: at a
       sentence, an introduction ("... was as follows:"), or above a second row of periods.
    2. A statement about the whole section ("All amounts are presented in millions of dollars"),
       for money only: a "$" stands at the figure in the source, or it is a table cell. A table
       with a note of its own does not come here.
    A row that counts things or gives an amount per share is never money.

    A table is known only by its lines, because chunks do not keep table borders. A new table
    with neither a sentence, a note nor periods between is taken for the same one."""
    if mention.scale not in _BIG_VALUES or mention.irregular is not None:
        return False
    is_money = mention.raw[0] == "$"
    reading = _read(source)
    for position, candidate in reading.mentions:
        if candidate.value != mention.value or candidate.scale is not None or candidate.irregular:
            continue
        if is_money and _places(candidate.value) > 1 and mention.scale in ("thousand", "million"):
            continue  # cents: a price or an amount per share, whatever the note says
        line = reading.line_of(position).strip()
        if is_money and line.startswith("-"):
            continue  # "-22" is a change in percent; a negative amount stands in parentheses
        is_cell = _VALUE_LINE.fullmatch(line) is not None
        scales: tuple[str, ...] = ()
        if is_cell:
            line_start = reading.text.rfind("\n", 0, position) + 1
            before = f"{above}\n{reading.text[:line_start]}".split("\n")
            if is_money and _counts_things(before):
                continue
            scales, of_money = _table_note(before)
            if scales and is_money and not of_money:
                continue
        if scales:
            if mention.scale in (scales[:1] if is_money else scales):
                return True
        elif (is_money and (is_cell or candidate.raw[0] == "$")
                and _is_amount(reading, position, candidate)
                and mention.scale == _section_scale(above)):
            return True
    return False


def _is_prose(line: str) -> bool:
    """A line that cannot be a row name, a title or a cell of a table."""
    return (len(line) > _LONG_LINE or line.startswith("•")
            or (len(_WORDS.findall(line)) >= 3 and _SENTENCE_END.search(line) is not None)
            or _INTRODUCES.search(line) is not None)


def _counts_things(before: Sequence[str]) -> bool:
    """True if the row's name, the nearest line with words, is about something other than money."""
    name = next((line for line in reversed(before) if _WORDS.search(line)), "")
    return _NOT_MONEY.search(name) is not None


def _table_note(before: Sequence[str]) -> tuple[tuple[str, ...], bool]:
    """The scales of the note that governs the line after `before`, or (); and whether the note
    can be about money ("thousands of barrels daily" is not)."""
    kept: list[str] = []
    periods = 0            # lines in a row, going up, that name a period: a table's headings
    headings_seen = False
    for line in reversed(before):
        line = line.strip()
        if _is_prose(line):
            if _NOTE.search(line) and _TABLE_NOTE_END.search(line):
                kept.append(line)  # "... was as follows (in millions):"
            break
        if _PERIOD_LINE.fullmatch(line):
            periods += 1
            headings_seen = headings_seen or periods > 1  # one alone may be the name of a row
        elif line:
            if headings_seen and _VALUE_LINE.fullmatch(line):
                break
            periods = 0
        kept.append(line)
    table = "\n".join(reversed(kept))
    text = _read(table).text
    for note in reversed(_notes(table)):
        if not (note.one_row and _WORDS.search(text, note.line_end)):
            return note.scales, _NOT_DOLLARS.search(text, note.start, note.line_end) is None
    return (), True


def _is_amount(reading: _Reading, position: int, candidate: NumberMention) -> bool:
    """False for what a section's scale never covers: a price ("$65 per year"), and an amount of
    a million or more, which is written out in full."""
    if candidate.value >= 1_000_000 or candidate.is_year:
        return False
    end = next(end for start, end in reading.ends if start <= position < end)
    return _PER_UNIT.match(reading.text, end) is None


def _section_scale(above: str) -> str | None:
    """The one scale that the section states for all its amounts: in a sentence, or in a note
    that opens the section and is followed by prose, not by a table."""
    found = {match[1].lower() for match in _ALL_AMOUNTS.finditer(above)
             if not _SOME_AMOUNTS.search(match.group())}
    lines = (line for line in map(str.strip, above.split("\n")) if line)
    first = next(lines, "")
    if first.startswith("(") and first.endswith(")") and "amounts" in first.lower():
        follows = next((line for line in lines if _is_prose(line) or _VALUE_LINE.fullmatch(line)), "")
        note = _NOTE.search(first)
        if note and _is_prose(follows):
            found.add(_SCALE_WORDS[next(group for group in note.groups() if group).lower()])
    return found.pop() if len(found) == 1 else None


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
    """The rounding rule, for exact tool results: true when `value`, expressed in the mention's
    scale and rounded to the decimals the mention is written with, gives the mention.

    Real rounding keeps at least two significant digits: 619 billion is not "about 1 trillion".
    With one digit the figure must be exact ("5 billion" for 5,000,000,000). One exception: a
    percentage may be written to a tenth of a point ("0.7%"), the form everyone uses.
    A whole number without a unit ("7") is a count, never a ratio or an amount per share.
    Sign is ignored here, because prose carries it in words; the agent's check compares it."""
    exact = _in_the_mentions_scale(mention, value, unit)
    if exact is None:
        return False
    if mention.value == exact:
        return True
    places = _places(mention.value)
    digits = len(mention.value.as_tuple().digits) if mention.value else 0
    if digits < 2 and not (digits and places and mention.scale == "percent"):
        return False
    return _round(exact, places) == mention.value


def finer_form(mention: NumberMention, value: Decimal, unit: str) -> str | None:
    """How to write a figure that is `value` rounded too coarsely for `matches_value`: "6.4%" for
    "6%". None if the figure is right as it is, or is not a rounding of `value` at all."""
    exact = _in_the_mentions_scale(mention, value, unit)
    if (exact is None or matches_value(mention, value, unit)
            or _round(exact, _places(mention.value)) != mention.value):
        return None
    for places in range(_places(mention.value) + 1, 7):
        finer = _round(exact, places)
        if matches_value(replace(mention, value=finer), value, unit):
            return re.sub(r"\d[\d.,]*", f"{finer:,f}", mention.raw, count=1)
    return None


def _places(value: Decimal) -> int:
    return max(0, -value.as_tuple().exponent)


def _round(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _in_the_mentions_scale(mention: NumberMention, value: Decimal, unit: str) -> Decimal | None:
    """The size of `value` in the scale the mention is written in; None if the two cannot be the
    same kind of figure."""
    if mention.irregular is not None:
        return None
    if (unit == "ratio") != (mention.scale in _RATIO_SCALES):
        # a ratio may also be written plainly ("0.47"); an amount is never a percentage
        if unit != "ratio" or mention.scale is not None:
            return None
    has_currency = mention.raw[0] in "$€£¥"
    if unit != "USD" and mention.scale is None and not _places(mention.value) and not has_currency:
        return None
    if has_currency and (unit == "ratio" or mention.raw[0] != "$"):
        return None
    return abs(value) / _FACTORS[mention.scale]
