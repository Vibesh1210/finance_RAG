"""Reading numbers out of written text: the shared base of the text-lane and agent checks."""

from __future__ import annotations

import time
from datetime import date
from decimal import Decimal

import pytest

from us_rag.query.numbers_in_text import (
    extract_numbers,
    ABSENT,
    contains_joined,
    is_non_claim,
    joined_numbers,
    matches_text,
    matches_value,
    scale_stated_above,
    stated_scales,
    text_mismatch,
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
    # a table cell carries no scale word, so the table's note decides
    assert matches_text(_one("$416,161 million"), "(in millions) Total net sales $ 416,161")
    assert not matches_text(_one("$416,161 million"), "Total net sales $ 416,161")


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


# ---- however it is written, a number is read whole and with its scale ----


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("USD500 million", [("500", "million")]),
        ("US$500 million", [("500", "million")]),
        ("_500 million_", [("500", "million")]),
        ("**47** billion", [("47", "billion")]),
        ("47  billion", [("47", "billion")]),
        ("47\nbillion", [("47", "billion")]),
        ("47 billions", [("47", "billion")]),
        ("47 (in billions)", [("47", "billion")]),
        ("$47bln and $47b and $47 B and 47bn", [("47", "billion")] * 4),
        ("$47T, 47 tn", [("47", "trillion")] * 2),
        ("47 mln, 47 mil", [("47", "million")] * 2),
        ("5 pct, 5 per cent", [("5", "percent")] * 2),
        (".5%", [("0.5", "percent")]),
        ("...500", [("500", None)]),
        ("4\u200b7", [("47", None)]),
        ("78\n%\nTotal", [("78", "percent")]),
        # not a scale: the next column's title, a heading, "M&A", the unit of the table below
        ("1,234\n% Change", [("1234", None)]),
        ("in 2024 M&A rose", [("2024", None)]),
        ("416\nMillions of dollars", [("416", None)]),
        ("in 2025 (in millions)", [("2025", None)]),
        # amounts that begin like a label
        ("repaid notes 1,250 million", [("1250", "million")]),
        ("Note 12 billion", [("12", "billion")]),
        ("Items 1, 47 million", [("47", "million")]),
        ("Notes 500 600", [("500", None), ("600", None)]),
        ("Notes\n47", [("47", None)]),
        ("Item 98.7", [("98.7", None)]),
        ("the 10,000th store", [("10000", None)]),
        ("[0000320193-25-000079 · sales of $999 billion]", [("999", "billion")]),
        ("42. ", [("42", None)]),
        ("Stores:\n42) in total", [("42", None)]),
        ("1. One\n2. Two\n42. Three", [("42", None)]),
    ],
)
def test_reads_numbers_however_they_are_written(text, expected):
    assert _found(text) == expected


@pytest.mark.parametrize("text", ["Item 2.02", "Items 1, 1A and 7", "[0000320193-25-000079]",
                                  "[0000320193-25-000079 · Q3 FY2025 · as-of 2026-03-01]"])
def test_more_labels(text):
    assert _found(text) == []


def test_a_badly_grouped_number_is_read_whole_and_matches_only_itself():
    mention = _one("416,1612")
    assert mention.raw == "416,1612"
    assert not matches_text(mention, "416 and 4161612")
    assert not matches_text(_one("4161612"), "416,1612")
    assert matches_text(mention, "a total of 416,1612")
    assert not matches_value(mention, Decimal(4161612), "USD")


def test_digits_joined_to_letters_are_reported_apart():
    text = "The H100 costs approx.500 or 1.5e9 in Q3 FY2025, see [p1] and Item 7."
    assert joined_numbers(text) == ["H100", "approx.500", "1.5e9"]
    assert contains_joined("H100", "our h100 chips")
    assert not contains_joined("H100", "our H1000 chips")


@pytest.mark.parametrize("gap", [" ", "\n", " \n"])
def test_long_gaps_are_read_quickly(gap):
    start = time.process_time()
    assert _found(f"5{gap * 20_000}x{gap * 20_000}6") == [("5", None), ("6", None)]
    assert time.process_time() - start < 5


# ---- a scale word needs a scale in the source ----


@pytest.mark.parametrize(
    "note",
    ["(in millions)", "$ in millions", "($ millions)", "(Millions of dollars)", "Millions of dollars",
     "(dollars in millions)", "Dollars in millions (unless otherwise noted)",
     "(In millions, except per share amounts)", "Year ended December 31,(in millions)", "($M)",
     "(unaudited; in millions except per share figures)",
     "(In millions, except number of shares, which are reflected in thousands)"],
)
def test_a_note_gives_the_scale_of_the_figures_under_it(note):
    table = f"{note}\n2025\n2024\nTotal net sales\n$\n416,161\n$\n391,035"
    assert text_mismatch(_one("$416,161 million"), table) is None
    assert "million" in text_mismatch(_one("$416,161 billion"), table)
    assert text_mismatch(_one("$416,161 thousand"), table)
    assert text_mismatch(_one("$416,161"), table) is None  # no scale word: the digits decide


