"""The numbers lane: a metric question -> one exact, cited sentence (HLD §8.3). No model.

The old entry point `answer()` and the new one `ask()` share this implementation. A question
that needs a calculation is not answered here: it is handed to the agent (R1_lld.md §11).

The rule: a figure is given only when EVERY word of the question is accounted for. read_question()
takes out the companies, the metrics, the periods it fully understood and the words in _HARMLESS.
Any word still left means that this is not a plain lookup, and the lane does not answer. So a
phrase nobody thought of costs an answer, never a wrong figure. To make the lane accept more,
extend _HARMLESS; no list of dangerous words has to be complete.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal

import psycopg

from us_rag.entities import resolve_one
from us_rag.query.metrics import (
    INSTANT,
    Abstention,
    _to_dt,
    derived_margin,
    metric_value,
    q4_value,
    resolve_mapping,
    year_to_date_inputs,
)
from us_rag.query.types import POSTURE, Answer
from us_rag.query.verify import verify
from us_rag.store.seed import ALIASES

METRIC_KEYS = [
    ("gross profit margin", "gross_margin"),
    ("diluted earnings per share", "diluted_eps"), ("diluted eps", "diluted_eps"),
    ("earnings per share", "diluted_eps"), ("total net sales", "revenue"),
    ("net sales", "revenue"), ("total revenues", "revenue"), ("total revenue", "revenue"),
    ("gross margin", "gross_margin"), ("gross profit", "gross_profit"),
    ("cost of revenue", "cost_of_revenue"), ("net income", "net_income"),
    ("operating income", "operating_income"), ("total assets", "total_assets"),
    ("total liabilities", "total_liabilities"), ("stockholders equity", "stockholders_equity"),
    ("shareholders equity", "stockholders_equity"), ("operating cash flow", "operating_cash_flow"),
    ("capital expenditure", "capital_expenditure"), ("revenue", "revenue"), ("sales", "revenue"),
    ("eps", "diluted_eps"),
]


# Words that ask for something computed from several figures. The router uses the same test, so
# the two cannot disagree about what a calculation is.
_CALCULATION = re.compile(
    r"\b(?:grow(?:s|n|ing|th)?|grew|cagr|how fast|yoy|year[- ](?:over|on)[- ]year)\b"
    r"|\b(?:chang|increas|decreas|declin|improv)(?:e|es|ed|ing)?\b"
    r"|\b(?:rise|rose|risen|fall|fell|fallen|drop(?:ped)?)\b"
    r"|\b(?:difference|ratio|average|sum|combined|cumulative|plus|together|altogether|aggregate)\b"
    r"|\btotal of\b|\bleft (?:over )?after\b"
    r"|\bgains?\b(?! on)|\b(?:gap|spread) between\b|\bmean of\b|\bannuali[sz]ed\b"
    r"|\b(?:share|percentage|fraction|proportion) of (?:its|their)\b"
    r"|\badd(?:ed)? (?:up|together)\b|\bby (?:how (?:much|many)|what (?:amount|percent\w*))\b"
    r"|\bhow much (?:was|were|is|are)\b.*\b(?:up|down)\b"
    r"|\b(?:what|which) (?:percent(?:age)?|share|fraction) of\b|\bas a (?:percent(?:age)?|share|fraction|proportion) of\b"
    r"|\b(?:minus|less)\b|\bdivided by\b|\brelative to\b"
    r"|\bhow (?:much|many times) (?:more|less|higher|lower|larger|bigger|smaller|greater)\b"
    # margins other than gross margin, which the lane has: "operating margin", "net income margin"
    r"|(?<!gross )\b(?:net|operating|profit|income|pre-?tax|ebitda) (?:income |profit )?margins?\b"
)


def calculation_requested(question: str) -> bool:
    """Does the question ask for growth, a change, a difference or a ratio, rather than for a
    figure as reported?"""
    return read_question(question).calculation


@dataclass(frozen=True)
class NumbersOutcome:
    """The answer, and why the agent should take over, if it should.

    `escalate` is set when the question needs a calculation this lane cannot do ("How fast did
    revenue grow?"). `answer` is then an abstention, returned as it is when the agent is off."""

    answer: Answer
    escalate: str | None = None
    missing: tuple[Abstention, ...] = ()  # each figure not found, in the original wording


def extract_metric_key(question: str) -> str | None:
    q = question.lower()
    for keyword, key in METRIC_KEYS:
        if keyword in q:
            return key
    return None


# ---- every metric a question names ----

_PER_SHARE = r"(?:earnings|(?:net )?income) per (?:diluted )?(?:common )?share|eps"
_METRIC_NAMES: list[tuple[str | None, str]] = [
    # "Total net sales and revenues" is one line of a filing. Without "total" they are two metrics.
    ("revenue", r"(?:total )?(?:net )?revenues?(?: \(sales to customers)?"
                r"|(?:total|consolidated) (?:net )?sales and revenues?"),
    ("net_sales", r"(?:total )?net sales"),
    ("sales", r"(?:total )?sales(?: to customers)?"),
    ("cost_of_revenue", r"costs? of (?:net )?(?:revenues?|sales|goods sold)|cogs"),
    ("gross_profit", r"gross profits?"),
    ("gross_margin", r"gross (?:profit )?margins?(?: percentages?)?"),
    ("operating_income", r"operating (?:incomes?|profits?)|income from operations"),
    ("net_income", r"net (?:incomes?|profits?|earnings)(?: after tax(?:es)?)?"),
    ("diluted_eps", rf"(?:diluted )?(?:{_PER_SHARE})"),
    ("total_assets", r"total assets"),
    ("total_liabilities", r"total liabilities"),
    ("stockholders_equity", r"(?:total )?(?:stock|share)holders?'?s?'? equity"),
    ("operating_cash_flow", r"operating cash flows?|cash flows? from operat(?:ions|ing activities)"
                            r"|(?:net )?cash (?:provided by|from) operating activities"),
    ("capital_expenditure", r"capital expenditures?|capex"),
    # Not held, or too vague to mean one metric. They are read so that they can be named, and so
    # that "deferred revenue" is never answered with revenue.
    (None, r"free cash flows?|cash flows?|cash and (?:cash )?equivalents"
           r"|(?:deferred|unearned) revenues?|(?:comparable|same-store) (?:store )?sales"
           r"|(?:revenues?|sales) per \w+|sales and other operating revenues?|sales tax(?:es)?"
           rf"|basic (?:{_PER_SHARE})"
           r"|(?:net )?interest (?:income|expenses?)|comprehensive income|gross income"
           r"|pre-?tax (?:income|profits?)|income before (?:income )?tax(?:es)?|income tax(?:es)?"
           r"|return on \w+|(?:(?:total )?(?:current|net|intangible|other|fixed) )?(?:assets|liabilities)"
           r"|ebitda|operating expenses?|research and development(?: expenses?)?|r&d|sg&a"
           r"|(?:total |long-term )?debt|dividends?|inventor(?:y|ies)|book value"
           r"|(?:(?:operating|net|profit) )?margins?|profits?|income|earnings|equity"),
    ("", r"income statements?|earnings (?:release|report|statement)s?|cash flow statements?|balance sheets?"
         r"|statements? of (?:income|operations|earnings|cash flows?)"),
]
# Every metric that can be looked up. The agent's and the MCP server's tools take exactly these.
HELD_METRICS = tuple(key for key, _ in _METRIC_NAMES if key)
SALES_METRICS = frozenset(("revenue", "net_sales", "sales"))  # one line for some companies only
_METRIC_PATTERNS = [(key, re.compile(rf"\b(?:{names})\b")) for key, names in _METRIC_NAMES]
_EPS = r"(?:eps|earnings per share)"
_KINDS = r"(?:basic (?:and|&) diluted|diluted (?:and|&) basic)"
_EPS_KINDS = re.compile(rf"\b{_EPS}[\s,(:-]*(?:both )?{_KINDS}\b\)?|\b{_KINDS} {_EPS}\b")
_EPS_KIND = re.compile(rf"\b{_EPS}\s*[(,-]\s*(basic|undiluted|diluted)\b\)?|\b(undiluted) {_EPS}\b")
_SHARED_NOUN = re.compile(  # "operating and net income"
    r"\b((?:gross|operating|net)(?:(?:\s*,\s*|\s+)(?:(?:and|or|&)\s+)?(?:gross|operating|net)\b)+)"
    r"\s+(profits?|income|margins?)\b")


def _spell_out(text: str) -> str:
    """"operating and net income" -> "operating income, net income"; "EPS (basic)" -> "basic eps"."""
    text = _EPS_KINDS.sub("basic eps and diluted eps", text)
    text = _EPS_KIND.sub(lambda m: "diluted eps" if m[1] == "diluted" else "basic eps", text)
    text = _SHARED_NOUN.sub(
        lambda m: ", ".join(f"{word} {m[2]}" for word in re.findall(r"gross|operating|net", m[1])),
        text)
    return re.sub(r"\btotal (assets|liabilities) (and|or|&) (assets|liabilities)\b",
                  r"total \1 \2 total \3", text)


def read_metrics(question: str) -> list[tuple[str | None, str]]:
    """Every metric the question names, once each and in the order asked, as (key, name). The
    key is None for a metric that cannot be looked up.

    Where names overlap, the one that starts first counts, and of those the longest: "cost of
    revenue" is not also "revenue"."""
    text = _spell_out(question.lower().replace("’", "'"))
    found = [(key, _label(key) if key else text[begin:end])
             for begin, end, key in _metric_spans(text) if key != ""]
    return list(dict.fromkeys(found))


def _metric_spans(text: str) -> list[tuple[int, int, str | None]]:
    """(start, end, key) of each metric name, left to right and without overlaps. The key is
    None for a metric that cannot be looked up, "" for words that only look like one."""
    matches = sorted(((m.start(), -m.end(), key or "", key)
                      for key, pattern in _METRIC_PATTERNS for m in pattern.finditer(text)),
                     key=lambda match: match[:3])
    spans, reached = [], 0
    for begin, minus_end, _, key in matches:
        if begin >= reached:
            reached = -minus_end
            spans.append((begin, reached, key))
    return spans


# ---- the agent's guard: is a figure for one product or segment asked for? ----
# Used only by router.segment_named(). An agent question is free text ("why did it fall because of
# lower demand"), so the rule of read_question(), every word accounted for, cannot be used there.

_ALIASES = sorted((a.lower() for names in ALIASES.values() for a in names), key=len, reverse=True)
_COMPANY = re.compile(
    rf"\b(?P<alias>{'|'.join(map(re.escape, _ALIASES))})"
    r"(?:,? (?:wholesale|inc|corp(?:oration)?|(?:& )?co(?:mpany)?)\b\.?)*(?:'s|')?(?!\w)")
TICKER_END = r"\b(?!\s+(?i:of)\b)"  # "COST OF REVENUE" does not name Costco
_TICKER = re.compile(rf"\b(?P<ticker>{'|'.join(ALIASES)}){TICKER_END}(?:'s|')?")
_QUESTION_WORD = re.compile(r"[§¤¢]|[a-z0-9&$][a-z0-9&.'/$-]*|[,;:()?!\"]")
# Words that leave the figure the company's own: the look goes on past them.
_LOOK_PAST = frozenset(
    "the a an total net overall annual yearly quarterly quarter quarters year years full fiscal"
    " fy wide companywide company consolidated combined aggregate worldwide global gaap reported"
    " official audited actual exact final cumulative latest last recent most previous prior current same own"
    " entire whole operating headline bottom line its their our your first second third fourth end"
    " ended ending week weeks month months january february march april may june july august"
    " september october november december jan feb mar apr jun jul aug sep sept oct nov dec inc"
    " corp corporation co business businesses operations diluted average compound"
    " shareholders stockholders".split())
# Words that end the look: the metric has no qualifier. Anything in neither list is taken for a
# product or segment, because a wrong lane costs less than a wrong number.
_LOOK_ENDS = frozenset(
    "what which who whose when where how why much many is are was were be been do does did has"
    " have had having will would can could should i me my we you they it he this that these those"
    " there and or nor but if so then than as with without versus vs between of for in on at to"
    " from by per about during through until since before after over under against around while"
    " because due plus minus both each every either all any some no not only just also more less"
    " higher lower larger smaller bigger greater better highest lowest largest report reports"
    " reporting generate generates generated make makes made earn earns earned post posts posted"
    " book books booked record records recorded bring brings brought take took get got see saw"
    " show shows shown give gives gave given tell tells told say says said state states stated"
    " disclose discloses disclosed list lists find know keep kept achieve achieved deliver"
    " delivered produce produced realize realized recognize recognized spend spent pay paid use"
    " used hold held owned owe owed finish finished reach reached left remaining totaled compare"
    " compares compared include includes including provide provided announce announced file filed"
    " publish published please display want need like look management companies firm bank filing"
    " filings form statement statements results result figure figures number numbers value amount"
    " according period periods date time order terms addition case detail words million millions"
    " billion billions thousands dollars usd cents ratio percentage percent rate sec edgar share"
    " data respectively biggest smallest up down flat attributable related tied"
    " drove drive drives driven cause causes caused explain explains explained behind led affect"
    " affects affected contribute contributes contributed difference"
    " fast faster fastest slow slower slowest strong stronger strongest".split())
# Where a product or segment stands after the metric: "revenue from iPhone", "how much revenue did
# Services make", "revenue (iPhone)", "how much of the revenue was iPhone".
_AFTER = frozenset(("from", "for", "of", "in", "at", "by", "within", "across", "via", "that", "(",
                    "did", "does", "do", "has", "have", "was", "were", "is", "are",
                    "excluding", "without", "outside", "ex", "except", "besides"))
_SKIPPED_AFTER = frozenset(("highest", "lowest", "largest", "greater", "data"))  # "from its largest customers"
_PARTS = frozenset("share percentage percent portion fraction proportion part".split())
# For the agent, which may choose any metric, growth itself is a figure: "how fast did Azure grow"
_CHANGE = re.compile(
    r"\b(?:grow(?:s|n|ing|th)?|grew|(?:chang|increas|decreas|declin|improv)(?:e|es|ed|ing)?|rise|rose"
    r"|risen|fall|fell|fallen|drop(?:ped)?)\b")
_FORM = re.compile(r"(?:10-[kq]|8-k)(?:/a)?")
_YEAR_ON_YEAR = re.compile(r"\byear[- ](?:over|on)[- ]year\b|\byoy\b")


def segment_qualifier(question: str) -> str | None:
    """The word that makes a figure a product's or segment's own ("iphone" in "Apple's iPhone
    revenue"), or None when the question asks for the company's figure.

    It is looked for in three places: directly before each metric; after it, where a product
    usually stands (_AFTER); and as the subject of the question ("how much did iPhone contribute
    to revenue", "iPhone's share of revenue"). Metrics that are not held and words of growth count
    too, because the agent may look up any metric."""
    text = _COMPANY.sub(" § ", _spell_out(
        _TICKER.sub(" § ", question.replace("’", "'")).lower()))
    for begin, end, key in reversed(_metric_spans(text)):
        text = f"{text[:begin]} {'¤' if key else '¢'} {text[end:]}"
    text = _CHANGE.sub(" ¢ ", _YEAR_ON_YEAR.sub(" ", text))
    words = [w.removesuffix("'s").strip(".'") for w in _QUESTION_WORD.findall(text)]
    metrics = [i for i, word in enumerate(words) if word in "¤¢"]
    if not metrics and "how much" not in " ".join(words):
        return None
    for i in metrics:
        if found := _qualifier(reversed(words[:i]), past_company=False):
            return found
    for i, word in enumerate(words):
        if word in _PARTS and words[i + 1:i + 2] == ["of"]:
            while i and words[i - 1] in ("as", "a", "the"):  # "Azure as a percentage of revenue"
                i -= 1
            found = _qualifier(reversed(words[:i]), past_company=False)
        elif _product_may_follow(words, i, bool(metrics) and i > metrics[0]):
            found = _qualifier(iter(words[i + 1:]), past_company=True)
        else:
            continue
        if found:
            return found
    return None


def _product_may_follow(words: list[str], i: int, after_metric: bool) -> bool:
    word, before = words[i], words[i - 1] if i else ""
    if word in ("did", "does", "do"):
        return True
    if word in ("was", "were", "is", "are") and "much" in words[max(0, i - 2):i]:  # how much (bigger) was
        return True
    if not after_metric:
        return False
    if word == "to":
        return before in ("attributable", "related", "tied")
    return word in _AFTER and not (word == "of" and before in ("because", "result"))


def _qualifier(words: Iterable[str], *, past_company: bool) -> str | None:
    for word in words:
        if past_company and (word == "§" or word in _SKIPPED_AFTER):
            continue
        if word in _LOOK_ENDS or not word[:1].isalnum():
            return None
        if not _FORM.fullmatch(word) and not all(
                part in _LOOK_PAST or part[:1].isdigit() or re.fullmatch(r"q\d|(?:fy)?\d+", part)
                   for part in word.split("-") if part):
            return word
    return None


def _label(key: str) -> str:
    return key.replace("_", " ")


def extract_period(question: str) -> str | None:
    q = question.lower()
    if m := re.search(r"q([1-4])\s*fy\s*(\d{4})", q):
        return f"Q{m.group(1)} FY{m.group(2)}"
    if m := re.search(r"(first|second|third|fourth)[- ]quarter\s+(?:of\s+)?(\d{4})", q):
        n = {"first": 1, "second": 2, "third": 3, "fourth": 4}[m.group(1)]
        return f"Q{n} FY{m.group(2)}"
    if m := re.search(r"q([1-4])\s+(?:fy\s*)?(\d{4})", q):
        return f"Q{m.group(1)} FY{m.group(2)}"
    if m := re.search(r"\bfy\s*(\d{4})", q):
        return f"FY{m.group(1)}"
    if m := re.search(r"fiscal(?:\s+year)?\s+(?:ended\s+\w+\s+\d{1,2},?\s+)?(\d{4})", q):
        return f"FY{m.group(1)}"
    if m := re.search(r"ended\s+\w+\s+\d{1,2},?\s+(\d{4})", q):
        return f"FY{m.group(1)}"
    return None


# ---- every period a question names ----

BARE_YEAR = "bare calendar year is ambiguous vs the fiscal year"
QUARTER_YEAR = "'Q# YYYY' is ambiguous: fiscal vs calendar quarter"
QUARTER_OR_YEAR = "it can mean that quarter of both years, or the quarter and a full year"
DAY_AND_YEAR = "it names both the period ended {end} and fiscal {year}, and it is not clear which is meant"
WHICH_MEASURE = ("it does not say which measure is meant: revenue (all that came in from sales) or net"
                 " income (what was left after all costs)")
# "How much money did Apple make": a figure is asked for, and not which
_MADE = re.compile(r"\bhow much\b(?: money)?.*\b(?:make|made|earn|earned)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Period:
    """A period as the question gives it: by label, by last day, or both. What it is for a company
    is looked up in `fiscal_calendars` when the question is answered (_resolve)."""

    label: str = ""   # "FY2025", "Q3 FY2025"
    end: str = ""     # "2025-06-28", or "2025-06" when only the month is given
    length: str = ""  # of a period given by its last day: "year", "quarter", "Q3", "13 weeks", ...
    within: int | None = None  # the fiscal year named beside the last day; it must be the period's own

    @property
    def is_year(self) -> bool:
        return self.label.startswith("FY") or self.length in ("year", "12 months")

    @property
    def is_quarter(self) -> bool:
        return self.label.startswith("Q") or self.length[:1] in ("q", "Q") or self.length == "3 months"

    def __str__(self) -> str:
        length = {"day": "the day", "period": "the period ended"}.get(self.length)
        return self.label or f"{length or f'the {self.length} ended'} {self.end}"


_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1st": 1, "2nd": 2, "3rd": 3,
             "4th": 4}
_ORDINAL = rf"(?:{'|'.join(_ORDINALS)})"
_NUMBERS = {word: n for n, word in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen".split(), 1)} | {
    "twenty-six": 26, "thirty-nine": 39, "fifty-two": 52, "fifty-three": 53}
_NUMBER = rf"(?:{'|'.join(sorted(_NUMBERS, key=len, reverse=True))}|\d{{1,2}})"
_YEAR = r"(?:19|20)\d\d"
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
          r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?")
_DATE = (rf"(?:{_MONTH}\s+(?:\d{{1,2}}(?:st|nd|rd|th)?,?\s+)?{_YEAR}\b"
         rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH},?\s+{_YEAR}\b|\b{_YEAR}-\d\d-\d\d\b)")
