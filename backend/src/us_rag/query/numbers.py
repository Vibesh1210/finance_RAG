"""The numbers lane: a metric question -> one exact, cited sentence (HLD §8.3). No model.
Owner: engineer F.

The old entry point `answer()` and the new one `ask()` share this implementation. A question
that needs a calculation is not answered here: it is handed to the agent (R1_lld.md §11).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import psycopg

from us_rag.query.metrics import (
    Abstention,
    derived_margin,
    metric_compare,
    metric_value,
    q4_value,
)
from us_rag.query.types import POSTURE, Answer
from us_rag.query.verify import verify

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
    r"|\b(?:what|which) (?:percent(?:age)?|share|fraction) of\b|\bas a (?:percent(?:age)?|share) of\b"
    r"|\bhow (?:much|many times) (?:more|less|higher|lower|larger|bigger|smaller|greater)\b"
    # margins other than gross margin, which the lane has: "operating margin", "net income margin"
    r"|(?<!gross )\b(?:net|operating|profit|income|pre-?tax|ebitda) (?:income |profit )?margins?\b"
)


def calculation_requested(question: str) -> bool:
    """Does the question ask for growth, a change, a difference or a ratio, rather than for a
    figure as reported?"""
    return bool(_CALCULATION.search(question.lower()))


@dataclass(frozen=True)
class NumbersOutcome:
    """The answer, and why the agent should take over, if it should.

    `escalate` is set when the question needs a calculation this lane cannot do ("How fast did
    revenue grow?"). `answer` is then an abstention, returned as it is when the agent is off."""

    answer: Answer
    escalate: str | None = None


def extract_metric_key(question: str) -> str | None:
    q = question.lower()
    for keyword, key in METRIC_KEYS:
        if keyword in q:
            return key
    return None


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
    return NumbersOutcome(_metric_answer(conn, question, decision, as_of))


def _metric_answer(conn, question, decision, as_of) -> Answer:
    mk = extract_metric_key(question)
    period = extract_period(question)
    if mk is None or period is None or not decision.tickers:
        return Answer("abstained", decision.route, "Couldn't pin down the metric, period, or company precisely.",
                      reason="unresolved metric/period/entity")

    if len(decision.tickers) >= 2:
        res = metric_compare(conn, decision.tickers, mk, period, as_of=as_of)
        parts, cites, backing = [], [], []
        for leg in res.results:
            if isinstance(leg, Abstention):
                parts.append(f"{leg.ticker}: no data")
                continue
            if not verify(leg, claimed_value=leg.value).ok:
                return Answer("abstained", decision.route, "A number failed verification.", reason="verify failed")
            parts.append(f"{leg.ticker} {as_reported(leg.value, leg.unit)}")
            cites.append(cite(leg))
            backing.append(leg)
        if not backing:
            details = "; ".join(f"{leg.ticker}: {leg.detail}" for leg in res.results)
            reasons = "; ".join(dict.fromkeys(leg.reason for leg in res.results))
            return Answer("abstained", decision.route, f"I can't provide that: {details}.",
                          reason=reasons)
        note = f" ({res.caveat})" if res.caveat else ""
        text = f"{mk.replace('_', ' ').title()} for {period} — " + "; ".join(parts) + note + f". {POSTURE}"
        return Answer("answered", decision.route, text, cites, backing, res.caveat)

    tk = decision.tickers[0]
    if mk == "gross_margin":
        res = derived_margin(conn, tk, period, as_of=as_of)
    elif period.startswith("Q4"):
        res = q4_value(conn, tk, mk, int(period[-4:]), as_of=as_of)
    else:
        res = metric_value(conn, tk, mk, period, as_of=as_of)

    if isinstance(res, Abstention):
        return Answer("abstained", decision.route, f"I can't provide that: {res.detail}.", reason=res.reason)
    if not verify(res, claimed_value=res.value).ok:
        return Answer("abstained", decision.route, "A number failed verification; withholding it.", reason="verify failed")

    citations = cite_all(res)
    caveat = f" ({res.caveat})" if getattr(res, "caveat", None) else ""
    label = mk.replace("_", " ")
    text = f"{tk}'s {label} for {period} was {as_reported(res.value, getattr(res, 'unit', 'USD'))}{caveat} {' '.join(citations)}. {POSTURE}"
    return Answer("answered", decision.route, text, citations, [res], getattr(res, "caveat", None))
