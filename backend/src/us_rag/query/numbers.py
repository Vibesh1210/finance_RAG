"""The numbers lane: a metric question -> one exact, cited sentence (HLD §8.3). No model.
Owner: engineer F.

The old entry point `answer()` and the new one `ask()` share this implementation. A question
that needs a calculation is not answered here: it is handed to the agent (R1_lld.md §11).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import psycopg

from us_rag.query.metrics import (
    Abstention,
    _to_dt,
    derived_margin,
    metric_compare,
    metric_value,
    q4_value,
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
    r"|\b(?:difference|ratio|average)\b"
    r"|\b(?:what|which) (?:percent(?:age)?|share|fraction) of\b|\bas a (?:percent(?:age)?|share|fraction|proportion) of\b"
    r"|\b(?:minus|less)\b|\bdivided by\b|\brelative to\b"
    r"|\bhow (?:much|many times) (?:more|less|higher|lower|larger|bigger|smaller|greater)\b"
    # margins other than gross margin, which the lane has: "operating margin", "net income margin"
    r"|(?<!gross )\b(?:net|operating|profit|income|pre-?tax|ebitda) (?:income |profit )?margins?\b"
)


def calculation_requested(question: str) -> bool:
    """Does the question ask for growth, a change, a difference or a ratio, rather than for a
    figure as reported?"""
    return bool(_CALCULATION.search(_spell_out(question.lower())))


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
    ("revenue", r"(?:total )?(?:net )?(?:revenues?|sales)"),
    ("cost_of_revenue", r"costs? of (?:net )?(?:revenues?|sales|goods sold)|cogs"),
    ("gross_profit", r"gross profits?"),
    ("gross_margin", r"gross (?:profit )?margins?"),
    ("operating_income", r"operating (?:income|profits?)|income from operations"),
    ("net_income", r"net (?:income|profits?|earnings)"),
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
           r"|(?:revenues?|sales) per \w+"
           rf"|basic (?:{_PER_SHARE})"
           r"|(?:net )?interest (?:income|expenses?)|comprehensive income|gross income"
           r"|pre-?tax (?:income|profits?)|income before (?:income )?tax(?:es)?|income tax(?:es)?"
           r"|return on \w+|(?:(?:total )?(?:current|net|intangible|other|fixed) )?(?:assets|liabilities)"
           r"|ebitda|operating expenses?|research and development(?: expenses?)?|r&d|sg&a"
           r"|(?:total |long-term )?debt|dividends?|inventor(?:y|ies)|book value"
           r"|(?:(?:operating|net|profit) )?margins?|profits?|income|earnings|equity"),
    ("", r"income statements?|earnings (?:release|report|call|statement)s?|sales tax(?:es)?"),
]
_METRIC_PATTERNS = [(key, re.compile(rf"\b(?:{names})\b")) for key, names in _METRIC_NAMES]
_SHARED_NOUN = re.compile(  # "operating and net income"
    r"\b((?:gross|operating|net)(?:(?:\s*,\s*|\s+)(?:(?:and|or|&)\s+)?(?:gross|operating|net)\b)+)"
    r"\s+(profits?|income|margins?)\b")


def _spell_out(text: str) -> str:
    """"operating and net income" -> "operating income, net income"."""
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


# ---- a figure for one product or segment ("iPhone revenue"), which this lane does not hold ----

_ALIASES = sorted((a.lower() for names in ALIASES.values() for a in names), key=len, reverse=True)
_COMPANY = re.compile(
    rf"\b(?:{'|'.join(map(re.escape, _ALIASES))})"
    r"(?:,? (?:wholesale|inc|corp(?:oration)?|(?:& )?co(?:mpany)?)\b\.?)*(?:'s|')?(?!\w)")
_TICKER = re.compile(rf"\b(?:{'|'.join(ALIASES)})\b(?:'s|')?")
_QUESTION_WORD = re.compile(r"[§¤¢]|[a-z0-9&$][a-z0-9&.'/$-]*|[,;:()?!\"]")
# Words that leave the figure the company's own: the look goes on past them.
_LOOK_PAST = frozenset(
    "the a an total net overall annual yearly quarterly quarter quarters year years full fiscal"
    " fy wide companywide company consolidated combined aggregate worldwide global gaap reported"
    " official audited actual exact final latest last recent most previous prior current same own"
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
                    "did", "does", "do", "has", "have", "was", "were", "is", "are"))
_SKIPPED_AFTER = frozenset(("highest", "lowest", "largest", "greater", "data"))  # "from its largest customers"
_PARTS = frozenset("share percentage percent portion fraction proportion part".split())
# For the agent, which may choose any metric, growth itself is a figure: "how fast did Azure grow"
_CHANGE = re.compile(
    r"\b(?:grow(?:s|n|ing|th)?|grew|(?:chang|increas|decreas|declin|improv)(?:e|es|ed|ing)?|rise|rose"
    r"|risen|fall|fell|fallen|drop(?:ped)?)\b")
_FORM = re.compile(r"(?:10-[kq]|8-k)(?:/a)?")
_YEAR_ON_YEAR = re.compile(r"\byear[- ](?:over|on)[- ]year\b|\byoy\b")


def segment_qualifier(question: str, *, any_figure: bool = False) -> str | None:
    """The word that makes a metric a product's or segment's own ("iphone" in "Apple's iPhone
    revenue"), or None when the question asks for the company's figure.

    It is looked for in three places: directly before each metric; after it, where a product
    usually stands (_AFTER); and as the subject of the question ("how much did iPhone contribute
    to revenue", "iPhone's share of revenue"). `any_figure` also counts metrics that are not held
    and words of growth, for the agent (see router.segment_named)."""
    text = _COMPANY.sub(" § ", _spell_out(
        _TICKER.sub(" § ", question.replace("’", "'")).lower()))
    for begin, end, key in reversed(_metric_spans(text)):
        text = f"{text[:begin]} {'¤' if key else '¢'} {text[end:]}"
    text, marks = _YEAR_ON_YEAR.sub(" ", text), "¤"
    if any_figure:
        text, marks = _CHANGE.sub(" ¢ ", text), "¤¢"
    words = [w.removesuffix("'s").strip(".'") for w in _QUESTION_WORD.findall(text)]
    metrics = [i for i, word in enumerate(words) if word in marks]
    if not metrics and not (any_figure and "how much" in " ".join(words)):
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

_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1st": 1, "2nd": 2, "3rd": 3,
             "4th": 4}
_ORDINAL = rf"(?:{'|'.join(_ORDINALS)})"
_YEAR = r"(?:19|20)\d\d"
_DAY = (r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
        r"(?:\s+\d{1,2}(?:st|nd|rd|th)?,?)?\s+")
_QUARTER_WORDS = re.compile(
    rf"\b{_ORDINAL}(?:-?(?:\s*,\s*|\s+)(?:(?:and|or|to|through)\s+)?(?:the\s+)?{_ORDINAL})*"
    r"[\s-]+(?:fiscal[\s-]+)?quarters?\b")
_ALL_QUARTERS = re.compile(r"\b(?:each|every)\s+(?:fiscal\s+)?quarter\b|\b(?:the|all)\s+four\s+quarters\b")
_YEARS_FIRST = re.compile(  # "the 2024 and 2025 fiscal years"
    rf"\b({_YEAR}(?:[\s,]+(?:and\s+|or\s+|to\s+)?{_YEAR})*)\s+fiscal\s+years?\b(?!\s+{_YEAR})")
_TOKEN = re.compile(
    rf"(?P<source>\b{_YEAR}\s+(?:10-[kq]|annual report|quarterly report|filings?)\b)"
    rf"|(?P<fiscal>(?<![a-z])(?:fy|fiscal(?:[\s-]+years?)?|years?(?=\s+ended))"
    rf"(?:\s+ended\s+{_DAY}|[\s-]*'?)(?P<fiscal_year>{_YEAR})\b)"
    r"|(?P<short>(?<![a-z])fy\s*'?(?P<short_year>\d\d)\b)"
    rf"|(?P<ended>\bended\s+{_DAY}(?P<ended_year>{_YEAR})\b)"
    rf"|(?P<day>\b{_DAY}(?P<day_year>{_YEAR})\b)"
    rf"|(?P<year>\b(?P<bare_year>{_YEAR})\b)"
    r"|(?P<q>\bq(?P<q_number>[1-4])(?!\d))|(?P<ordinal>\bo(?P<ordinal_number>[1-4])\b)")
# spans that are neither a fiscal year nor a quarter; "FY2024/25" does not say which year
_OTHER_SPAN = re.compile(r"\bmonths\b|\bhalf\b|\byear[- ]to[- ]date\b|\bytd\b|\bttm\b"
                         rf"|\b(?:fy|fiscal(?: years?)?)\s*{_YEAR}/\d\d\b(?!\d)")
# the words between two periods
_RANGE = re.compile(r"\s*(?:to|through|-|–|—)\s*(?:the\s+)?")
_LIST = re.compile(r"[\s,]*(?:(?:and|or|&|/|plus|versus|vs\.?|compared (?:to|with))[\s,]*)?"
                   r"(?:(?:for|in|of)\s+)?(?:the\s+)?")
_AND = re.compile(r"[\s,]*(?:and|or|&|plus|versus|vs\.?)\s+(?:(?:for|in)\s+)?(?:the\s+)?")
_HAS = re.compile(r"(?:'s)?[\s,(]*")
_DESCRIBES = re.compile(r"[\s,(]*(?:(?:which|that)\s+)?")
_OF = re.compile(r"[\s,-]*(?:(?:of|in|for)\s+)?(?:the\s+)?")


def _through(first: int, last: int) -> list[int]:
    """The numbers after `first` up to `last`, in either direction."""
    step = 1 if last >= first else -1
    return list(range(first + step, last + step, step))


def read_periods(question: str) -> tuple[list[str], str | None]:
    """Every fiscal period the question names, in the order asked, and why it must be asked
    back instead, if it must ("in 2024 and fiscal 2025": is 2024 a calendar year?).

    "Q1 and Q2 of fiscal 2025" -> Q1 FY2025, Q2 FY2025. A range includes what lies between its
    ends. These are labels only: their dates come from `fiscal_calendars`. A period that cannot
    be read gives an empty list, never the full year in place of a quarter."""
    text = question.lower().replace("’", "'")
    text = _YEARS_FIRST.sub(r"fiscal \1", text)
    text = _ALL_QUARTERS.sub("o1, o2, o3, o4", text)
    text = _QUARTER_WORDS.sub(lambda m: re.sub(rf"\b{_ORDINAL}\b", lambda o: f"o{_ORDINALS[o[0]]}",
                                               re.sub(r"[\s-]+(?:fiscal[\s-]+)?quarters?$", "", m[0])),
                              text)
    text = re.sub(r"\b([1-4])q(?=[\s,]|fy)", r"q\1", text)  # "1Q FY2025"
    tokens = [m for m in _TOKEN.finditer(text) if not m["source"]]

    def is_quarter(i: int) -> bool:
        return i < len(tokens) and bool(tokens[i]["q"] or tokens[i]["ordinal"])

    def number(i: int) -> int:
        return int(tokens[i]["q_number"] or tokens[i]["ordinal_number"])

    def joined(i: int, words: re.Pattern) -> bool:
        """Is token i linked to the one before it by nothing but these words?"""
        return 0 < i < len(tokens) and bool(
            words.fullmatch(text, tokens[i - 1].end(), tokens[i].start()))

    if _OTHER_SPAN.search(text) or (
            re.search(r"\bquarter", text) and not any(map(is_quarter, range(len(tokens))))):
        return [], None  # "the quarter ended June 28, 2025"

    periods: list[str] = []
    waiting: list[int] = []      # quarters whose year has not come yet
    year: int | None = None      # the year read last
    quarters: list[int] = []     # its quarters; empty for a full year
    after_year = False           # was the token before this one a period's year?
    range_from: tuple[int, int] | None = None  # "Q3 FY2024 to ...": where the range starts

    i = 0
    while i < len(tokens):
        token = tokens[i]
        if is_quarter(i):
            if waiting and joined(i, _RANGE):
                waiting += _through(waiting[-1], number(i))
            else:
                if not waiting and after_year and len(quarters) == 1 and joined(i, _RANGE):
                    range_from = (year, quarters[0])
                waiting.append(number(i))
            after_year = False
            i += 1
            continue

        in_list = after_year and (joined(i, _LIST) or joined(i, _RANGE))
        if token["ended"] and after_year and joined(i, _DESCRIBES):
            i += 1  # "Q3 FY2025, which ended October 31, 2024": already read
            continue
        if token["day"] and not (in_list and re.search(r"\bended\b", text[:token.start()])):
            i += 1  # "as of November 1, 2025"
            after_year = False
            continue
        if token["short_year"]:
            this = 2000 + int(token["short_year"])
        else:
            this = int(token["fiscal_year"] or token["ended_year"] or token["day_year"]
                       or token["bare_year"])
        explicit = bool(token["fiscal"] or token["short"])
        between = after_year and re.search(r"\bbetween\s+(?:the\s+)?$", text[:tokens[i - 1].start()])
        is_range = after_year and (joined(i, _RANGE) or (between and joined(i, _LIST)))
        years = _through(year, this) if is_range else [this]

        if waiting:
            if token["ended"]:
                return [], None  # "Q3 ended October 31, 2024": which fiscal year is not said
            if token["year"]:
                if any(tokens[j]["q"] for j in range(i) if is_quarter(j)):
                    return [], QUARTER_YEAR
                if not joined(i, _OF):
                    return [], BARE_YEAR
            if range_from and len(waiting) == 1:
                first = range_from[0] * 4 + range_from[1] - 1
                last = this * 4 + waiting[0] - 1
                periods += [f"Q{n % 4 + 1} FY{n // 4}" for n in _through(first, last)]
            else:
                periods += [f"Q{q} FY{this}" for q in waiting]
            if explicit and joined(i, _AND):  # "Q4 and fiscal 2025"
                periods.append(f"FY{this}")
            quarters, waiting, range_from = waiting, [], None
        elif not explicit and not token["ended"] and not in_list:
            return [], BARE_YEAR
        elif not explicit and quarters:  # "Q3 of fiscal 2024 and 2025"
            periods += [f"Q{q} FY{y}" for y in years for q in quarters]
        else:
            after, j = [], i + 1  # "fiscal 2025 Q1 and Q2"
            while is_quarter(j) and (joined(j, _HAS) if not after else joined(j, _LIST) or joined(j, _RANGE)):
                after += _through(after[-1], number(j)) if after and joined(j, _RANGE) else [number(j)]
                j += 1
            if after and not (j < len(tokens) and not is_quarter(j) and joined(j, _OF)):
                periods += [f"Q{q} FY{this}" for q in after]
                quarters, i = after, j - 1
            elif in_list and quarters and this != year:
                return [], QUARTER_OR_YEAR
            else:
                periods += [f"FY{y}" for y in years]
                quarters = []
        year, after_year = this, True
        i += 1

    if waiting:  # "fiscal 2025 and its fourth quarter"
        if year is None:
            return [], None
        periods += [f"Q{q} FY{year}" for q in waiting]
    return list(dict.fromkeys(periods)), None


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


def answer_metric(conn: psycopg.Connection, question: str, decision,
                  as_of: date | datetime) -> NumbersOutcome:
    """`decision` is the router's RouteDecision; only its route and tickers are used."""
    if calculation_requested(question):
        return NumbersOutcome(
            Answer("abstained", decision.route,
                   "I can't provide that: it needs a calculation from several figures, and only "
                   "figures as reported can be looked up here.", reason="needs_calculation"),
            escalate="needs_calculation")
    missing: list[Abstention] = []
    answer = _metric_answer(conn, question, decision, as_of, missing)
    return NumbersOutcome(answer, missing=tuple(missing))


def _metric_answer(conn, question, decision, as_of, missing: list[Abstention]) -> Answer:
    """One sentence for each metric and period named, in the order asked. One without a figure
    is named with its reason; it is never left out in silence."""
    metrics = read_metrics(question)
    periods, unclear = read_periods(question)
    if unclear:
        return Answer("clarify", decision.route, f"That's ambiguous: {unclear}. Could you specify?",
                      reason=unclear)
    if not metrics or not periods or not decision.tickers:
        return Answer("abstained", decision.route, "Couldn't pin down the metric, period, or company precisely.",
                      reason="unresolved metric/period/entity")

    answers: list[tuple[str, Answer]] = []
    for key, name in metrics:
        if key is None:
            answers.append((name, _cannot(decision, f"{name if len(metrics) == 1 else 'it'} is not"
                                          " one of the figures that can be looked up here",
                                          "unmapped_metric")))
            missing.append(Abstention(name, ", ".join(decision.tickers), "unmapped_metric",
                                      f"{name!r} is not a metric of this lane"))
            continue
        for period in periods:
            heading = period if len(metrics) == 1 else f"{name} for {period}"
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
    reasons = [a.reason if a.status == "answered" else f"{heading.replace(' for ', ' ')} {a.reason}"
               for heading, a in answers if a.reason]
    return Answer("answered" if found else "abstained", decision.route,
                  " ".join(sentences + [POSTURE] if found else sentences),
                  list(dict.fromkeys(c for a in found for c in a.citations)),
                  [n for a in found for n in a.numbers],
                  "; ".join(dict.fromkeys(reasons)) or None)


_CANNOT = "I can't provide that: "


def _cannot(decision, why: str, reason: str) -> Answer:
    return Answer("abstained", decision.route, f"{_CANNOT}{why}.", reason=reason)


def _period_answer(conn, decision, mk: str, period: str, as_of,
                   missing: list[Abstention]) -> Answer:
    """One metric for one period, for one company or several."""
    if len(decision.tickers) >= 2:
        res = metric_compare(conn, decision.tickers, mk, period, as_of=as_of)
        parts, cites, backing, reasons = [], [], [], []
        for leg in res.results:
            if isinstance(leg, Abstention):
                why = plain_reason(conn, leg, mk, period, as_of)
                parts.append(f"{leg.ticker}: no data, because {why}")
                reasons.append(why)
                missing.append(leg)
                continue
            if not verify(leg, claimed_value=leg.value).ok:
                return _cannot(decision, _FAILED, "verify failed")
            parts.append(f"{leg.ticker} {as_reported(leg.value, leg.unit)}")
            cites.append(cite(leg))
            backing.append(leg)
        if not backing:
            return _cannot(decision, "; ".join(dict.fromkeys(reasons)),
                           "; ".join(dict.fromkeys(leg.reason for leg in res.results)))
        note = " (not every company has a comparable figure, so compare with care)" if res.caveat else ""
        text = f"{_label(mk).title()} for {period} — " + "; ".join(parts) + note + "."
        return Answer("answered", decision.route, text, cites, backing, res.caveat)

    tk = decision.tickers[0]
    if mk == "gross_margin":
        res = derived_margin(conn, tk, period, as_of=as_of)
    elif period.startswith("Q4"):
        res = q4_value(conn, tk, mk, int(period[-4:]), as_of=as_of)
    else:
        res = metric_value(conn, tk, mk, period, as_of=as_of)

    if isinstance(res, Abstention):
        missing.append(res)
        return _cannot(decision, plain_reason(conn, res, mk, period, as_of), res.reason)
    if not verify(res, claimed_value=res.value).ok:
        return _cannot(decision, _FAILED, "verify failed")

    citations = cite_all(res)
    # `reason` keeps the registry's own wording of the caveat; the user reads a plain one
    caveat = " (not directly comparable with other companies)" if getattr(res, "caveat", None) else ""
    text = f"{tk}'s {_label(mk)} for {period} was {as_reported(res.value, getattr(res, 'unit', 'USD'))}{caveat} {' '.join(citations)}."
    return Answer("answered", decision.route, text, citations, [res], getattr(res, "caveat", None))


_FAILED = "the figure failed its check, so it is withheld"


def _company_name(conn, ticker: str) -> str:
    row = conn.execute(
        "SELECT a.alias FROM name_aliases a JOIN tickers t USING (company_id) WHERE t.ticker = %s"
        " ORDER BY length(a.alias), a.alias COLLATE \"C\" LIMIT 1", (ticker,)).fetchone()
    return row[0] if row else ticker


def plain_reason(conn, missing: Abstention, metric: str, period: str, as_of) -> str:
    """Why there is no figure, for the user: no table names, tags or rule numbers. The original
    wording stays in `missing.detail`."""
    company, name = _company_name(conn, missing.ticker), _label(metric)
    when = f"{period[:2]} of fiscal {period[-4:]}" if period[0] == "Q" else f"fiscal {period[-4:]}"
    known = f"filings known as of {_to_dt(as_of).date()}"
    match missing.reason:
        case "unresolved_period":
            return f"{when} is not in the loaded calendar for {company}, so it cannot be answered"
        case "no_comparable_mapping":
            return f"{company} does not report a comparable {name}"
        case "unmapped_metric" if metric == "gross_margin":
            return f"{name} can be looked up for one company at a time only"
        case "unmapped_metric":
            return f"{name} is not one of the figures that can be looked up here"
        case "no_data_as_of" if metric == "gross_margin":
            return (f"{name} needs both gross profit and revenue, and the data loaded from {known}"
                    f" does not have both for {company} for {when}")
        case "no_data_as_of" if missing.reported:
            spans = ", ".join(f"{first} to {last}" for first, last in missing.reported)
            return f"the {known} give {company}'s {name} only for {spans}, not for {when} alone"
        case "no_data_as_of":
            return f"the data loaded from {known} has no {name} for {company} for {when}"
        case "non_additive":
            return (f"{company}'s {name} for {when} is not reported on its own in the loaded data,"
                    " and a per-share figure cannot be computed from the other quarters")
        case "insufficient_data":
            return (f"{company}'s {name} for {when} is not reported on its own, and the data loaded"
                    f" from {known} lacks a figure needed to compute it")
        case "no_calendar" | "non_tiling_periods":
            return (f"{company}'s {name} for {when} is not reported on its own, and its quarters do"
                    " not add up to the fiscal year in the loaded calendar")
    return f"there is no {name} for {company} for {when}"