_LENGTH = (rf"(?:{_NUMBER}[\s-]+)?(?:(?:fiscal|calendar)[\s-]+)?(?:year|quarter|month|week|half|period)s?"
           r"(?:[\s-]+periods?)?")
_QUARTER_WORDS = re.compile(
    rf"\b{_ORDINAL}(?:-?(?:\s*,\s*|\s+)(?:(?:and|or|to|through)\s+)?(?:the\s+)?{_ORDINAL})*"
    r"[\s-]+(?:fiscal[\s-]+)?quarters?\b")
_ALL_QUARTERS = re.compile(r"\b(?:each|every)\s+(?:fiscal\s+)?quarter\b|\b(?:the|all)\s+four\s+quarters\b")
_FIRST_QUARTERS = re.compile(r"\bfirst\s+(two|three)\s+(?:fiscal\s+)?quarters\b")
_YEARS_FIRST = re.compile(  # "the 2024 and 2025 fiscal years"
    rf"\b({_YEAR}(?:[\s,]+(?:and\s+|or\s+|to\s+)?{_YEAR})*)\s+fiscal\s+years?\b(?!\s+{_YEAR})")
_FISCAL_WORD = r"(?<![a-z])(?:fy|fiscal(?:[\s-]+years?(?:[\s-]+end)?)?)[\s-]*'?"
_WHOLE = r"\b(?!\s*/\s*\d|\s*-\s*\d\d?\b)"  # "FY2024/25" does not say which year
_FISCAL = rf"{_FISCAL_WORD}({_YEAR}){_WHOLE}"
_TOKEN = re.compile(
    rf"(?P<source>\b{_YEAR}\s+(?:10-[kq]|annual report|quarterly report|filings?)\b)"
    rf"|(?P<ended>\b(?:(?P<length>{_LENGTH})[\s,]+(?:(?:that|which)\s+)?)?(?:ended|ending)\s+"
    rf"(?:(?:on|in|at)\s+)?(?P<end>{_DATE}))"
    rf"|(?P<fiscal>{_FISCAL_WORD}(?P<fiscal_year>{_YEAR}){_WHOLE})"
    rf"|(?P<short>(?<![a-z])(?:fy|fiscal(?:[\s-]+year)?)\s*'?(?P<short_year>\d\d){_WHOLE}(?![\s-]*weeks?))"
    rf"|(?P<day>(?<!\w){_DATE})"
    rf"|(?P<year>\b(?P<bare_year>{_YEAR}){_WHOLE})"
    r"|(?P<q>\bq(?P<q_number>[1-4])(?!\d))|(?P<ordinal>\bo(?P<ordinal_number>[1-4])\b)")
