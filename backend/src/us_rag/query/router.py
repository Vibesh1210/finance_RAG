"""Phase 5 router (design §6.0): map a question to a typed route.

Deterministic for M0 (ADR-0014) — auditable, testable, and it cannot commit the one
dangerous misroute (a numeric question going to the text-only path). Entity resolution and
fiscal resolution run BEFORE routing; the router never guesses a period. An LLM classifier
is the drop-in upgrade behind the same `RouteDecision` interface.

Routes: metric (SQL) · narrative (retrieval) · graph (M2+) · unanswerable · clarify · hybrid.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import psycopg

from us_rag.models.base import ModelBadReply
from us_rag.prompts import run_prompt
from us_rag.query.numbers import (
    BARE_YEAR,
    QUARTER_YEAR,
    TICKER_END,
    Reading,
    calculation_requested,
    not_covered,
    read_question,
    segment_qualifier,
)
from us_rag.query.stages.types import QuestionContext

ROUTES = {"metric", "narrative", "graph", "unanswerable", "clarify", "hybrid", "agent"}

# companies outside the 10-name universe that show up in questions -> out of coverage
OUT_OF_UNIVERSE = {
    "tesla", "chevron", "amd", "google", "alphabet", "amazon", "meta", "ford",
    "intel", "oracle", "tsmc", "samsung", "berkshire", "pfizer", "boeing",
}
COUNTRIES = {
    "germany", "china", "europe", "india", "japan", "france", "canada",
    "mexico", "brazil", "britain", "italy", "spain",
}

_METRIC = r"revenue|net sales|sales|net income|income|earnings|eps|margin|assets|liabilities|equity|cash flow|capex|capital expenditure|profit|book value|how much"
_NARRATIVE = r"risk|disclose|discuss|describe|management (say|said|discussion)|commentary|factors|md&a|outlook|strategy|competition|account(ed|ing) for|what did .* (say|disclose|describe|discuss)|how did .* (say|describe|account|affect|change|compare)"
_SEGMENT = r"segment|membership fee|data center|intelligent cloud|services revenue|products revenue|construction industries|consumer & community|precision ag"
_GRAPH = r"which of .*suppliers|suppliers? also|exposed to|same .*(supplier|vendor)|concentration among|customers of|trace the .*relationship|relationship between .* and"

# multi-step questions (R1). "eps" needs the word boundary: "keeps", "steps"
_ANY_METRIC = rf"\b(?:{_METRIC})"
_WHY = r"\bwhy\b|\bhow come\b|\bwhat (?:drove|caused|explain(?:s|ed)|(?:is|was) behind|led to|contributed to)\b|\breasons? (?:for|behind)\b"
_SAID = r"\b(?:say|says|said|disclos\w*|discuss\w*|describ\w*|mention\w*|explain\w*|comment\w*|risks?|outlook|strategy)\b"
_WHAT_WAS_SAID = rf"\b(?:what|how) (?:did|does|do|has|have)\b.*{_SAID}|\brisks?\b|\bcommentary\b"
_HOW_COMPARED = r"\bhow (?:did|do|does|has|have)\b.*\bcompar\w*"
_SIDE_BY_SIDE =r"\bcompar\w*|\bdiffer\w*|\bversus\b|\bvs\b|\beach\b|\bboth\b"


# who is a supplier, customer or competitor of whom: the shapes graph/answer.py can read
_PARTNER = r"(?:competitors?|rivals?|suppliers?|vendors?|customers?|clients?)"
_LINK = "|".join((
    rf"^(?:who|what|which|list|name)\b.*(?:['’]s|s['’])(?: \w+){{0,2}} {_PARTNER}\W*$",  # X's suppliers
    rf"^(?:who|what|which|list|name)\b.*\bthe (?:\w+ ){{0,2}}{_PARTNER} of\b",
    rf"^(?:which|what) {_PARTNER} (?:do|does|did|is|are)\b.*\b(?:name[sd]?|list(?:s|ed)?|mention(?:s|ed)?"
    r"|cite[sd]?|identif(?:y|ies|ied)|share|have|common)\b",
    rf"^(?:which|what) (?:of (?:our|the) )?(?:\w+ )?(?:companies|firms)\b.*\b(?:{_PARTNER}|competes?"
    r" with|supply|supplies)\b",
    r"^who (?:do|does|did) .*\b(?:compete with|supply|sell to|buy from)\b",
    r"^who (?:competes? with|supply|supplies)\b",
    rf"^(?:is|are) .*\ban? (?:\w+ )?{_PARTNER} (?:of|to)\b",
    r"\brelationship between .* and\b",
))
_FIGURES = r"\bhow (?:much|many)\b|concentrat|percent|%"


@dataclass
class RouteDecision:
    route: str
    confidence: float
    tickers: list[str] = field(default_factory=list)
    reason: str = ""


def _entity_scanners(conn: psycopg.Connection):
    names: list[tuple[str, str]] = []  # (lowercased alias, ticker)
    for tk, alias in conn.execute(
        "SELECT t.ticker, a.alias FROM name_aliases a JOIN tickers t USING (company_id)"
    ).fetchall():
        names.append((alias.lower(), tk))
    tickers = [row[0] for row in conn.execute("SELECT ticker FROM tickers").fetchall()]
    return names, tickers


def scan_entities(conn: psycopg.Connection, question: str) -> list[str]:
    """In-universe companies mentioned. Names matched case-insensitively; bare tickers only
    as uppercase words (so 'DE'/'CAT' don't match the words 'de'/'cat')."""
    names, tickers = _entity_scanners(conn)
    low = re.sub(r"\bjohnson and johnson\b", "johnson & johnson", question.lower())
    found: list[str] = []
    for alias, tk in names:
        if len(alias) >= 3 and re.search(rf"\b{re.escape(alias)}\b", low) and tk not in found:
            found.append(tk)
    for tk in tickers:
        if re.search(rf"\b{tk}{TICKER_END}", question) and tk not in found:
            found.append(tk)
    return found


def _has_period(q: str) -> bool:
    return bool(re.search(r"fy ?'?\d\d|fiscal ?20\d\d|q[1-4]\b|\b20\d\d\b", q))


def multi_step_reason(question: str, tickers: list[str]) -> str | None:
    """Why this question needs several steps, or None if it does not.

    Several steps (HLD §8.2): "why" or "what drove" with a metric; a calculation (growth,
    change, "how fast", CAGR, difference, ratio, "how much more"); how a figure compares across
    periods or companies; a comparison in words of two or more companies ("how do X and Y each
    describe ..."). NOT several steps: a plain request for one metric and period, for any number of
    companies ("Compare Apple's and Microsoft's total revenue for fiscal year 2025"), and a plain
    question about what one company said.
    """
    q = question.lower()
    has_metric = bool(re.search(_ANY_METRIC, q))
    what_was_said = bool(re.search(_WHAT_WAS_SAID, q))
    if len(tickers) >= 2:
        if re.search(_SAID, q):
            return "compares in words what several companies say"
        if re.search(_SIDE_BY_SIDE, q) and not has_metric and not re.search(_GRAPH, q):
            return "compares several companies in words"
    if (read := _figure_compared(question, tickers)) and not read.unclear:
        return f"compares a figure across {'periods' if len(read.periods) > 1 else 'companies'}"
    if has_metric and not what_was_said:
        if re.search(_WHY, q):
            return "asks for the reason behind a figure"
        if calculation_requested(question):
            return "needs a calculation over several figures"
    return None


def _figure_compared(question: str, tickers: list[str]) -> Reading | None:
    """"How did Apple's gross margin in fiscal 2025 compare with fiscal 2024?", "How did Apple's
    revenue compare with Microsoft's in fiscal 2025?": figures we hold, for several periods, or for
    several companies and a period, or for years that must be asked back, and no word beside them
    that is unaccounted for. "How did ... compare" alone is no sign of a question about the text."""
    if not re.search(_HOW_COMPARED, question.lower()):
        return None
    read = read_question(question)
    several = len(read.periods) > 1 or (len(tickers) > 1 and read.periods)
    if not (several or read.unclear) or not read.metrics:
        return None
    if read.calculation or read.names or read.other or read.span or read.unheld:
        return None
    return read if all(key for key, _ in read.metrics) else None


def _asks_for_links(question: str, tickers: list[str]) -> bool:
    """Who supplies, buys from or competes with a company that is named. An outside company is
    known only by its capital letter; the graph lane says so when it has never heard of it."""
    q = question.lower().strip()
    return (re.search(_LINK, q) is not None
            and not re.search(rf"{_NARRATIVE}|{_ANY_METRIC}|{_FIGURES}", q)
            and (bool(tickers) or re.search(r"\s[A-Z]", question) is not None))


def classify(question: str, tickers: list[str], *, multi_step: bool = False,
             links: bool = False) -> RouteDecision:
    """Pure routing decision given the question text and the resolved in-universe tickers
    (separated from DB entity-scanning so the routing rules are unit-testable).

    `multi_step=True` (configurations with the agent on) adds the route `agent`: tested right
    after the out-of-scope rules, and used instead of `hybrid`. The default is unchanged from
    M0, because gate 5 checks those routes.

    `links=True` (configurations with the graph on) sends more relationship questions to `graph`.
    It comes before the rule on companies outside the ten, because the graph knows those too."""
    q = question.lower()

    # ---- 1. unanswerable classes (specific, high confidence) ----
    if re.search(r"\bcusip\b", q):
        return RouteDecision("unanswerable", 0.98, tickers, "security identifiers such as the CUSIP are not held here")
    if re.search(r"price target|analyst|intraday|\d\s*(a|p)\.?m\b|stock price|share price", q):
        return RouteDecision("unanswerable", 0.9, tickers, "stock prices and analyst estimates are not covered")
    if re.search(r"earnings call|q ?& ?a|conference call|ceo (say|said)|analyst q", q):
        return RouteDecision("unanswerable", 0.9, tickers, "earnings-call transcripts are not held here")
    if re.search(rf"\bin ({'|'.join(COUNTRIES)})\b", q) and re.search(_METRIC, q):
        return RouteDecision("unanswerable", 0.85, tickers, "figures by country are not covered")
    if links and _asks_for_links(question, tickers):
        return RouteDecision("graph", 0.8, tickers, "asks who is a supplier, customer or competitor")
    out = [w for w in OUT_OF_UNIVERSE if re.search(rf"\b{re.escape(w)}\b", q)]
    if out:
        if tickers:  # comparing an in-universe company against one we don't cover
            return RouteDecision("clarify", 0.8, tickers, f"{out[0].title()} is not one of the companies covered, so only the other can be answered")
        return RouteDecision("unanswerable", 0.9, tickers, f"{out[0].title()} is not one of the 10 companies covered")

    if tickers and (refusal := _names_an_outsider(question, tickers)):
        return refusal

    # ---- 1b. several steps → agent (before the ambiguity rules, HLD §8.2) ----
    if multi_step and (why := multi_step_reason(question, tickers)):
        return RouteDecision("agent", 0.8, tickers, why)

    # two figures side by side are for the numbers lane, although _NARRATIVE has "how did ... compare"
    narrative_intent = bool(re.search(_NARRATIVE, q)) and _figure_compared(question, tickers) is None
    metric_intent = bool(re.search(_METRIC, q))

    # ---- 2. narrative intent wins over graph keywords (a 'supply-chain risk' is narrative) ----
    if narrative_intent and not re.search(r"which of|trace the|relationship between", q):
        return RouteDecision("narrative", 0.85, tickers, "qualitative / narrative question")

    # ---- 3. graph (relational) ----
    if re.search(_GRAPH, q):
        return RouteDecision("graph", 0.85, tickers, "relationships between companies are not covered yet")

    # ---- 4. clarify (ambiguity — design §4.6/§6.6) ----
    if re.search(r"q[1-4]\s*20\d\d", q) and "fy" not in q:
        return RouteDecision("clarify", 0.75, tickers, QUARTER_YEAR)
    if len(tickers) >= 2 and re.search(r"quarter|q[1-4]", q) and "fy" not in q:
        return RouteDecision("clarify", 0.7, tickers, "cross-company quarter misalignment — fiscal periods differ")
    if re.search(r"\bin 20\d\d\b", q) and metric_intent and not re.search(r"fiscal|fy", q):
        return RouteDecision("clarify", 0.65, tickers, BARE_YEAR)
    if re.search(r"gross (margin|profit)", q) and "JPM" in tickers:
        return RouteDecision("clarify", 0.75, tickers, "JPMorgan is a bank — no gross margin; not comparable")
    if metric_intent and tickers and not _has_period(q):
        return RouteDecision("clarify", 0.6, tickers, "metric without a period — needs the fiscal period (and basis)")

    # ---- 5. segment & point-in-time preliminary → narrative path for M0 (ADR-0013) ----
    if re.search(_SEGMENT, q):
        return RouteDecision("narrative", 0.7, tickers, "segment question → narrative path for M0 (#13)")
    if re.search(r"as of|had .*(reported|announced)|announced", q):
        return RouteDecision("narrative", 0.7, tickers, "point-in-time preliminary → press-release retrieval")
    if metric_intent and tickers and (other := _other_than_a_total(question)):
        return RouteDecision("narrative", 0.7, tickers, _other_reason(other))

    # ---- 6. metric (SQL path) ----
    if metric_intent and tickers:
        return RouteDecision("metric", 0.85, tickers, "quantitative → exact-numbers SQL path")

    # ---- 7. default ----
    if multi_step:
        return RouteDecision("agent", 0.5, tickers, "no rule matched → agent")
    return RouteDecision("hybrid", 0.5, tickers, "unclear → hybrid (both legs), reconcile at generation")


def _names_an_outsider(question: str, tickers: list[str]) -> RouteDecision | None:
    """A company we do not cover, in a question about a metric of one we do. Unlike the list
    OUT_OF_UNIVERSE, this finds names nobody wrote down, by their place in the sentence."""
    read = read_question(question)
    if read.metrics and read.names:
        return RouteDecision("clarify", 0.8, tickers, not_covered(read.names, tickers))
    return None


def _other_than_a_total(question: str) -> str | None:
    """The words that make a metric something else than the company's reported total: a product, a
    region, "excluding", "guidance", or any word that read_question() cannot account for."""
    read = read_question(question)
    if read.calculation:  # its verbs are not qualifiers; only a product counts
        return segment_named(question)
    return read.other if read.metrics and read.other else None


def segment_named(question: str) -> str | None:
    """The product or segment whose figure the question asks for, or None. For the agent, which
    may look up any metric: growth and metrics that are not held count too. ask() puts the word
    in the context, and the agent loop then refuses its metric tools, which hold company totals
    only."""
    found = re.search(_SEGMENT, question.lower())
    return segment_qualifier(question) or (found[0] if found else None)


def _other_reason(words: str) -> str:
    return f"a figure other than the company's reported total ({words})"


def route(conn: psycopg.Connection, question: str) -> RouteDecision:
    """Resolve entities deterministically, then classify (design §6.0 — resolution first)."""
    return classify(question, scan_entities(conn, question))


# ---- R1: router versions, chosen by the configuration (R1_lld.md §11) ----


def rules(ctx: QuestionContext) -> RouteDecision:
    """The ordered rules above."""
    return classify(ctx.question, scan_entities(ctx.conn, ctx.question),
                    multi_step=ctx.configuration.agent, links=ctx.configuration.graph)


def model(ctx: QuestionContext) -> RouteDecision:
    """The LLM names the lane; companies still come from scan_entities.

    An unusable reply raises ModelBadReply: ask() then falls back to `rules` and records it, or
    stops in strict mode. With the agent off, a reply of `agent` becomes `hybrid`.
    """
    llm = ctx.require_llm()
    tickers = scan_entities(ctx.conn, ctx.question)
    companies = ctx.conn.execute(
        "SELECT c.name, t.ticker FROM companies c JOIN tickers t USING (company_id)"
        " ORDER BY t.ticker").fetchall()
    reply = run_prompt(llm, ctx.trace, "route", json_mode=True, question=ctx.question,
                       companies=", ".join(f"{name} ({ticker})" for name, ticker in companies),
                       found=", ".join(tickers) or "none")
    route, confidence, reason = _read_reply(llm.name, reply.text)
    if route == "agent" and not ctx.configuration.agent:
        route = "hybrid"
    if route == "metric":  # the same two tests as in the rules
        if refusal := _names_an_outsider(ctx.question, tickers):
            return refusal
        if other := _other_than_a_total(ctx.question):
            route, reason = "narrative", _other_reason(other)
    return RouteDecision(route, confidence, tickers, reason)


# The lanes the prompt offers. These three show their reason to the user, so they get a fixed
# one: the model's own words could contain a figure, and no figure may come from a model.
_MODEL_ROUTES = {"metric", "narrative", "agent", "graph", "clarify", "unanswerable"}
_SHOWN_REASONS = {
    "clarify": "a detail is missing or can be read in two ways, such as the company, the period,"
               " or fiscal versus calendar",
    "unanswerable": "it asks for something outside the filings held here",
    "graph": "it asks about relationships between companies, which are not covered",
}


def _read_reply(model_name: str, text: str) -> tuple[str, float, str]:
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):  # the second: JSON nested thousands deep
        data = None
    if not isinstance(data, dict):
        raise ModelBadReply(model_name, "router", "the reply is not a JSON object")
    route, confidence = data.get("route"), data.get("confidence")
    if not isinstance(route, str) or route not in _MODEL_ROUTES:
        raise ModelBadReply(model_name, "router", "it names no lane that exists")
    if type(confidence) not in (int, float) or not 0 <= confidence <= 1:  # also refuses NaN
        raise ModelBadReply(model_name, "router", "the confidence is not a number from 0 to 1")
    return route, float(confidence), _SHOWN_REASONS.get(route) or str(data.get("reason") or "")


VERSIONS = {"rules": rules, "model": model}
