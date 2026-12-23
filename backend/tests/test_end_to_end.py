"""The whole system on stand-in models: one question of each kind (HLD §8.2), through ask() and
through the API, without an LLM, with one, and with the agent on."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date

import pytest
from fastapi.testclient import TestClient
from small_corpus import APPLE, AS_OF, LEAK, MICROSOFT, NVIDIA, act, load

from us_rag.models.base import ModelSet, ModelTimeout
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query.ask import ask
from us_rag.serve.api import create_app
from us_rag.settings import Settings
from us_rag.trace import TraceWriter

NUMBER = "What was Apple's total net sales for fiscal year 2025?"
COMPARE = "Compare Apple's and Microsoft's total revenue for fiscal year 2025."
TEXT = "What risks did Microsoft disclose related to artificial intelligence?"
WHY = "Why did Apple's gross margin change?"
GROWTH = "How fast did NVIDIA's revenue grow in fiscal 2025?"
IN_WORDS = "How do NVIDIA and Microsoft each describe their exposure to AI?"
AMBIGUOUS = "What was Apple's Q3 2024 revenue?"
OUT_OF_SCOPE = "What is Apple's CUSIP number?"

# setting -> configuration, is there an LLM, AGENT_ENABLED
SETTINGS = {
    "no LLM": ("today", False, False),
    "LLM": ("today", True, False),
    "agent": ("with_agent", True, True),
    "agent without an LLM": ("with_agent", False, True),
}
TEXT_STAGES = ["rewrite", "search", "rerank", "context", "generate"]


@dataclass
class Case:
    setting: str
    question: str
    route: str
    status: str
    reason: str | None = None
    shows: tuple[str, ...] = ()       # in the text
    filings: tuple[str, ...] = ()     # each cited
    replies: tuple[str, ...] = ()     # what the LLM says, in order
    steps: list[str] = field(default_factory=list)  # the agent's actions


def _everywhere(question, route, status, **expected):
    return [Case(setting, question, route, status, **expected) for setting in SETTINGS]


def _text(question, *filings, reply):
    """A question for the text lane: passages without an LLM, a written answer with one."""
    return [Case("no LLM", question, "narrative", "answered", "no_llm", filings=filings),
            Case("LLM", question, "narrative", "answered", replies=(reply,))]


def _agent(question, *replies, shows, filings):
    """A question for the agent: with it, and what is left of the question without an LLM."""
    return [Case("agent", question, "agent", "answered", shows=shows, filings=filings,
                 replies=replies, steps=[json.loads(r)["action"] for r in replies]),
            Case("agent without an LLM", question, "narrative", "answered",
                 "agent_unavailable; no_llm")]


_LOOKUP = {"company": "NVDA", "metric": "revenue"}
_NEEDS = "needs_calculation"
_NO_PERIOD = "metric without a period — needs the fiscal period (and basis)"
CASES = [
    *_everywhere(NUMBER, "metric", "answered", shows=("$416,161 million",), filings=(APPLE,)),
    *_everywhere(COMPARE, "metric", "answered", shows=("$416,161 million", "$281,724 million"),
                 filings=(APPLE, MICROSOFT)),
    *_text(TEXT, MICROSOFT, reply="It may face harm to its reputation [p1]."),
    Case("agent", TEXT, "narrative", "answered", filings=(MICROSOFT,),
         replies=("It may face harm to its reputation [p1].",)),
    Case("agent without an LLM", TEXT, "narrative", "answered", "no_llm", filings=(MICROSOFT,)),
    # with the agent off, every question keeps the lane it had before R1 (R1_lld.md §17)
    Case("no LLM", WHY, "clarify", "clarify", _NO_PERIOD),
    Case("LLM", WHY, "clarify", "clarify", _NO_PERIOD),
    *_agent(WHY, act("lookup_metric", company="Apple", metric="gross_margin", period="FY2025"),
            act("search_filings", query="gross margin change", companies=["AAPL"]),
            act("finish", answer="In fiscal 2025 it was 46.9% [r1], due to the mix of products [p1].",
                citations=["r1", "p1"]), shows=("46.9%",), filings=(APPLE,)),
    Case("no LLM", GROWTH, "metric", "abstained", _NEEDS),
    Case("LLM", GROWTH, "metric", "abstained", _NEEDS),
    *_agent(GROWTH, act("lookup_metric", **_LOOKUP, period="FY2024"),
            act("lookup_metric", **_LOOKUP, period="FY2025"),
            act("calculate", operation="percent_change", inputs=["r1", "r2"]),
            act("finish", answer="NVIDIA's revenue grew by 114.2% [r3].", citations=["r3"]),
            shows=("114.2%",), filings=(NVIDIA,)),
    *_text(IN_WORDS, NVIDIA, MICROSOFT, reply="NVIDIA names AI demand [p1], Microsoft AI rules [p2]."),
    *_agent(IN_WORDS, act("search_filings", query="exposure to AI", companies=["NVDA"]),
            act("search_filings", query="artificial intelligence risks", companies=["MSFT"]),
            act("finish", answer="NVIDIA depends on AI spending [p1]; Microsoft fears regulation"
                " [p2].", citations=["p1", "p2"]), shows=("AI spending",),
            filings=(NVIDIA, MICROSOFT)),
    *_everywhere(AMBIGUOUS, "clarify", "clarify",
                 reason="'Q# YYYY' is ambiguous: fiscal vs calendar quarter"),
    *_everywhere(OUT_OF_SCOPE, "unanswerable", "refused",
                 reason="security identifiers such as the CUSIP are not held here"),
]


@pytest.fixture
def system(conn, tmp_path):
    """system(case) -> (settings, models, writer, configuration)."""
    load(conn)

    def make(case):
        configuration, has_llm, agent = SETTINGS[case.setting]
        llm = StandInLLM(case.replies) if has_llm else None
        return (Settings(agent_enabled=agent), ModelSet(embedder=StandInEmbedder(), llm=llm),
                TraceWriter(tmp_path), configuration)

    return make


def _saved_trace(folder):
    (file,) = folder.glob("*.jsonl")
    (line,) = file.read_text(encoding="utf-8").splitlines()
    return json.loads(line)


def _check(case, configuration, status, route, reason, text, citations, trace):
    assert (route, status, reason) == (case.route, case.status, case.reason)
    assert bool(citations) == (status == "answered")
    assert all(any(filing in c for c in citations) for filing in case.filings), citations
    assert all(part in text for part in case.shows), text
    assert LEAK not in json.dumps(trace) and "SECRET" not in text and "999,999" not in text

    assert trace["configuration"]["name"] == configuration
    assert (trace["question"], trace["as_of"]) == (case.question, AS_OF.isoformat())
    assert trace["outcome"]["status"] == status and trace["outcome"]["citations"] == citations
    assert trace["routing"]["version"] == "rules" and trace["routing"]["route"]
    assert [step["action"] for step in trace["agent_steps"]] == case.steps
    replied = [call for call in trace["llm_calls"] if not call["error"]]
    assert len(replied) == len(case.replies)  # and no reply was left unused
    ran = [(s["stage"], s["version"]) for s in trace["stages"]]
    if route == "narrative":
        assert list(dict.fromkeys(stage for stage, _ in ran))[:5] == TEXT_STAGES
        assert ran[:4] == [("rewrite", "off"), ("search", "meaning+all_words"), ("rerank", "off"),
                           ("context", "top_results")]
        assert ran[-1] == (("check", "standard") if case.replies else ("generate", "passages"))
        assert trace["chunk_set"]["name"] == "standard"
    elif route == "agent":
        searches = case.steps.count("search_filings")
        assert [stage for stage, _ in ran] == TEXT_STAGES[:4] * searches
        assert trace["checks"][-1]["lane"] == "agent" and trace["checks"][-1]["ok"]
    else:
        assert ran == []
    if route == "metric" and status == "answered":
        assert trace["numbers"]
    assert bool(trace["fallbacks"]) == (reason or "").endswith("no_llm")


def _name(case):
    return f"{case.setting}: {case.question[:32]}"


@pytest.mark.parametrize("case", CASES, ids=_name)
def test_through_ask(conn, system, tmp_path, case):
    settings, models, writer, configuration = system(case)
    r = ask(conn, case.question, as_of=AS_OF, configuration=configuration, settings=settings,
            models=models, writer=writer)
    _check(case, configuration, r.status, r.route, r.reason, r.text, r.citations,
           _saved_trace(tmp_path))


class _Shared:
    """The test's own connection, which the API must not close."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