# years given by counting from a named one. Only labels are counted; their dates are looked up
_YEARS_TO = re.compile(
    rf"\b(?:over\s+)?(?:the\s+)?(?:(?:last|past|most recent)\s+)?({_NUMBER})\s+(?:fiscal\s+)?years\s+(?:that\s+)?"
    r"(?:(?:ended|ending)(?:\s+(?:with|in|at))?|through|up\s+to|to)"
    rf"(?:\s+and\s+including)?\s+(?:the\s+end\s+of\s+)?{_FISCAL}")
_YEAR_BESIDE = re.compile(
    rf"\b(?:the\s+)?(?:fiscal\s+)?year\s+(?:immediately\s+)?(before|prior\s+to|preceding|after|following)\s+{_FISCAL}")
_AND_PRIOR_YEAR = re.compile(
    rf"({_FISCAL}(?:'s)?(?:\s*¤)?[\s,]*(?:and|&|or|vs\.?|versus|against|as well as|(?:compared?\s+)?(?:to|with))"
    r"\s+(?:(?:in|for|that\s+of)\s+)?)(?:(?:the|its)\s+)?"
    r"(?:(?:prior|previous|preceding)\s+(?:fiscal\s+)?year|(?:fiscal\s+)?year\s+(?:before|prior|earlier))\b(?:'s)?")
