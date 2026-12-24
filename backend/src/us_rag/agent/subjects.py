"""What a figure in a sentence is said to be about: which company, fiscal period and metric. Used by
the agent's final check, after a figure was found to equal a result (loop.py, _support).

    sentence -> the companies, periods and metrics it names -> which of them stand right beside the
    figure -> compared with the subjects of the result

Two strengths of evidence, for each of the three kinds:
- BOUND: the name stands right beside the figure, with only words between that cannot change what is
  meant ("Apple's revenue in fiscal 2025 was $X", "$X in fiscal 2025", "$X for Apple"). The result
  must be about exactly that.
- NAMED: the sentence names it somewhere. The result must be about one of the names. A name that is
  only there for comparison ("than Microsoft", "since fiscal 2023") asks for nothing.
A kind that the sentence does not name is not compared.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from us_rag.agent.types import NumberResult, Subject
from us_rag.query.numbers import HELD_METRICS, SALES_METRICS, _metric_spans, read_metrics
from us_rag.store.seed import ALIASES

# loop.py replaces a period's end that is written out as a date by one of these characters, so that
# its digits are not read as figures and the check still knows the date.
FIRST_DATE_MARK, MAX_DATES = 0xF000, 256

# Each name becomes one character, so that a pattern can speak of "a company", "a period".
_C, _P, _M, _N = "\ue000-\ue0ff", "\ue100-\ue1ff", "\ue200-\ue2ff", "\ue300-\ue3ff"
_BASE = {"company": 0xE000, "period": 0xE100, "metric": 0xE200, "other_metric": 0xE300}


# The part of a fiscal year is a number: 1 to 4 for a quarter, 6 or 9 for the first six or nine
# months (a filed cash-flow total, ADR-0026), None for the full year.
_LAST_QUARTER = {6: 2, 9: 3}
_YEAR_TO_DATE = 99  # "year to date" in a sentence: 6 or 9


@dataclass(frozen=True)
class _Period:
    year: int | None = None
    part: int | None = None
    fiscal: bool = False       # "fiscal 2025", not only "2025"
    end: date | None = None

    def fits(self, subject: Subject, quarters_meant: bool = False) -> bool:
        year, part = _label(subject)
        same_part = part == self.part or (self.part == _YEAR_TO_DATE and part in _LAST_QUARTER)
        if self.end:  # one day may end a quarter and the first six months
            return subject.period_end in (None, self.end) and (
                same_part or (self.part is None and part not in _LAST_QUARTER))
        if year is None:
            return True
        same_year = self.year in (None, year) or (
            not self.fiscal and subject.period_end is not None
            and subject.period_end.year == self.year)
        if self.part:
            return same_year and same_part
        return same_year and (part is None or quarters_meant and part not in _LAST_QUARTER)


@dataclass(frozen=True)
class _Name:
    start: int
    end: int
    kind: str
    value: object  # a ticker, a _Period, a metric key, or the words of a metric we do not hold


# ---- the names in a sentence ----

_TICKER_OF = {alias.lower(): ticker for ticker, names in ALIASES.items() for alias in names}
_COMPANY = re.compile(
    rf"(?<!\w)(?:(?P<alias>(?i:{'|'.join(re.escape(a) for a in sorted(_TICKER_OF, key=len, reverse=True))}))"
    rf"|(?P<ticker>{'|'.join(ALIASES)}))(?!\w)(?! of\b)"
    r"(?:,? (?:Inc|Incorporated|Corp|Corporation|Co|Company)\b\.?| & (?:Co|Company)\b\.?| Wholesale\b)*"
    rf"(?: \((?:{'|'.join(ALIASES)})\))?")

_YEAR = r"(?:19|20)\d\d"
_FISCAL = rf"(?:(?:fiscal(?: years?)?|FY|FYE) ?['’]?(?P<fy>{_YEAR})|FY ?['’]?(?P<short>\d\d))(?!\d|[.,]\d)"
_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4}
_QUARTER = r"(?:(?P<q{0}>first|second|third|fourth)(?: fiscal)?[ -]quarter|Q(?P<n{0}>[1-4]))(?!\w)"
_DATE = f"[{chr(FIRST_DATE_MARK)}-{chr(FIRST_DATE_MARK + MAX_DATES - 1)}]"
# "the first six months of fiscal 2025", "six months ended <date>", "the nine-month total"
_MONTHS = (r"(?:first[ -](?:{0})[ -]months?|(?:{0})-months?|(?:{0}) months?(?= (?:ended|ending|of|to)\b)"
           r"|first[ -]{1})")
_TO_DATE = (
    rf"(?:(?P<m6>{_MONTHS.format('six|6', '(?:half|(?:two|2)(?: fiscal)? quarters)')})"
    rf"|(?P<m9>{_MONTHS.format('nine|9', '(?:three|3)(?: fiscal)? quarters')})"
    rf"|(?P<ytd>year[ -]to[ -]date|YTD))(?!\w)(?: (?:period|total|figure))?"
    rf"(?:,? (?:ended|ending|to|through)(?: on)? (?P<to>{_DATE})"
    rf"|,? (?:(?:of|in|for) )?(?:the )?(?:(?P<mf>fiscal(?: year)?|FY) ?['’]?)?(?P<my>{_YEAR})(?!\d|[.,]\d))?")
_PERIOD = re.compile(
    rf"(?<!\w)(?:{_TO_DATE}|{_QUARTER.format(1)}(?:['’]s)?"
    rf"(?:,? (?:(?:of|in) )?(?:the )?(?:(?P<qf>fiscal(?: year)?|FY) ?['’]?)?(?P<qy>{_YEAR})(?!\d|[.,]\d))?"
    rf"|{_FISCAL}(?:(?:['’]s)? {_QUARTER.format(2)})?"
    rf"|(?<![$€£¥.,/-])(?P<bare>{_YEAR})(?![\w%]|[.,]\d|-\d| ?(?:thousand|million|billion|trillion|percent)\b))",
    re.IGNORECASE)
_DATE_MARK = re.compile(_DATE)
_LISTED_YEAR = re.compile(r"(?:,|,? and|,? or|,? to|,? through| ?[–-]) ?")

# "sales" here is no figure's name
_NOT_SALES = re.compile(r"\bsales(?= (?:volumes?|force|teams?|prices?|mix|personnel|channels?)\b)")

_PROFITS = frozenset(("gross_profit", "operating_income", "net_income", "diluted_eps"))
_LOOSE = [(re.compile(rf"\b(?:{words})\b"), keys) for words, keys in (  # words that may mean several
    (r"profits?|profitab\w+|income|earnings|earn(?:s|ed|ing)?|made|makes?|bottom line|per share"
     r"|lost|loss(?:es)?", _PROFITS),
    (r"margins?", frozenset(("gross_margin",))), (r"assets", frozenset(("total_assets",))),
    (r"liabilities", frozenset(("total_liabilities",))),
    (r"equity|book value", frozenset(("stockholders_equity",))),
    (r"cash(?: flows?)?", frozenset(("operating_cash_flow",))),
    (r"spen[dt]\w*|invest\w*", frozenset(("capital_expenditure",))),
    (r"turnover|top line", SALES_METRICS), (r"costs?", frozenset(("cost_of_revenue",))))]


@lru_cache(maxsize=256)
def _names(sentence: str, dates: tuple[date, ...]) -> tuple[_Name, ...]:
    """Every company, period and metric the sentence names, in order and without overlaps."""
    found = [_Name(*m.span(), "company", m["ticker"] or _TICKER_OF[m["alias"].lower()])
             for m in _COMPANY.finditer(sentence) if m.group()[0].isupper()]
    periods: list[_Name] = []
    for m in _PERIOD.finditer(sentence):
        quarter = m["q1"] or m["q2"]
        number = _ORDINALS[quarter.lower()] if quarter else int(m["n1"] or m["n2"] or 0) or None
        if m["m6"] or m["m9"] or m["ytd"]:
            number = 6 if m["m6"] else 9 if m["m9"] else _YEAR_TO_DATE
        year = m["my"] or m["qy"] or m["fy"] or m["bare"] or (m["short"] and f"20{m['short']}")
        fiscal = bool(m["fy"] or m["short"] or m["qf"] or m["mf"])
        if m["bare"] and periods and periods[-1].value.fiscal and _LISTED_YEAR.fullmatch(
                sentence, periods[-1].end, m.start()):
            fiscal = True  # "fiscal 2024 and 2025"
        end = dates[ord(m["to"]) - FIRST_DATE_MARK] if m["to"] else None
        periods.append(_Name(*m.span(), "period", _Period(year and int(year), number, fiscal, end)))
    found += periods
    found += [_Name(*m.span(), "period", _Period(end=dates[ord(m.group()) - FIRST_DATE_MARK]))
              for m in _DATE_MARK.finditer(sentence)]
    lower = "".join(c.lower() if len(c.lower()) == 1 else c for c in sentence).replace("’", "'")
    lower = _NOT_SALES.sub("_____", lower)
    found += [_Name(begin, end, "metric" if key else "other_metric", key or lower[begin:end])
              for begin, end, key in _metric_spans(lower) if key != ""]
    names, reached = [], 0
    for name in sorted(found, key=lambda n: (n.start, -n.end)):
        if name.start >= reached:
            names.append(name)
            reached = name.end
    return tuple(names)


# ---- what stands right beside a figure ----

_UP = r"rises?|rose|risen|gr[eo]ws?|grown|increased?|increases|climbed|improved|expanded|jumped|surged|up"
_DOWN = r"falls?|fell|fallen|declined?|declines|decreased?|decreases|dropped|drops?|slipped|shrank|down"
_MOVED = rf"(?:(?:had|has|was|were|is) )?(?:{_UP}|{_DOWN}|changed|went)(?: [a-z]+ly)?(?: by| to)?"
_LINK = (rf"(?:,? (?:{_MOVED}|of|was|were|is|are|at|totall?ed|reached|hit|came to|came in at"
         r"|amounted to|stood at|equall?ed|had|has|reported|posted|recorded|generated|earned"
         r"|delivered|achieved)|:| ?[–—|=-]| ?\()")
_ABOUT = (r"(?: ?(?:about|around|approximately|approx\.|roughly|nearly|almost|just|over|under|some"
          r"|an?|the|more than|less than|[a-z]+ly))*")
_KIND = r"(?:(?:total|reported|annual|full-year|overall|own|quarterly|consolidated|its|the) )*"
_IN = r"(?:in|for|during|at the end of|by the end of|as of|at)"
_CHANGE_NOUN = r"(?: (?:increase|rise|growth|gain|decrease|decline|drop|fall|higher|lower))?"

_BEFORE = {
    # Apple's fiscal 2025 revenue was · Apple had · Apple (
    "company": re.compile(
        rf"([{_C}])(?:['’]s?)?(?: [{_P}](?:['’]s)?)?(?: {_KIND}[{_M}{_N}](?: growth)?)?"
        rf"(?: {_IN} [{_P}],?)?{_LINK}?{_ABOUT} ?$"),
    # In fiscal 2025, Apple's revenue was · FY2024:
    "period": re.compile(
        rf"([{_P}])(?:['’]s)?,?(?: [{_C}](?:['’]s?)?)?"
        rf"(?: {_KIND}[{_M}{_N}](?: growth)?(?: (?:at|of|for) [{_C}])?)?{_LINK}?{_ABOUT} ?$"),
    # revenue in fiscal 2025 was · revenue rose by
    "metric": re.compile(
        rf"([{_M}])(?: growth)?(?: (?:at|of|for) [{_C}])?(?: {_IN} [{_P}],?)?{_LINK}?{_ABOUT} ?$"),
}
_AFTER = {
    "company": re.compile(
        rf"^\)?(?: (?:(?:in|of) )?{_KIND}[{_M}{_N}])? ?(?:(?:for|at|by) |\()([{_C}])"
        rf"(?!,? ?(?:and|or|&|,) ?[{_C}])"),
    "period": re.compile(
        rf"^\)?{_CHANGE_NOUN}(?: (?:(?:in|of) )?{_KIND}[{_M}{_N}])?(?: (?:for|at) [{_C}])? ?"
        rf"(?:{_IN} |\()(?:the )?([{_P}])(?!,? ?(?:and|or|to|through|&|,|–) ?[{_P}])"),
    "metric": re.compile(rf"^{_CHANGE_NOUN}(?: (?:in|of))? {_KIND}([{_M}])"),
}
_CLASS = {"company": _C, "period": _P, "metric": _M + _N}
# "than Microsoft", "compared with fiscal 2023": the name is there for comparison
_COMPARED = re.compile(
    r"\b(?:compared (?:with|to)|relative to|versus|vs\.?|against|than|unlike|from|since|after|before"
    r"|over|until|on|exceed\w*|above|below|beyond|ahead of|behind)"
    r"(?: (?:in|at|for|that of|those of|the|its))* ?$", re.IGNORECASE)
_PERIOD_ENDED = re.compile(  # "the year ended September 27, 2025"
    rf"(?:the )?(?:(?:fiscal|full) )?(?:year|quarter|period|(?:three|twelve) months) (?:ended|ending) (?:on )?"
    rf"(?=[{_P}])", re.IGNORECASE)
_MARK = re.compile(r" ?\[\s*[pr]\d+(?:\s*[,;]\s*[pr]\d+)*\s*\]")

# "from $60.9 billion": a figure of an earlier period than the one the sentence is about
_FROM = re.compile(
    rf"\b(?:from|compared (?:with|to)|versus|vs\.?|against|than|above|below|exceed\w*)"
    rf"(?: (?:[{_C}](?:['’]s)?|{_KIND}[{_M}{_N}]|of|that of|a|its|the|prior-year|previous))*{_ABOUT} ?$",
    re.IGNORECASE)
_EARLIER = (r"(?:(?:in |from |for )?(?:the |its )?(?:prior|previous|preceding|last)[ -](?:fiscal )?year"
            r"|(?:a|one|the) year (?:earlier|before|ago)|year[- ]earlier)\b")
_EARLIER_AFTER = re.compile(rf"^\)?(?: (?:in|of)? ?{_KIND}[{_M}{_N}])?,? \(?{_EARLIER}", re.IGNORECASE)
_EARLIER_ANYWHERE = re.compile(_EARLIER, re.IGNORECASE)
_YEAR_ON_YEAR = re.compile(
    rf"\byear[- ](?:over|on)[- ]year\b|\bYoY\b|\b(?:from|than|over|on|compared with|compared to) {_EARLIER}",
    re.IGNORECASE)
_FULL_YEAR = r"(?:full|whole|entire)[ -](?:fiscal[ -])?year"
_FULL_YEAR_BEFORE = re.compile(rf"\b{_FULL_YEAR}(?:['’]s)?(?: (?:total|figure))?(?: of)?{_ABOUT} ?$", re.IGNORECASE)
_FULL_YEAR_AFTER = re.compile(rf"^\)?(?: (?:for|in|over))? \(?(?:the )?{_FULL_YEAR}\b", re.IGNORECASE)
_RANGE = re.compile(rf"\bfrom ([{_P}]) to ([{_P}])")
_BASELINE = re.compile(
    rf"^\)?{_CHANGE_NOUN}(?: (?:in|of) {_KIND}[{_M}{_N}])?(?: {_IN} [{_P}],?)?"
    rf" (?:from|over|since|than(?: in)?|on|versus|vs\.?|compared (?:with|to)) ([{_P}])", re.IGNORECASE)
_TWO_COMPANIES = re.compile(  # one name is enough in "Walmart's was $405.75 billion larger"
    r"\b(?:more|less|larger|smaller|higher|lower|greater|bigger|above|below|ahead|behind|exceed\w*"
    r"|gap|difference|lead|than|two|both|other|rival\w*|peers?|between|times)\b", re.IGNORECASE)


class _Sentence:
    """One sentence around one figure."""

    def __init__(self, text: str, start: int, end: int, dates: tuple[date, ...]) -> None:
        self.text = text
        self.names = [n for n in _names(text, dates) if n.end <= start or n.start >= end]
        self.before, self.after = self._shape(0, start), self._shape(end, len(text))
        self.whole = self._shape(0, len(text))

    def _shape(self, begin: int, stop: int) -> str:
        parts, at = [], begin
        for i, name in enumerate(self.names):
            if begin <= name.start and name.end <= stop and i < 256:
                parts += [self.text[at:name.start], chr(_BASE[name.kind] + i)]
                at = name.end
        text = _MARK.sub("", "".join([*parts, self.text[at:stop]]))
        return _PERIOD_ENDED.sub("", text)

    def _value(self, char: str) -> object:
        return self.names[ord(char) & 0xFF].value

    def named(self, kind: str) -> list:
        return [n.value for n in self.names if n.kind == kind]

    def firmly_named(self, kind: str) -> list:
        """Without those that are only there for comparison."""
        return [self._value(char[0]) for char in re.finditer(f"[{_CLASS[kind]}]", self.whole)
                if not _COMPARED.search(self.whole[:char.start()])]

    def bound(self, kind: str, *, after_first: bool = False, after: bool = True) -> object | None:
        """The name right beside the figure. None if there is none, or if it is one of a list
        ("revenue and net income were $X and $Y")."""
        sides = [self._bound_before] + [self._bound_after] * after
        for side in reversed(sides) if after_first else sides:
            if (value := side(kind)) is not None:
                return value
        return None

    def _bound_before(self, kind: str) -> object | None:
        match = _BEFORE[kind].search(self.before)
        if match is None:
            return None
        ahead, rest = self.before[:match.start(1)], self.before[match.end(1):]
        if re.search(rf"[{_CLASS[kind]}](?:['’]s?)?,? ?(?:and|or|&|,) ?{_KIND}$", ahead):
            return None
        if kind == "period" and _COMPARED.search(ahead) and not re.fullmatch(r"['’]s .*", rest):
            return None  # "compared with fiscal 2024, revenue was $X"
        if kind == "period" and re.search(r"(?<!quarter)(?<!end) of $", ahead) and rest[:1] == ",":
            return None  # "after the launch of 2024, revenue was $X"
        if kind == "company" and re.match(r"['’]s? ?(?:at |:)", rest):
            return None  # "larger than Microsoft's at $X", "faster than Apple's: 14.9%"
        return self._value(match[1])

    def _bound_after(self, kind: str) -> object | None:
        match = _AFTER[kind].search(self.after)
        return self._value(match[1]) if match else None


# ---- the comparison ----


def disagreement(sentence: str, start: int, end: int, result: NumberResult,
                 dates: Sequence[date] = (), *, percent: bool = False,
                 passages: Sequence[str] = ()) -> str | None:
    """None if `result` may be what the figure at sentence[start:end] is about. Otherwise what the
    result is and what the sentence says: "Microsoft, not Apple", "fiscal 2024, not fiscal 2025".

    `passages`: texts cited in the sentence. A bare year that one of them holds ("the plan of 2024")
    may belong to them, so it says nothing about the figure unless it stands beside it."""
    if not result.subjects:
        return None
    said = _Sentence(sentence, start, end, tuple(dates))
    return (_company(said, result) or _period(said, result, passages)
            or _metric(said, result, percent))


def _company(said: _Sentence, result: NumberResult) -> str | None:
    have = list(dict.fromkeys(s.ticker for s in result.subjects))
    if not set(have) <= set(ALIASES):
        return None
    if bound := said.bound("company"):
        if bound in have and len(have) == 1:
            return None
        if bound not in have:
            return _not(_listed(map(_company_name, have)), _company_name(bound))
    named = said.named("company")
    if not said.firmly_named("company") and not bound:
        return None
    missing = set(have) - set(named)
    if missing and not (len(have) > 1 and missing != set(have) and _TWO_COMPANIES.search(said.text)):
        others = [n for n in dict.fromkeys(named) if n not in have] or list(dict.fromkeys(named))
        only = "only " if set(others) <= set(have) else ""
        return _not(_listed(map(_company_name, have)), only + _listed(map(_company_name, others)))
    return None


def _period(said: _Sentence, result: NumberResult, passages: Sequence[str]) -> str | None:
    named = said.named("period")
    if len(result.subjects) == 1 and _label(only := result.subjects[0])[1] in _LAST_QUARTER and not any(
            p.part and p.fits(only) for p in named):
        # a running total looks like the figure of the quarter, so the sentence must say what it is
        others = _listed(dict.fromkeys(map(_period_name, named)))
        return _not(_spoken(only), others) if others else f"{_spoken(only)}, and the sentence does not say so"
    if not named or any(_label(s)[0] is None for s in result.subjects):
        return None
    quarters = re.search(r"\bquarter", said.text, re.IGNORECASE) is not None

    def fits(period: _Period, subject: Subject) -> bool:
        return period.fits(subject, quarters)

    in_order = sorted(result.subjects, key=_when)
    early, late, made_to = in_order[0], in_order[-1], result.subjects[-1]
    is_change = _label(early) != _label(late)

    def no(wrong: Sequence[_Period]) -> str:
        have = _spoken(late) if not is_change else f"from {_spoken(early)} to {_spoken(late)}"
        return _not(have, _listed(dict.fromkeys(_period_name(p) for p in wrong)))

    bound = said.bound("period", after_first=True)
    if is_change:
        for first, last in _RANGE.findall(said.whole):
            ends = said._value(first), said._value(last)
            if not (fits(ends[0], early) and fits(ends[1], late)
                    or fits(ends[0], late) and fits(ends[1], early)):
                return no(ends)
        if match := _BASELINE.search(said.after):
            base = said._value(match[1])
            if not fits(base, early) and not fits(base, late):
                return no([base])
        years = _label(late)[0] - _label(early)[0]
        if _YEAR_ON_YEAR.search(said.after[:60]) and years != 1:
            return no([]) + "a change over one year"
        if bound:
            back = fits(bound, early) and any(fits(p, late) for p in named)
            return None if fits(bound, late) or fits(bound, made_to) or back else no([bound])
        firm = _firm_periods(said, passages)
        wanted = [late, made_to] if firm else [early, late]
        return None if any(fits(p, s) for p in firm or named for s in wanted) else no(firm or named)

    from_figure = _FROM.search(said.before) is not None

    def is_earlier(than: Sequence[_Period]) -> bool:
        years = [p.year or (p.end and p.end.year) for p in than]
        return bool(years) and None not in years and _label(late)[0] < max(years)

    if _EARLIER_AFTER.search(said.after):  # "$60.9 billion a year earlier"
        years = {p.year for p in _firm_periods(said, passages) if p.fiscal}
        if len(years) == 1 and _label(late)[0] != (year := years.pop()) - 1:
            return no([]) + f"the year before fiscal {year}"
        return None
    if (_label(late)[1] is None and all(p.part and not p.end and p.year in (None, _label(late)[0]) for p in named)
            and (_FULL_YEAR_BEFORE.search(said.before) or _FULL_YEAR_AFTER.search(said.after))):
        return None  # "Q4 of fiscal 2025 was $X: $Y for the full year minus ..."
    if bound:
        # "rose to $Y from $X in fiscal 2025": the year may be that of the rise
        rise = from_figure and re.search(r"\bto\b.*\bfrom\b", said.before) and len(set(named)) == 1
        return None if fits(bound, late) or (rise and is_earlier([bound])) else no([bound])
    firm = _firm_periods(said, passages)
    if not firm or any(fits(p, late) for p in named):
        return None
    if (from_figure or _EARLIER_ANYWHERE.search(said.text)) and is_earlier(firm):
        return None
    return no(firm)


def _firm_periods(said: _Sentence, passages: Sequence[str]) -> list[_Period]:
    return [p for p in said.firmly_named("period") if p.end or p.fiscal or p.part
            or not any(re.search(rf"(?<!\d){p.year}(?!\d)", text) for text in passages)]


def _metric(said: _Sentence, result: NumberResult, percent: bool) -> str | None:
    subjects = result.subjects
    held = {s.metric for s in subjects}
    if not held <= set(HELD_METRICS):
        return None
    meant = {name for s in subjects for name in (s.metric, *s.also_called)}
    if "gross_profit" in held and held & SALES_METRICS:
        meant.add("gross_margin")
    if held == {"gross_margin"}:
        meant.add("gross_profit")  # "gross profit was 46.9% of revenue"
    is_ratio = len(held) > 1 or held == {"gross_margin"}
    have = _listed(dict.fromkeys(s.metric.replace("_", " ") for s in subjects))

    def no(keys) -> str:
        return _not(have, _listed(dict.fromkeys(key.replace("_", " ") for key in keys)))

    # "$X in revenue" names the figure, "6.4% of revenue" does not
    bound = said.bound("metric", after=not percent)
    if bound and bound not in meant and not (is_ratio and bound in SALES_METRICS and percent
                                             and held == {"gross_margin"}):
        return no([bound])
    named = {*said.named("metric"), *(k for k, _ in read_metrics(_NOT_SALES.sub("", said.text)) if k)}
    if not named or bound and len(held) == 1:
        return None
    loose = _loosely_named(said)
    if len(held) == 1:
        return None if meant & (named | loose) else no(sorted(named))
    unnamed = [s for s in subjects if not {s.metric, *s.also_called} & (named | loose)]
    if unnamed and "gross_margin" not in named & meant and not said.named("other_metric") and (
            named - meant):
        return no(sorted(named - meant))
    return None


def _loosely_named(said: _Sentence) -> set[str]:
    """What "profit", "earned" or "assets" may mean, outside the names of the metrics we hold."""
    text = said.text.lower()
    for name in said.names:
        if name.kind == "metric" and len(text) == len(said.text):
            text = text[:name.start] + "_" * (name.end - name.start) + text[name.end:]
    return {key for words, keys in _LOOSE if words.search(text) for key in keys}


# ---- wording ----


def _label(subject: Subject) -> tuple[int | None, int | None]:
    """The fiscal year and the part of it (see _LAST_QUARTER)."""
    match = re.fullmatch(r"(?:(?:Q([1-4])|([69])M) )?FY(\d{4})", subject.period or "")
    if match is None:
        return None, None
    part = match[1] or match[2]
    return int(match[3]), part and int(part)


def _when(subject: Subject) -> tuple[int, int]:
    year, part = _label(subject)
    return year or 0, _LAST_QUARTER.get(part, part or 4)


def _spoken(subject: Subject) -> str:
    year, part = _label(subject)
    return _period_name(_Period(year, part, True))


def _period_name(p: _Period) -> str:
    part = (None if p.part is None else "the year to date" if p.part == _YEAR_TO_DATE
            else f"the first {p.part} months" if p.part in _LAST_QUARTER else f"Q{p.part}")
    if p.end:
        return f"{part or 'the period'} ended {p.end}"
    year = f"{'fiscal ' if p.fiscal else ''}{p.year}" if p.year else ""
    return " of ".join(words for words in (part, year) if words)


def _company_name(ticker: str) -> str:
    return ALIASES[ticker][0]


def _listed(words) -> str:
    return " and ".join(words)


def _not(have: str, said: str) -> str:
    return f"{have}, not {said}"
