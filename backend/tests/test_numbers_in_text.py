"""Reading numbers out of written text: the shared base of the text-lane and agent checks."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from us_rag.query.numbers_in_text import (
    extract_numbers,
    is_non_claim,
    matches_text,
    matches_value,
)


def _found(text):
    return [(str(m.value), m.scale) for m in extract_numbers(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Net sales were $416,161 million.", [("416161", "million")]),
        ("It rose 6.4% and 25 basis points.", [("6.4", "percent"), ("25", "basis_points")]),
        ("a 0.5 percentage point gain", [("0.5", "percent")]),
        ("$5B or 5 billion", [("5", "billion"), ("5", "billion")]),
        ("a loss of (1,234)", [("1234", None)]),
        ("In fiscal 2025 and FY2024", [("2025", None), ("2024", None)]),
        ("ended September 27, 2025.", [("27", None), ("2025", None)]),
        ("sales grew 3x", [("3", None)]),
    ],
)
def test_extracts_numbers_with_their_scale(text, expected):
    assert _found(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "See Item 7 and Item 1A.", "Items 1A and 7", "Part II, Item 1A", "the Form 10-K and 10-Q",
        "Exhibit 99.1 and EX-99.1", "Note 12", "in Q3 and Q4", "[p1] [p2, p3] [r4]",
        "[0000320193-25-000079 · Item 7]", "1. First point\n2) Second point", "the 3rd time",
    ],
)
def test_labels_and_citations_are_not_numbers(text):
    assert _found(text) == []


def _one(text):
    (mention,) = extract_numbers(text)
    return mention


def test_commas_and_trailing_zeros_do_not_matter():
    assert matches_text(_one("416161"), "Total net sales 416,161 391,035")
    assert matches_text(_one("5%"), "an increase of 5.0%")
    assert matches_text(_one("a decline of 1,234"), "(1,234)")


def test_a_rescaled_figure_is_rejected_because_rescaling_is_arithmetic():
    assert not matches_text(_one("$416 billion"), "Total net sales $ 416,161 (in millions)")
    assert not matches_text(_one("$416,161 billion"), "net sales of $416,161 million")
    # a table cell carries no scale word, so the written scale is accepted
    assert matches_text(_one("$416,161 million"), "Total net sales $ 416,161")


def test_percent_must_not_match_an_amount():
    assert not matches_text(_one("47%"), "opened 47 million square feet")
    assert not matches_text(_one("47 million"), "margin was 47%")


def test_only_years_may_come_from_the_question():
    question = "Was Apple's revenue $500 billion in fiscal 2025?"
    as_of = date(2026, 3, 1)
    assert is_non_claim(_one("in 2025"), question, as_of)
    assert is_non_claim(_one("as of 2026"), question, as_of)
    assert not is_non_claim(_one("in 2019"), question, as_of)
    assert not is_non_claim(_one("$500 billion"), question, as_of)


def test_tool_results_allow_ordinary_rounding():
    revenue = Decimal("416161000000")
    assert matches_value(_one("$416.2 billion"), revenue, "USD")
    assert matches_value(_one("$416,161 million"), revenue, "USD")
    assert not matches_value(_one("$416.3 billion"), revenue, "USD")
    assert not matches_value(_one("416,161"), revenue, "USD")  # no scale: a different amount
    assert matches_value(_one("46.9%"), Decimal("0.46905"), "ratio")
    assert not matches_value(_one("46.9%"), revenue, "USD")
    assert matches_value(_one("fell 1.2 percentage points"), Decimal("-0.0119"), "ratio")
    assert matches_value(_one("$7.46"), Decimal("7.46"), "USD/shares")