# the words between two periods
_RANGE = re.compile(r"\s*(?:to|through|-|–|—)\s*(?:the\s+)?")
_LIST = re.compile(r"[\s,]*(?:(?:and|or|&|/|versus|vs\.?|compared (?:to|with))[\s,]*)?"
                   r"(?:(?:for|in|of)\s+)?(?:the\s+)?")
_AND = re.compile(r"[\s,]*(?:and|or|&|versus|vs\.?)\s+(?:(?:for|in)\s+)?(?:the\s+)?")
_HAS = re.compile(r"(?:'s)?[\s,(]*")
_DESCRIBES = re.compile(r"[\s,(]*(?:(?:which|that)\s+)?(?:the\s+)?")
_OF = re.compile(r"[\s,-]*(?:(?:of|in|for)\s+)?(?:the\s+)?")


def _through(first: int, last: int) -> list[int]:
    """The numbers after `first` up to `last`, in either direction."""
    step = 1 if last >= first else -1
    return list(range(first + step, last + step, step))


def _count(word: str) -> int:
    return _NUMBERS.get(word) or int(word)


def _last_day(text: str) -> str:
    """"June 28, 2025" -> "2025-06-28"; "June 2025" -> "2025-06"."""
    if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        return text
    year = re.search(_YEAR, text)[0]
    month = _MONTHS.index(re.search(r"[a-z]{3}", re.sub(r"\d(?:st|nd|rd|th)|\bof\b", "", text))[0]) + 1
    day = re.search(r"\b\d{1,2}(?!\d)", text.replace(year, ""))
    return f"{year}-{month:02}" + (f"-{int(day[0]):02}" if day else "")


def _length(text: str | None) -> str:
    """"13 weeks" -> "13 weeks"; "three-month period" -> "3 months"; "fiscal years" -> "year"."""
    if not text:
        return "period"
    number = re.match(rf"{_NUMBER}(?=[\s-])", text)
    unit = re.search(r"year|quarter|month|week|half|period", text)[0]
    count = _count(number[0]) if number else 1
    if unit in ("month", "week"):
        return f"{count} {unit}s"
    return unit if count == 1 else f"{count} {unit}s"


def read_periods(question: str) -> tuple[list[Period], str | None]:
    """Every fiscal period the question names, in the order asked, and why it must be asked
    back instead, if it must ("in 2024 and fiscal 2025": is 2024 a calendar year?).

    "Q1 and Q2 of fiscal 2025" -> Q1 FY2025, Q2 FY2025. A range includes what lies between its
    ends. A period that cannot be read gives an empty list, never the full year in place of a
    quarter; read_question() then finds its words left over."""
    return _take_periods(question.lower().replace("’", "'"))[:2]


def _take_periods(text: str) -> tuple[list[Period], str | None, str]:
    """(periods, why to ask back, the text with every word that was understood replaced by ‡)."""
    text = _YEARS_FIRST.sub(r"fiscal \1", text)
    text = _ALL_QUARTERS.sub("o1, o2, o3, o4", text)
    text = _FIRST_QUARTERS.sub(lambda m: "o1, o2, o3" if m[1] == "three" else "o1, o2", text)
    text = _QUARTER_WORDS.sub(lambda m: re.sub(rf"\b{_ORDINAL}\b", lambda o: f"o{_ORDINALS[o[0]]}",
                                               re.sub(r"[\s-]+(?:fiscal[\s-]+)?quarters?$", "", m[0])),
                              text)
    text = re.sub(r"\b([1-4])q(?=[\s,]|fy)", r"q\1", text)  # "1Q FY2025"
    if not re.search(r"\b[qo][1-4](?!\d)|\bquarter", text):  # else "the prior year" may be a quarter's
        text = _YEARS_TO.sub(_count_years, text)
        text = _YEAR_BESIDE.sub(
            lambda m: f"fiscal {int(m[2]) + (1 if m[1] in ('after', 'following') else -1)}", text)
        text = _AND_PRIOR_YEAR.sub(lambda m: f"{m[1]}fiscal {int(m[2]) - 1}", text)
    text = re.sub(r"\b5[23][\s-]week\s+(?=(?:fiscal\s+)?year)", "", text)  # "its 53-week fiscal year 2025"
    tokens = list(_TOKEN.finditer(text))
    kept = [m for m in tokens if not m["source"]]
    links: list[tuple[int, int]] = []
    periods, unclear = _read_tokens(text, kept, links)
    for begin, end in sorted([m.span() for m in tokens] + links, reverse=True):
        text = f"{text[:begin]} ‡ {text[end:]}"
    return periods, unclear, text


def _count_years(m: re.Match) -> str:
    count, last = _count(m[1]), int(m[2])
    if not 1 <= count <= 10:
        return m[0]
    return ", ".join(f"fiscal {year}" for year in range(last - count + 1, last + 1))


