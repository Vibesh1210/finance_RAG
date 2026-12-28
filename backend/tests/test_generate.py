"""The old entry point `answer()`: metric and period extraction (pure), and the check on a
written reply (test database, no model)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from us_rag.models.stand_in import StandInEmbedder
from us_rag.query import retrieve
from us_rag.query.generate import _as_reported, answer, extract_metric_key, extract_period
from us_rag.query.types import POSTURE


def test_extract_metric_key():
    assert extract_metric_key("What was Apple's total net sales for FY2025?") == "revenue"
    assert extract_metric_key("Apple's net income") == "net_income"
    assert extract_metric_key("diluted earnings per share") == "diluted_eps"
    assert extract_metric_key("total assets") == "total_assets"
    assert extract_metric_key("What did the CEO say?") is None


def test_extract_period_year_forms():
    assert extract_period("for fiscal year 2025") == "FY2025"
    assert extract_period("for fiscal 2024") == "FY2024"
    assert extract_period("revenue FY2025") == "FY2025"
    assert extract_period("for the fiscal year ended January 26, 2025") == "FY2025"


def test_extract_period_quarter_forms():
    assert extract_period("revenue for Q3 FY2025") == "Q3 FY2025"
    assert extract_period("its fourth-quarter 2024 revenue") == "Q4 FY2024"


def test_extract_period_none_when_absent():
    assert extract_period("What was Walmart's revenue?") is None


def test_as_reported_scale_and_per_share():
    assert _as_reported(Decimal("416161000000"), "USD") == "$416,161 million"
    assert _as_reported(Decimal("13.64"), "USD/shares") == "$13.64 per share"


# ---- answer(): a written reply passes the same check as in ask() (reads the test database) ----

QUESTION = "What risks did Apple disclose about its supply chain?"
AS_OF = date(2026, 3, 1)
FILING = "AAPL-2025-01-01"
SOURCE = f"[{FILING} · Item 1A]"


@pytest.fixture
def ask_old(conn, stand_in_chunks, monkeypatch):
    """`answer()` on two chunks of one section, with a prepared reply in place of an LLM."""
    stand_in_chunks("AAPL", "Item 1A", "Risks to the supply chain: Apple has 47 suppliers.")
    stand_in_chunks("AAPL", "Item 1A", "Supply chain risks also rose. Apple spent $12 million on them.")
    embedder = StandInEmbedder()
    monkeypatch.setattr(retrieve, "embed_query", lambda text: embedder.embed([text])[0].dense)

    def ask(reply=None):
        return answer(conn, QUESTION, as_of=AS_OF,
                      generate_fn=None if reply is None else lambda question, evidence: reply)

    return ask


def test_without_an_llm_the_old_answer_is_what_it_was(ask_old):
    result = ask_old()
    assert (result.status, result.route, result.reason) == ("answered", "narrative", None)
    srcs = f"Item 1A of {FILING}, Item 1A of {FILING}"
    assert result.text == f"Relevant disclosure is in {srcs} (as of {AS_OF}). {POSTURE}"
    assert result.citations == [SOURCE, SOURCE]


def test_a_supported_reply_is_shown_with_the_sources_it_cites(ask_old):
    result = ask_old(f"Apple has 47 suppliers {SOURCE}. It spent $12 million on them {SOURCE}.")
    assert (result.status, result.reason, result.citations) == ("answered", None, [SOURCE])
    assert result.text == (f"Apple has 47 suppliers {SOURCE}. It spent $12 million on them {SOURCE}."
                           f" {POSTURE}")


@pytest.mark.parametrize(("reply", "kind"), [
    (f"Apple has 48 suppliers {SOURCE}.", "number"),
    (f"It spent $12 billion on them {SOURCE}.", "number"),
    (f"It lost nine hundred billion dollars {SOURCE}.", "number"),
    ("Apple has 47 suppliers.", "citation"),
    ("Apple has 47 suppliers [AAPL-2025-01-01 · Item 7].", "citation"),
    ("", "citation"),
    (None, "citation"),
])
def test_an_unsupported_reply_never_reaches_the_user(ask_old, conn, reply, kind):
    result = ask_old(reply) if reply is not None else answer(
        conn, QUESTION, as_of=AS_OF, generate_fn=lambda question, evidence: None)
    assert result.status == "abstained" and kind in result.reason
    assert result.reason.startswith("check_failed: ") and result.citations == []
    for claim in ("48", "12 billion", "nine hundred", "47 suppliers"):
        assert claim not in result.text