def test_other_scales_in_notes():
    for note, scale in [("(in billions)", "billion"), ("dollars in thousands", "thousand"),
                        ("($000)", "thousand"), ("(in trillions)", "trillion")]:
        assert matches_text(_one(f"47 {scale}"), f"{note}\nLoans\n47")
        assert not matches_text(_one("47 million"), f"{note}\nLoans\n47")


def test_the_second_scale_of_a_note_is_not_for_money():
    table = "(In millions, except number of shares, which are reflected in thousands)\nShares\n15,000"
    assert matches_text(_one("15,000 thousand"), table)
    assert not matches_text(_one("$15,000 thousand"), table)


def test_a_scale_that_the_source_does_not_state_fails_with_the_reason():
    assert text_mismatch(_one("$47 billion"), "It has 47 stores") == "states no scale for it"
    assert text_mismatch(_one("$47 billion"), "It has 48 stores") == ABSENT
    assert text_mismatch(_one("$47 billion"), "sales of $47 million") == "states it in million"
    # words about large amounts are not a note
    assert not matches_text(_one("47 million"), "We serve millions of customers in 47 states")


def test_each_table_has_its_own_note():
    two = "(in millions)\nSales\n416\nLoans (table below)\n(in billions)\n2025\nCards\n47"
    assert matches_text(_one("416 million"), two) and matches_text(_one("47 billion"), two)
    assert not matches_text(_one("416 billion"), two) and not matches_text(_one("47 million"), two)


def test_a_note_on_one_row_is_for_that_row_only():
    table = ("(in millions, except ratios)\n2025\nActive customers (in thousands) (a)\n70,000\n"
             "Average loans\n12,345")
    assert matches_text(_one("70,000 thousand"), table)
    assert matches_text(_one("$12,345 million"), table)
    assert not matches_text(_one("$12,345 thousand"), table)


def test_the_note_of_one_row_never_serves_another_row():
    table = "Total paid members (000s)\n79,600\nLess merchandise costs\n54,996"
    assert matches_text(_one("79,600 thousand"), table)
    assert text_mismatch(_one("$54,996 thousand"), table) == "states no scale for it"
    assert not matches_text(_one("$54,996 thousand"), "Costs\n54,996\nPaid members (000s)\n79,600")
    # a chunk that starts inside a table: the next table's note is used
    assert matches_text(_one("$54,996 million"), "Costs\n54,996\n(in millions)\n2025\nSales\n1")


def test_a_percent_needs_a_percent_in_the_source():
    assert text_mismatch(_one("47%"), "It has 47 stores") == "states no scale for it"
    assert matches_text(_one("47%"), "47 percent")
    assert matches_text(_one("8%"), "2025\n2024\n% Change\nSales\n416,161\n391,035\n8")
    assert matches_text(_one("46.9%"), "Gross margin as a percentage of net sales\n46.9")
    assert not matches_text(_one("$8 million"), "% Change\nSales\n8")
    assert not matches_text(_one("391,035%"), "% Change\nSales\n391,035")
    assert not matches_text(_one("8%"), "% Change\nPrice\n$ 8")
    prose = "In the third quarter the company opened 47 stores in the western part of the country, too."
    assert not matches_text(_one("47%"), f"% Change\n{prose}")
    assert matches_text(_one("50 basis points"), "Change in basis points\nMargin\n50")


def test_the_scales_a_text_announces():
    assert stated_scales("In billions, sales were 416,161.") == {"billion"}
    assert stated_scales("Sales were $416 billion.") == set()


def test_a_wrong_scale_word_on_a_tool_result_fails():
    revenue, share = Decimal("416161000000"), Decimal("7.46")
    for wrong in ("$416.2 million", "$416.2 trillion", "$416,161 billion", "$416.2", "$416.2bln (x)"):
        expected = "bln" in wrong
        assert matches_value(_one(wrong), revenue, "USD") is expected, wrong
    assert not matches_value(_one("$7.46 million"), share, "USD/shares")
    assert not matches_value(_one("0.47 million"), Decimal("0.469"), "ratio")