def _read_tokens(text: str, tokens: list[re.Match],
                 links: list[tuple[int, int]]) -> tuple[list[Period], str | None]:
    """Turns the tokens into periods. The words of a range ("from", "to") go into `links`: they
    are understood here, and nowhere else."""

    def is_quarter(i: int) -> bool:
        return i < len(tokens) and bool(tokens[i]["q"] or tokens[i]["ordinal"])

    def number(i: int) -> int:
        return int(tokens[i]["q_number"] or tokens[i]["ordinal_number"])

    def between(i: int) -> tuple[int, int]:
        return tokens[i - 1].end(), tokens[i].start()

    def joined(i: int, words: re.Pattern) -> bool:
        """Is token i linked to the one before it by nothing but these words?"""
        return 0 < i < len(tokens) and bool(words.fullmatch(text, *between(i)))

    def take_range(i: int, first: int) -> None:
        links.append(between(i))
        if opened := re.search(r"\b(?:from|between)\s+(?:the\s+)?$", text[:tokens[first].start()]):
            links.append(opened.span())

    periods: list[Period] = []
    waiting: list[int] = []      # quarters whose year has not come yet
    year: int | None = None      # the year read last
    quarters: list[int] = []     # its quarters; empty for a full year
    after_year = False           # was the token before this one a period's year?
    range_from: tuple[int, int] | None = None  # "Q3 FY2024 to ...": where the range starts
    started = 0                  # the token at which the period read last began

    def add(*labels: str) -> None:
        periods.extend(Period(label) for label in labels)

    i = 0
    while i < len(tokens):
        token = tokens[i]
        if is_quarter(i):
            if waiting and joined(i, _RANGE):
                waiting += _through(waiting[-1], number(i))
                take_range(i, i - 1)
            else:
                if not waiting and after_year and len(quarters) == 1 and joined(i, _RANGE):
                    range_from = (year, quarters[0])
                    take_range(i, started)
                if not waiting:
                    started = i
                waiting.append(number(i))
            after_year = False
            i += 1
            continue

        if token["ended"] or token["day"]:
            end = _last_day(token["end"] or token["day"])
            if token["ended"] and waiting:  # "the third quarter ended June 28, 2025"
                if len(waiting) > 1 or token["length"] or not joined(i, _DESCRIBES):
                    return [], None
                periods.append(Period(end=end, length=f"Q{waiting.pop()}"))
            elif token["ended"] and after_year and joined(i, _DESCRIBES):
                periods[-1] = Period(periods[-1].label, end)  # "Q3 FY2025, which ended ...": checked later
            elif token["ended"]:
                periods.append(Period(end=end, length=_length(token["length"])))
            elif periods and periods[-1].end and not periods[-1].label and joined(i, _LIST):
                periods.append(Period(end=end, length=periods[-1].length))
            else:
                periods.append(Period(end=end, length="day" if len(end) > 7 else "1 months"))
            after_year = False
            i += 1
            continue

        in_list = after_year and (joined(i, _LIST) or joined(i, _RANGE))
        this = (2000 + int(token["short_year"]) if token["short_year"]
                else int(token["fiscal_year"] or token["bare_year"]))
        explicit = bool(token["fiscal"] or token["short"])
        if periods and periods[-1].end and joined(i, _OF):
            # "the quarter ended June 28, 2025 in fiscal 2025": one period, if it lies in that year.
            # Only the calendar knows, so it is checked when the question is answered.
            if joined(i + 1, _LIST) or joined(i + 1, _RANGE):
                return [], QUARTER_OR_YEAR
            for k, period in enumerate(periods):
                if period.end and not period.label:
                    periods[k] = replace(period, within=this)
            after_year = False
            i += 1
            continue
        spans = after_year and re.search(r"\bbetween\s+(?:the\s+)?$", text[:tokens[i - 1].start()])
        is_range = after_year and (joined(i, _RANGE) or (spans and joined(i, _LIST)))
        years = _through(year, this) if is_range else [this]
        if is_range:
            take_range(i, started)

        if waiting:
            if token["year"]:
                if any(tokens[j]["q"] for j in range(i) if is_quarter(j)):
                    return [], QUARTER_YEAR
                if not joined(i, _OF):
                    return [], BARE_YEAR
            if range_from and len(waiting) == 1:
                first = range_from[0] * 4 + range_from[1] - 1
                last = this * 4 + waiting[0] - 1
                add(*(f"Q{n % 4 + 1} FY{n // 4}" for n in _through(first, last)))
            elif explicit and joined(i, _AND):  # "Q4 and fiscal 2025"
                add(*(f"Q{q} FY{this}" for q in waiting), f"FY{this}")
            elif re.search(r"\b(?:and|or)\b|&|,", text[slice(*between(i))]):
                return [], None  # "Q3 revenue and fiscal 2025 net income"
            else:
                add(*(f"Q{q} FY{this}" for q in waiting))
            quarters, waiting, range_from = waiting, [], None
        elif not explicit and not in_list:
            return [], BARE_YEAR
        elif not explicit and quarters:  # "Q3 of fiscal 2024 and 2025"
            add(*(f"Q{q} FY{y}" for y in years for q in quarters))
        else:
            after, j = [], i + 1  # "fiscal 2025 Q1 and Q2"
            while is_quarter(j) and (joined(j, _HAS) if not after else joined(j, _LIST) or joined(j, _RANGE)):
                if after and joined(j, _RANGE):
                    after += _through(after[-1], number(j))
                    take_range(j, j - 1)
                else:
                    after.append(number(j))
                j += 1
            started = i
            if after and not (j < len(tokens) and not is_quarter(j) and joined(j, _OF)):
                add(*(f"Q{q} FY{this}" for q in after))
                quarters, i = after, j - 1
            elif in_list and quarters and this != year:
                return [], QUARTER_OR_YEAR
            else:
                add(*(f"FY{y}" for y in years))
                quarters = []
        year, after_year = this, True
        i += 1

    if waiting:  # "fiscal 2025 and its fourth quarter"
        if year is None:
            return [], None
        add(*(f"Q{q} FY{year}" for q in waiting))
    return list(dict.fromkeys(periods)), None


# ---- is every word of the question accounted for? ----

# THE list to extend. A word belongs here only if it can never change which figure is meant, in any
# question. When in doubt, leave it out: the question is then handed on, not answered wrongly.
_HARMLESS = frozenset(
    # asking
    "what which who whose how much many is are was were be been do does did has have had "
    " please tell show give find list i me you hi hello thanks thank"
    # articles, pronouns and joining words
    " a an the its their this that it of in for on at as during each both respectively and or & /"
    " compare compares compared comparing comparison versus vs against with"
    # the company as a whole, as its filing gives it
    " company corporation inc total overall consolidated company-wide companywide fiscal"
    " gaap reported report reports reporting recorded record posted post actual exact figure figures"
    " number numbers value amount 10-k 10-q form filing filings sec according"
    # having a figure
    " generate generates generated make made earn earned bring brought spend spent"
    # units
    " dollars usd million millions billion billions".split())
_ACRONYMS = frozenset(("GAAP", "USD", "SEC", "INC"))  # harmless words that are written in capitals
# Phrases that are harmless only as a whole. ‡ is a period, ¤ a metric, § a company.
_HARMLESS_PHRASES = re.compile(
    r"\battributable to (?:the company|§\w+|(?:share|stock)holders)(?!\w)"
    r"|\b(?:in |of )?(?:u\.?s\.?|us) dollars\b|\b(?:give|show|tell) us\b"
    r"|\b(?:i )?(?:want|need|would like|'d like) to (?:know|see)\b|\blook up\b|\b(?:can|could) you\b"
    r"|\b(?:in|from|per|according to) (?:its|the|their) (?:10-[kq]|annual reports?|filings?)(?!\w)"
    r"|\bbetween (?=§\w+ (?:and|or) §)")
# "Which was higher, Apple's or Microsoft's?": every figure is listed, so the reader can see
_COMPARATIVES = re.compile(r"\b(?:the )?(?:companies|largest|biggest|highest|larger|bigger"
                           r"|higher|greater|more|most|lowest"
                           r"|smallest|lower|smaller)\b")
_YEARLY = re.compile(r"\b(?:annual|yearly|full[\s-]+(?:fiscal[\s-]+)?year|full)\b(?! reports?)")
_QUARTERLY = re.compile(r"\b(?:quarterly|quarter)\b(?! reports?)")
_AT_THE_END = re.compile(r"\b(?:(?:as of|as at|at)\s+)?(?:the\s+)?end\s+of\s+(?:the\s+)?(?=‡)")
_AS_OF = re.compile(r"\b(?:as\s+(?:of|at)|at)\s+(?:the\s+)?(?=‡)")
_COMPARED_TO = re.compile(r"(\bcompar\w+\b.*?)\bto\b")

# What follows only chooses the words of the refusal, and the lane that gets the question. It has
# to be complete for neither: a word in no list is refused all the same.
_PERIOD_WORDS = frozenset(
    "year years yearly quarter quarters quarterly month months monthly week weeks weekly day days daily"
    " half period periods ytd ttm ltm trailing through throughout until till since before after prior"
    " previous preceding next last past recent latest following first second third fourth ending ended"
    " as-of end start beginning calendar onwards onward beyond later earlier ago annual date"
    " january february march april june july august september october november december".split())
_BEFORE_A_PERIOD = frozenset("up by from to between over into across mid".split())
_JOINS = frozenset("and or & / vs versus with to than against , ; :".split())
_FIGURE_WORDS = frozenset("the its their a any total number of".split())
_PREPOSITIONS = frozenset(
    "from by to at within outside excluding without only just except besides via through on under net".split())
_WORD = re.compile(r"[§¤‡]\w*|[,;:?]|[^\s,;:()?!\"§¤‡]+")


@dataclass(frozen=True)
class Reading:
    """What a question says, with nothing left out. It is a plain lookup only if `names`, `other`
    and `span` are empty and `calculation` is false."""

    metrics: list[tuple[str | None, str]]
    periods: list[Period]
    unclear: str | None = None       # why the period must be asked back
    calculation: bool = False        # a change, a sum, a ratio: not a figure as reported
    names: tuple[str, ...] = ()      # companies that are not covered
    other: str = ""                  # words that change what is measured: "excluding iphone"
    span: str = ""                   # words about time that were not understood
    unheld: list[str] = field(default_factory=list)  # metrics named beside a held one: "headcount"
    total: bool = False              # "total revenue for Q1 and Q2": the sum, or each?