@pytest.mark.parametrize("case", CASES, ids=_name)
def test_through_the_api(conn, system, tmp_path, case):
    settings, models, writer, configuration = system(case)
    client = TestClient(create_app(settings, models, lambda: _Shared(conn), writer))
    reply = client.post("/query", json={"question": case.question, "as_of": AS_OF.isoformat(),
                                        "configuration": configuration, "include_trace": True})
    assert reply.status_code == 200, reply.text
    r = reply.json()
    saved = _saved_trace(tmp_path)
    assert r["trace_id"] == saved["trace_id"] == r["trace"]["trace_id"]
    _check(case, configuration, r["status"], r["route"], r["reason"], r["text"], r["citations"],
           saved)


def test_every_kind_of_question_is_asked_in_every_setting():
    asked = {(case.setting, case.question) for case in CASES}
    assert len(asked) == len(CASES) == 8 * len(SETTINGS)


def test_the_filing_from_the_future_is_found_once_it_is_public(conn, system):
    """Without this, the leak checks above could pass because nothing ever finds the filing."""
    settings, models, writer, _ = system(CASES[0])
    options = dict(as_of=date(2027, 2, 1), configuration="today", settings=settings,
                   models=models, writer=writer)
    assert "$999,999 million" in ask(conn, NUMBER, **options).text
    risks = ask(conn, "What risks did Apple disclose about its supply chain?", **options)
    assert "SECRET-FROM-THE-FUTURE" in risks.text


def test_what_the_numbers_lane_lacks_is_in_the_trace(conn, system, tmp_path):
    settings, models, writer, _ = system(CASES[0])
    r = ask(conn, "Compare Apple's and Walmart's total revenue for fiscal year 2025.",
            as_of=AS_OF, configuration="today", settings=settings, models=models, writer=writer)
    missing = _saved_trace(tmp_path)["routing"]["missing"]
    assert r.route == "metric" and len(missing) == 1 and "WMT" in json.dumps(missing)


def test_an_llm_that_times_out_leaves_the_passages(conn, system, tmp_path):
    case = Case("LLM", TEXT, "narrative", "answered", "no_llm", filings=(MICROSOFT,))
    settings, _, writer, configuration = system(case)
    llm = StandInLLM([ModelTimeout("gemma", "http://localhost:1", "no reply within 120 seconds")])
    r = ask(conn, TEXT, as_of=AS_OF, configuration=configuration, settings=settings, writer=writer,
            models=ModelSet(embedder=StandInEmbedder(), llm=llm))
    _check(case, configuration, r.status, r.route, r.reason, r.text, r.citations,
           _saved_trace(tmp_path))
    assert "no reply within 120 seconds" in r.trace.fallbacks[0]