def test_rounding_keeps_two_significant_digits():
    assets, ratio, share = Decimal("619003000000"), Decimal("0.0643"), Decimal("7.46")
    assert not matches_value(_one("$1 trillion"), assets, "USD")
    assert not matches_value(_one("$0.6 trillion"), assets, "USD")
    assert matches_value(_one("$0.62 trillion"), assets, "USD")
    assert matches_value(_one("$1.0 trillion"), Decimal("996000000000"), "USD")
    assert not matches_value(_one("6%"), ratio, "ratio") and matches_value(_one("6%"), Decimal("0.06"), "ratio")
    assert matches_value(_one("0.7%"), Decimal("0.00699"), "ratio")  # to a tenth of a point
    assert not matches_value(_one("0.0%"), Decimal("0.0004"), "ratio")
    assert matches_value(_one("$5 billion"), Decimal(5 * 10**9), "USD")  # exact
    assert matches_value(_one("$7.5"), share, "USD/shares")
    for count in ("7", "0", "1"):  # a whole number is a count
        assert not matches_value(_one(count), share, "USD/shares")
        assert not matches_value(_one(count), Decimal("0.67"), "ratio")
    assert not matches_value(_one("7"), Decimal("7.00"), "USD/shares")
    assert not matches_value(_one("€619 billion"), assets, "USD")


# ---- numbers in words and in other characters ----


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("nine hundred billion dollars", [("900", "billion")]),
        ("$nine hundred billion", [("900", "billion")]),
        ("a NINE-HUNDRED-BILLION-DOLLAR loss", [("900", "billion")]),
        ("nine\u200bhundred billion", [("900", "billion")]),
        ("9 hundred billion", [("900", "billion")]),
        ("5 thousand million", [("5000", "million")]),
        ("half a billion, a half billion", [("0.5", "billion")] * 2),
        ("a million", [("1", "million")]),
        ("one and a half billion", [("1.5", "billion")]),
        ("four hundred sixteen billion, one hundred sixty-one million", [("416161", "million")]),
        ("one million, two million and three million", [("1", "million"), ("2", "million"), ("3", "million")]),
        ("four point five percent", [("4.5", "percent")]),
        ("fifty percent (50%)", [("50", "percent")] * 2),
        ("five to seven percent", [("5", None), ("7", "percent")]),
        ("twenty-five basis points", [("25", "basis_points")]),
        ("five dollars", [("5", None)]),
        ("one thousand two hundred fifty", [("1250", None)]),
        ("forty-seven stores in thirteen states", [("47", None), ("13", None)]),
        ("¾ and 2½%", [("0.75", None), ("2.5", "percent")]),
        ("⑨", [("9", None)]), ("Ⅻ", [("12", None)]), ("４７%", [("47", "percent")]),
        ("½ million", [("0.5", "million")]),
    ],
)
def test_numbers_in_words_and_other_characters_are_read_like_digits(text, expected):
    assert _found(text) == expected
    assert joined_numbers(text) == []


@pytest.mark.parametrize("text", [
    "one of the largest", "the first of two reasons", "a third party", "one or more of our segments",
    "the twenty-first century", "one at a time", "two of our ten segments", "a one-year term",
    "at one point two suppliers failed", "zero tolerance", "a dollar amount", "millions of customers",
    "hundreds of millions of dollars", "no one", "the second half", "a quarter of the year"])
def test_number_words_in_prose_are_not_figures(text):
    assert _found(text) == [] and joined_numbers(text) == []


def test_a_year_in_words_is_a_year():
    assert _one("two thousand twenty-five").is_year


@pytest.mark.parametrize("text", ["⅓", "2⅓", "五百亿"])
def test_a_number_without_a_plain_value_matches_only_itself(text):
    assert joined_numbers(text) == [text]
    assert contains_joined(text, f"a total of {text} here") and not contains_joined(text, "a total")


def test_raised_and_lowered_digits_belong_to_their_word():
    assert joined_numbers("CO₂ per m²") == ["CO2", "m2"]
    assert contains_joined("CO2", "less CO₂") and _found("CO₂") == []


def test_many_number_words_are_read_quickly():
    start = time.process_time()
    for words in ("nine " * 5_000, "one hundred and " * 5_000, "a million, " * 5_000, "half a " * 5_000):
        extract_numbers(words)
    assert time.process_time() - start < 10


# ---- quantities that look like years ----


@pytest.mark.parametrize("text", ["2026 stores", "2026 new stores", "a 2026-store chain", "€2025",
                                  "USD 2025", "$2025", "2026 employees", "2025 dollars",
                                  "2025 square feet"])
def test_a_quantity_that_looks_like_a_year_is_not_a_year(text):
    assert not _one(text).is_year


@pytest.mark.parametrize("text", ["in 2026", "fiscal 2026 stores", "FY2025", "2025 revenue",
                                  "2025, stores", "2025 store openings", "the year 2025 employees"])
def test_a_year_stays_a_year(text):
    assert _one(text).is_year


# ---- a scale note that stands above the passage, in an earlier chunk of its section ----