def read_question(question: str) -> Reading:
    question = re.sub("[§¤‡¢]", " ", question.replace("’", "'"))
    text = re.sub(r"(?i)\bjohnson and johnson\b", "Johnson & Johnson", question)
    text = _TICKER.sub(lambda m: f" §{m['ticker']} ", text).lower()
    text = _COMPANY.sub(lambda m: f" §{_TICKER_OF[m['alias']]} ", text)
    text = re.sub(r"\b(?:as well as|along with|and also)\b", "and", _spell_out(text))
    calculation = bool(_CALCULATION.search(text))

    metrics = []
    for begin, end, key in reversed(_metric_spans(text)):
        if key != "":
            metrics.insert(0, (key, _label(key) if key else text[begin:end]))
        text = f"{text[:begin]} {'¤' if key != '' else ' '} {text[end:]}"
    metrics = list(dict.fromkeys(metrics))

    periods, unclear, text = _take_periods(text)
    if metrics and all(key in INSTANT for key, _ in metrics):  # a balance has a day, a flow has not
        text = _AS_OF.sub(" ", _AT_THE_END.sub(" ", text))
    text = _AS_OF.sub(" as-of ", text)  # "revenue as of Q3" may mean the year to date
    text = re.sub(r"‡\s*'s\b", "‡", text)
    if periods and all(p.is_year for p in periods):
        text = _YEARLY.sub(" ", text)
    if periods and all(p.is_quarter for p in periods):
        text = _QUARTERLY.sub(" ", text)
    if "gross_margin" in dict(metrics):  # it is given as a percentage
        text = re.sub(r"\b(?:dollars|usd|millions?|billions?)\b", "dollar-amount", text)
    text = _HARMLESS_PHRASES.sub(" ", _COMPARED_TO.sub(r"\1with", re.sub(r"\s+", " ", text)))
    if len(set(re.findall(r"§\w+", text))) > 1 or len(periods) > 1:
        text = re.sub(r"\bthan\b", "against", _COMPARATIVES.sub(" ", text))

    words = [w if w in ",;:?" else w.strip(".'-–—“”[]*_") for w in _WORD.findall(text)]
    total = (len(periods) > 1 and any(key and key not in INSTANT for key, _ in metrics)
             and bool(re.search(r"\btotal\b", question.lower()))
             and not re.search(r"\beach\b|\bboth\b|\bcompar|\brespectively\b", question.lower()))
    return _sort_leftovers(question, [w for w in words if w], Reading(
        metrics, periods, unclear, calculation, total=total))


_TICKER_OF = {alias.lower(): ticker.lower() for ticker, names in ALIASES.items() for alias in names}


def _sort_leftovers(question: str, words: list[str], read: Reading) -> Reading:
    """Finds the words that nothing accounts for, and what kind of question they make it."""
    capitals = set() if question.isupper() else {
        w.lower() for w in re.findall(r"\b[A-Z]{2,}\b", question) if w not in _ACRONYMS}

    def unknown(i: int) -> bool:
        if not 0 <= i < len(words) or words[i][0] in "§¤‡,;:?":
            return False
        word = words[i].removesuffix("'s")
        return word in capitals or word not in _HARMLESS  # "IT", "US": not the small words

    # two companies must be listed; "NVIDIA's revenue from Microsoft" asks for neither total
    unlisted, last = False, None
    for i, word in enumerate(words):
        if word[0] == "§":
            if last is not None and words[last] != word and not _JOINS & set(words[last:i]) \
                    and "?" not in words[last:i]:
                unlisted = True
            last = i

    names, other, span, unheld = [], [], [], []
    i = 0
    while i < len(words):
        if not unknown(i):
            i += 1
            continue
        end = i + 1
        while unknown(end):
            end += 1
        group = words[i:end]
        phrase = _as_written(question, group)
        timely = [w for w in group if re.search(r"^\d|\d$", w) or _PERIOD_WORDS & set(w.split("-"))
                  or w in _BEFORE_A_PERIOD]
        if timely:  # "the nine months"
            timely += [w for w in group if w in _NUMBERS]
        if len(timely) == len(group):
            span.append(phrase)
        elif _is_name(words, i, end, phrase):
            names.append(re.sub(r"'s?$", "", phrase))
            words[i:end] = ["§?"] * len(group)  # "Exxon, Shell and BP": BP stands beside a company
        elif not timely and _is_metric(words, i, end):
            unheld.append(phrase)
        else:
            other.append(phrase)
        i = end
    if unlisted:
        other.append("one company's figure with another")

    calculation = read.calculation or _asks_how_much_it_moved(words, unknown)
    return Reading(read.metrics, read.periods, read.unclear, calculation, tuple(names),
                   ", ".join(other), ", ".join(span), unheld, read.total)


def _next(words: list[str], i: int, skip: frozenset[str], step: int = 1) -> str:
    """The first word from i on, in the direction of `step`, that is not in `skip`; "" at the end."""
    while 0 <= i < len(words):
        if words[i] not in skip:
            return words[i]
        i += step
    return ""


def _as_written(question: str, group: list[str]) -> str:
    """The words as the user typed them: "iphone" -> "iPhone"."""
    found = re.search(r"\W+".join(map(re.escape, group)), question, re.IGNORECASE)
    return found[0] if found else " ".join(group)


def _is_name(words: list[str], i: int, end: int, phrase: str) -> bool:
    """Do the unknown words i to end stand where a company would? "Apple and Netflix", "Target,
    Walmart and Costco". The word itself is unknown, so only its place and its capital count."""
    before, after = words[i - 1] if i else "", words[end] if end < len(words) else ""
    beside = _next(words, i - 1, _JOINS, -1)[:1]  # what the list holds before it
    titled = all(w[:1].isupper() for w in phrase.split()) or phrase.endswith("'s")
    if before in _JOINS and beside == "§" and (before != "," or titled):
        return True
    if before[:1] != "§" and (after in _JOINS or titled and after.startswith("compar")):
        if _next(words, end, _JOINS | {"compare", "compared", "compares"})[:1] == "§" and (
                after != "," or titled):
            return True
    if titled and before in _JOINS - {",", "to"} and beside in ("¤", "‡"):
        return after[:1] != "¤"
    if titled and words[max(0, i - 2):i] == ["that", "of"]:
        return True
    return phrase.endswith("'s") and before[:1] != "§" and any(w[0] == "§" for w in words[:i])


def _is_metric(words: list[str], i: int, end: int) -> bool:
    """Do the unknown words stand where a second metric would? "revenue and headcount"."""
    after = _next(words, end, _FIGURE_WORDS)
    if after[:1] == "¤":  # "revenue and iPhone revenue"
        return False
    j = i - 1
    while j >= 0 and words[j] in _FIGURE_WORDS:
        j -= 1
    if j > 0 and words[j] in ("and", "&") and _next(words, j - 1, frozenset(","), -1)[:1] in ("¤", "‡"):
        return True
    return (end < len(words) and words[end] in ("and", "&") and words[max(0, i - 1)] != ","
            and _next(words, end + 1, _FIGURE_WORDS)[:1] == "¤")


def _asks_how_much_it_moved(words: list[str], unknown) -> bool:
    """"How much did revenue <verb>", "the <noun> in revenue", whatever the verb or noun is."""
    line = " ".join("~" if unknown(i) else w[0] if w[0] in "§¤‡" else w for i, w in enumerate(words))
    if re.search(r"\bhow much of .*¤.* (?:was|were|is|are) .*¤"  # one metric as a part of another
                 r"|¤(?: (?!and |or |, |& )\S+)* on (?:(?:its|the) )?¤", line):
        return True
    if re.search(r"\bhow much (?:did|has|have|does) [^~]*¤[^~]*~(?: ~)?[^~]*$", line):
        return next(w for i, w in enumerate(words) if unknown(i)) not in _PREPOSITIONS
    return re.search(r"^[^~]*\bthe ~ in (?:(?:the|its|total|§) )*¤[^~]*$", line) is not None


def as_reported(value: Decimal, unit: str) -> str:
    if unit == "ratio":
        return f"{Decimal(value) * 100:,.1f}%"
    if unit and "shares" in unit:
        return f"${value} per share"
    return f"${Decimal(value) / Decimal(1_000_000):,.0f} million"


def cite(res) -> str:
    c = res.citation
    return f"[{c.accession} · {c.period} · as-of {c.as_of}]"


def cite_all(res) -> list[str]:
    """A computed value cites every input; a reported one cites its own filing."""
    return list(dict.fromkeys(cite(r) for r in getattr(res, "inputs", None) or [res]))


def _calculation_shown(res) -> str:
    """For a cash-flow quarter made from two filed totals: how, and that no filing states it."""
    if not (totals := year_to_date_inputs(res)):
        return ""
    whole, part = totals
    return (f" (calculated, not filed: {as_reported(whole.value, whole.unit)} for the fiscal year up to"
            f" {whole.period_end} minus {as_reported(part.value, part.unit)} up to {part.period_end})")


def not_covered(names: tuple[str, ...], tickers: list[str]) -> str:
    """The reason given when a covered company is named beside others."""
    verb, others = ("is", "other") if len(names) == 1 else ("are", "others")
    if len(tickers) > 1:
        others = "others"
    return (f"{' and '.join(names)} {verb} not one of the companies covered, so only the {others}"
            " can be answered")


def answer_metric(conn: psycopg.Connection, question: str, decision,
                  as_of: date | datetime) -> NumbersOutcome:
    """`decision` is the router's RouteDecision; only its route and tickers are used. The router
    sends the questions refused here to better lanes; the refusals stand for a router that does
    not, such as the model-based one."""
    read = read_question(question)
    if read.names:
        reason = not_covered(read.names, decision.tickers)
        return NumbersOutcome(Answer("clarify", decision.route,
                                     f"That's ambiguous: {reason}. Could you specify?", reason=reason))
    if read.calculation:
        return NumbersOutcome(
            Answer("abstained", decision.route,
                   "I can't provide that: it needs a calculation from several figures, and only "
                   "figures as reported can be looked up here.", reason="needs_calculation"),
            escalate="needs_calculation")
    if read.metrics and read.other:
        return NumbersOutcome(_cannot(
            decision, f"only a company's own total can be looked up here, and {read.other!r} may ask"
            " for something else", "not_a_company_total"))
    if read.metrics and read.span and not read.unclear:
        return NumbersOutcome(_cannot(
            decision, f"I could not tell which period {read.span!r} means. Full fiscal years and"
            " single quarters can be looked up here, such as fiscal 2025 or Q3 of fiscal 2025",
            "unresolved_period"))
    missing: list[Abstention] = []
    answer = _metric_answer(conn, question, read, decision, as_of, missing)
    return NumbersOutcome(answer, missing=tuple(missing))


def _metric_answer(conn, question: str, read: Reading, decision, as_of,
                   missing: list[Abstention]) -> Answer:
    """One sentence for each metric and period named, in the order asked. One without a figure
    is named with its reason; it is never left out in silence."""
    unclear = read.unclear
    if not unclear and not read.metrics and read.other in ("", "money") and _MADE.search(question):
        unclear = WHICH_MEASURE
    if unclear:
        return Answer("clarify", decision.route, f"That's ambiguous: {unclear}. Could you specify?",
                      reason=unclear)
    if not decision.tickers:
        return _cannot(decision, "the question names none of the companies covered", "unresolved_company")
    if not read.metrics:
        return _cannot(decision, "the question names no figure that can be looked up here, such as"
                                 " revenue, net income or total assets", "unmapped_metric")
    if not read.periods:
        return _cannot(decision, "I could not tell which period is meant. Full fiscal years and single"
                                 " quarters can be looked up here, such as fiscal 2025 or Q3 of fiscal"
                                 " 2025", "unresolved_period")
    if clash := _two_periods(conn, read, decision.tickers):
        return Answer("clarify", decision.route, f"That's ambiguous: {clash}. Could you specify?",
                      reason=clash)

    metrics = read.metrics +[(None, name) for name in read.unheld]
    answers: list[tuple[str, Answer]] = []
    for key, name in metrics:
        if key is None:
            answers.append((name, _cannot(decision, f"{name if len(metrics) == 1 else 'it'} is not"
                                          " one of the figures that can be looked up here",
                                          "unmapped_metric")))
            missing.append(Abstention(name, ", ".join(decision.tickers), "unmapped_metric",
                                      f"{name!r} is not a metric of this lane"))
            continue
        for period in read.periods:
            heading = str(period) if len(metrics) == 1 else f"{name} for {period}"
            answers.append((heading, _period_answer(conn, decision, key, period, as_of, missing)))

    found = [a for _, a in answers if a.status == "answered"]
    if len(answers) == 1:
        (_, only), = answers
        if found:
            only.text = f"{only.text} {POSTURE}"
        return only
    sentences = [a.text if a.status == "answered"
                 else f"{heading}: no figure, because {a.text.removeprefix(_CANNOT)}"
                 for heading, a in answers]
    if found and read.total:
        sentences.append("These are separate figures; no total of them was computed.")
    reasons = [a.reason if a.status == "answered" else f"{heading.replace(' for ', ' ')} {a.reason}"
               for heading, a in answers if a.reason]
    return Answer("answered" if found else "abstained", decision.route,
                  " ".join(sentences + [POSTURE] if found else sentences),
                  list(dict.fromkeys(c for a in found for c in a.citations)),
                  [n for a in found for n in a.numbers],
                  "; ".join(dict.fromkeys(reasons)) or None)


def _two_periods(conn, read: Reading, tickers: list[str]) -> str | None:
    """Why to ask back when a last day and a fiscal year are named together and, in some company's
    calendar, the period with that last day lies in another fiscal year. A day that closes no
    period is left to the ordinary refusal, which names the nearest ones."""
    for period in read.periods:
        if period.within is None:
            continue
        for ticker in tickers:
            for key, _ in read.metrics:
                label = _resolve(conn, ticker, key, period) if key else None
                if isinstance(label, str) and int(label[-4:]) != period.within:
                    return DAY_AND_YEAR.format(end=period.end, year=period.within)
    return None


_CANNOT = "I can't provide that: "


def _cannot(decision, why: str, reason: str) -> Answer:
    return Answer("abstained", decision.route, f"{_CANNOT}{why}.", reason=reason)


def _period_answer(conn, decision, mk: str, period: Period, as_of,
                   missing: list[Abstention]) -> Answer:
    """One metric for one period, for one company or several."""
    legs = [(tk, *_figure(conn, tk, mk, period, as_of)) for tk in decision.tickers]
    found = [(tk, label, res) for tk, label, res in legs if not isinstance(res, Abstention)]
    if any(not verify(res, claimed_value=res.value).ok for _, _, res in found):
        return _cannot(decision, _FAILED, "verify failed")
    missing.extend(res for _, _, res in legs if isinstance(res, Abstention))
    why = {tk: plain_reason(conn, res, mk, label, as_of) for tk, label, res in legs
           if isinstance(res, Abstention)}
    if not found:
        return _cannot(decision, "; ".join(dict.fromkeys(why.values())),
                       "; ".join(dict.fromkeys(res.reason for _, _, res in legs)))

    citations = list(dict.fromkeys(c for _, _, res in found for c in cite_all(res)))
    results = [res for _, _, res in found]
    if len(legs) == 1:
        (tk, label, res), = found
        # `reason` keeps the registry's own wording of the caveat; the user reads a plain one
        caveat = " (not directly comparable with other companies)" if res.caveat else ""
        text = (f"{tk}'s {_label(mk)} for {label} was {as_reported(res.value, res.unit)}"
                f"{_calculation_shown(res)}{caveat} {' '.join(citations)}.")
        return Answer("answered", decision.route, text, citations, results, res.caveat)

    # one last day can close different fiscal periods, so each company's is shown if they differ
    labels = {label for _, label, _ in found}
    shared = str(period) if period.label or len(labels) > 1 else labels.pop()
    parts = [f"{tk}: no data, because {why[tk]}" if tk in why
             else f"{tk} {as_reported(res.value, res.unit)}{_calculation_shown(res)}" + (f" ({label})" if label != shared else "")
             for tk, label, res in legs]
    caveat = None
    if why or any(res.caveat for res in results):
        caveat = "comparison has non-comparable or abstaining legs — interpret with care"
    note = " (not every company has a comparable figure, so compare with care)" if caveat else ""
    return Answer("answered", decision.route, f"{_label(mk).title()} for {shared} — {'; '.join(parts)}{note}.",
                  citations, results, caveat)