PROSE = "Sales rose because customers bought more machines than in the year before."
STATEMENT = "All amounts are presented in millions of dollars, unless otherwise specified."


@pytest.mark.parametrize("above", [
    "(in millions)\n2025\n2024\nSales\n$\n500\n$\n400",
    f"{PROSE}\n(Millions of dollars)\n2025\n2024\nSales\n500\n400",
    "Our results were as follows (in millions):\n2025\n2024\nSales\n500\n400",
    "(in millions)\nPaid members (000s)\n79,600\nSales\n500",  # a note on one row is passed over
])
def test_the_note_of_the_same_table_may_stand_above_the_passage(above):
    source = "Net earnings\n1,234\n1,100"
    assert text_mismatch(_one("$1,234 million"), source) == "states no scale for it"
    assert scale_stated_above(_one("$1,234 million"), source, above)
    assert not scale_stated_above(_one("$1,234 billion"), source, above)
    assert not scale_stated_above(_one("$1,235 million"), source, above)
    assert not scale_stated_above(_one("12%"), "Net earnings\n12", above)


@pytest.mark.parametrize("between", [
    PROSE,                                                    # the table has ended
    "The number of employees by segment was:",                # another one is introduced
    "2025\n2024",                                             # another one has its own headings
    "September 27, 2025\nSeptember 28, 2024",
    "(in billions)",                                          # and here its own note
])
def test_the_note_of_another_table_does_not_count(between):
    above = f"(in millions)\n2025\n2024\nSales\n500\n400\n{between}"
    assert not scale_stated_above(_one("$1,234 million"), "Total\n1,234", above)
    assert not scale_stated_above(_one("$1,234 million"), f"{between}\nTotal\n1,234",
                                  "(in millions)\n2025\n2024\nSales\n500\n400")


def test_a_table_note_is_not_for_prose_and_a_row_of_counts_is_not_money():
    above = "(in millions)\n2025\n2024\nSales\n500\n400"
    assert not scale_stated_above(_one("$1,234 million"), "We spent $1,234 on new stores in 2025.", above)
    for row in ("Number of employees", "Weighted average shares", "Net income per share",
                "Unit counts at period end", "Number of client advisors", "Net yield on loans"):
        assert not scale_stated_above(_one("$1,234 million"), f"{row}\n1,234", above)
    assert not scale_stated_above(_one("$7.46 million"), "Diluted\n7.46", above)
    assert not scale_stated_above(_one("$22 million"), "Net sales\n-22", above)
    assert scale_stated_above(_one("$22 million"), "Net sales\n(22)", above)
    volumes = "(thousands of barrels daily)\n2025\n2024\nGasoline\n500\n400"
    assert not scale_stated_above(_one("$1,234 thousand"), "Heavy fuels\n1,234", volumes)
    assert scale_stated_above(_one("1,234 thousand"), "Heavy fuels\n1,234", volumes)


@pytest.mark.parametrize("above", [
    f"{STATEMENT}\nOVERVIEW\n{PROSE}",
    f"(amounts in millions, except per share data)\nFORWARD-LOOKING STATEMENTS\n{PROSE}",
])
def test_a_statement_about_the_whole_section_counts_for_money_anywhere_below_it(above):
    assert scale_stated_above(_one("$1,234 million"), "We spent $1,234 on new stores in 2025.", above)
    assert scale_stated_above(_one("$1,234 million"), "Net earnings\n1,234", above)
    assert not scale_stated_above(_one("$1,234 billion"), "We spent $1,234 on new stores.", above)
    for source in ("We employ 1,234 people.", "Number of stores\n1,234",
                   "We raised the fee from $60 to $1,234 per year.", "It cost $1,234,000 to build."):
        assert not scale_stated_above(_one("$1,234 million"), source, above), source
        assert not scale_stated_above(_one("$60 million"), source, above), source
        assert not scale_stated_above(_one("$1,234,000 million"), source, above), source
    assert not scale_stated_above(_one("1,234 million"), "We employ 1,234 people.", above)
    # the table's own note decides, not the statement
    assert not scale_stated_above(_one("$1,234 million"), "Total\n1,234", f"{above}\n(in thousands)\nSales\n5")


@pytest.mark.parametrize("above", [
    "", PROSE,
    "(in millions)\nSales\n500\n" + PROSE,                     # the first table's note, no statement
    f"All amounts in the table below are in millions of dollars.\n{PROSE}",
    f"{STATEMENT}\n{PROSE}\nAll amounts are presented in thousands of dollars.\n{PROSE}",
    f"{PROSE} We serve millions of customers.",
])
def test_what_is_no_statement_about_the_section(above):
    assert not scale_stated_above(_one("$1,234 million"), "We spent $1,234 on new stores in 2025.", above)