def _figure(conn, ticker: str, mk: str, period: Period, as_of):
    """(the company's label for the period, the figure or why there is none)."""
    label = _resolve(conn, ticker, mk, period)
    if isinstance(label, Abstention):
        return "", label
    if mk != "revenue" and is_same_line(conn, ticker, mk, "revenue", as_of):
        mk = "revenue"  # one line, one lookup
    if mk == "gross_margin":
        return label, derived_margin(conn, ticker, label, as_of=as_of)
    if label.startswith("Q4"):
        return label, q4_value(conn, ticker, mk, int(label[-4:]), as_of=as_of)
    return label, metric_value(conn, ticker, mk, label, as_of=as_of)


def is_same_line(conn, ticker: str, one: str, other: str, as_of) -> bool:
    """Are these two names of one line in this company's filing? Net sales and revenue are for
    Apple, whose top line is its net sales. For Walmart they are not."""
    if one == other:
        return True
    if not {one, other} <= SALES_METRICS:
        return False
    company_id = resolve_one(conn, ticker).company_id
    first, second = (resolve_mapping(conn, key, company_id, _to_dt(as_of).date())
                     for key in (one, other))
    return bool(first and second and first.us_gaap_tag and first.us_gaap_tag == second.us_gaap_tag)


def _resolve(conn, ticker: str, metric: str, period: Period) -> str | Abstention:
    """The company's fiscal period, by the last day the question gives. Only a day that closes a
    period in `fiscal_calendars` counts; the nearest ones are named, never used."""
    if not period.end:
        return period.label
    rows = conn.execute(
        "SELECT f.fiscal_year, f.fiscal_period, f.period_start, f.period_end FROM fiscal_calendars f"
        " JOIN tickers t USING (company_id) WHERE t.ticker = %s ORDER BY f.period_end, f.fiscal_period",
        (ticker,)).fetchall()
    calendar = {(f"FY{year}" if part == "FY" else f"{part} FY{year}"): (first, last)
                for year, part, first, last in rows}
    ending = [label for label, (_, last) in calendar.items() if last.isoformat().startswith(period.end)]
    company = _company_name(conn, ticker)

    def refuse(why: str) -> Abstention:
        return Abstention(metric, ticker, "unresolved_period", why)

    if period.label:
        if period.label in ending or period.label not in calendar:
            return period.label
        return refuse(f"{company}'s {_spoken(period.label)} ended on {calendar[period.label][1]}, not"
                      f" on {period.end}")
    length = period.length
    if metric in INSTANT and length not in ("year", "quarter") and length[:1] != "Q":
        fits = ending[:1]  # a balance on that day, whichever period the day closes
    elif length == "day":
        return refuse(f"a figure for {period.end} needs a period, such as the quarter or the fiscal"
                      " year that ended then")
    else:
        fits = [label for label in ending if _has_length(label, *calendar[label], length)]
    if len(fits) == 1:
        return fits[0]
    if fits:
        return refuse(f"{' and '.join(map(_spoken, fits))} of {company} both ended on {period.end}, and"
                      " the question does not say which is meant")
    if re.match(r"\d+ quarters|half|\d+ (?:weeks|months)$", length) and ending:
        span = "half a year" if length == "half" else re.sub(r"^1 (\w+)s$", r"1 \1", length)
        return refuse(f"no fiscal year or quarter of {company} that ended on {period.end} is"
                      f" {span} long, and only full years and single quarters are held here")
    try:
        day = date.fromisoformat(period.end if len(period.end) > 7 else f"{period.end}-15")
    except ValueError:
        return refuse(f"{period.end} is not a day of the calendar")
    near = [label for label in calendar if (length != "year" or label.startswith("FY"))
            and (length != "quarter" or label.startswith("Q"))]
    near = sorted(sorted(near, key=lambda label: abs((calendar[label][1] - day).days))[:2],
                  key=lambda label: calendar[label][1])
    near += [label for label in ending if label not in near]
    listed = ", ".join(f"{_spoken(label)} (ended {calendar[label][1]})" for label in near)
    return refuse(f"no fiscal {length if length in ('year', 'quarter') else 'period'} of {company} in the loaded"
                  f" calendar ended on {period.end}; the nearest are {listed}")


def _has_length(label: str, first: date, last: date, length: str) -> bool:
    """Is this period of the calendar as long as the question says?"""
    if length == "period":
        return True
    if length in ("year", "12 months"):
        return label.startswith("FY")
    if length in ("quarter", "3 months"):
        return label.startswith("Q")
    if length.endswith("weeks"):
        return (last - first).days + 1 == 7 * int(length.split()[0])
    return length == label[:2]  # "Q3"


def _spoken(label: str) -> str:
    return f"{label[:2]} of fiscal {label[-4:]}" if label[:1] == "Q" else f"fiscal {label[-4:]}"


_FAILED = "the figure failed its check, so it is withheld"


def _company_name(conn, ticker: str) -> str:
    row = conn.execute(
        "SELECT a.alias FROM name_aliases a JOIN tickers t USING (company_id) WHERE t.ticker = %s"
        " ORDER BY length(a.alias), a.alias COLLATE \"C\" LIMIT 1", (ticker,)).fetchone()
    return row[0] if row else ticker


def _spans(periods, joiner: str = ", ") -> str:
    return joiner.join(f"{first} to {last}" for first, last in periods)


def _missing_total(missing: Abstention) -> str:
    """Added when only one of a cash-flow quarter's two totals is missing. With neither, the
    company's figure is simply not there."""
    if len(missing.needs) != 1:
        return ""
    return f". It could be calculated by subtraction, but the total for {_spans(missing.needs)} is missing"


def plain_reason(conn,missing: Abstention, metric: str, period: str, as_of) -> str:
    """Why there is no figure, for the user: no table names, tags or rule numbers. The original
    wording stays in `missing.detail`."""
    company, name = _company_name(conn, missing.ticker), _label(metric)
    when = _spoken(period)
    known = f"filings known as of {_to_dt(as_of).date()}"
    match missing.reason:
        case "unresolved_period" if not period:  # a date; the detail is written for the user
            return missing.detail
        case "unresolved_period":
            return f"{when} is not in the loaded calendar for {company}, so it cannot be answered"
        case "no_comparable_mapping" if metric in ("net_sales", "sales"):
            return (f"{company} has no figure held here that its filings call {name}. Its total"
                    " revenue is held, and is not given in its place")
        case "no_comparable_mapping":
            return f"{company} does not report a comparable {name}"
        case "unmapped_metric":
            return f"{name} is not one of the figures that can be looked up here"
        case "no_data_as_of" if metric == "gross_margin":
            return (f"{name} needs both gross profit and revenue, and the data loaded from {known}"
                    f" does not have both for {company} for {when}")
        case "no_data_as_of" if missing.reported:
            return (f"the {known} give {company}'s {name} only for {_spans(missing.reported)}, not for"
                    f" {when} alone{_missing_total(missing)}")
        case "no_data_as_of":
            return (f"the data loaded from {known} has no {name} for {company} for {when}"
                    f"{_missing_total(missing)}")
        case "non_additive":
            return (f"{company}'s {name} for {when} is not reported on its own in the loaded data,"
                    " and a per-share figure cannot be computed from the other quarters")
        case "restated_totals":
            return (f"{company}'s {name} for {when} is not reported on its own, and only one of"
                    " the two year-to-date totals it would be calculated from was restated, so their"
                    " difference could be wrong")
        case "insufficient_data" if missing.needs:
            return (f"{company}'s {name} for {when} is not reported on its own, and the data loaded"
                    f" from {known} lacks what is needed to calculate it: the total for"
                    f" {_spans(missing.needs, ' and ')}")
        case "insufficient_data":
            return (f"{company}'s {name} for {when} is not reported on its own, and the data loaded"
                    f" from {known} lacks a figure needed to compute it")
        case "no_calendar" | "non_tiling_periods":
            return (f"{company}'s {name} for {when} is not reported on its own, and its quarters do"
                    " not add up to the fiscal year in the loaded calendar")
    return f"there is no {name} for {company} for {when}"
