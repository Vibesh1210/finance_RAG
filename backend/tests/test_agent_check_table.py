"""The agent's final check on sentences about real tool results: the correct ones must all pass
and the wrong ones must all fail. The values are the real ones (as of 2026-03-01), copied from
the tools; the labels are built by the real `calculate`. No model and no database."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from us_rag.agent.loop import check_agent_answer, check_clarifying_question
from us_rag.agent.tools import calculate
from us_rag.agent.types import NumberResult, ResultList
from us_rag.query.stages.types import Passage

AS_OF = date(2026, 3, 1)
QUESTION = "How did these companies do in fiscal 2025?"


def _results():
    found = ResultList()

    def add(ticker, metric, year, end, value, unit="USD"):
        return found.add_number(NumberResult(
            f"{ticker} {metric} FY{year}", Decimal(value), unit, (f"[{ticker}-{year}]",), ticker,
            metric, f"FY{year}", date.fromisoformat(end)))

    def change(operation, first, second):
        return found.add_number(calculate(operation, first, second))

    apple = [add("AAPL", "revenue", 2024, "2024-09-28", "391035000000"),              # r1
             add("AAPL", "revenue", 2025, "2025-09-27", "416161000000")]              # r2
    change("percent_change", *apple)                                                  # r3   6.43%
    change("difference", *apple)                                                      # r4   25.126bn
    margin = [add("AAPL", "gross_margin", 2024, "2024-09-28", "0.4620634981523393", "ratio"),   # r5
              add("AAPL", "gross_margin", 2025, "2025-09-27", "0.4690516410716045", "ratio")]   # r6
    change("difference", *margin)                                                     # r7   0.699%
    add("AAPL", "diluted_eps", 2025, "2025-09-27", "7.46", "USD/shares")              # r8
    deere = [add("DE", "revenue", 2024, "2024-10-27", "51716000000"),                 # r9
             add("DE", "revenue", 2025, "2025-11-02", "45684000000")]                 # r10
    change("percent_change", *deere)                                                  # r11  -11.66%
    change("difference", *deere)                                                      # r12  -6.032bn
    microsoft = add("MSFT", "total_assets", 2025, "2025-06-30", "619003000000")       # r13
    change("ratio", apple[1], microsoft)                                              # r14  0.6723
    nvidia = [add("NVDA", "revenue", 2024, "2024-01-28", "60922000000"),              # r15
              add("NVDA", "revenue", 2025, "2025-01-26", "130497000000")]             # r16
    change("percent_change", *nvidia)                                                 # r17  114.2%
    change("percent_change", *reversed(apple))                                        # r18  back in time
    change("difference", apple[1], deere[1])                                          # r19  two companies
    add("DE", "operating_income", 2025, "2025-11-02", "5000000000")                   # r20  exact 5bn
    found.add_passages([
        Passage("p1", "0000320193-25-000001", 1, "10-K", "Item 7",
                datetime(2025, 10, 31, tzinfo=timezone.utc),
                "(in millions) Services were 109,158 and grew 14% from 2019. The H100 sold well. "
                "Two customers were thirty-six percent of sales.", (1,), 9),
        Passage("p2", "0000320193-25-000002", 1, "10-K", "Item 7",
                datetime(2025, 10, 31, tzinfo=timezone.utc), "Costs were 777.", (2,), 9)])
    return found


RESULTS = _results()

CORRECT = [
    # amounts, rounded in the forms a model writes
    "Apple's revenue was $416.2 billion [r2].",
    "Apple's revenue was $416,161 million [r2].",
    "Apple's revenue was about $416 billion [r2].",
    "Apple's revenue was approx. $416 billion [r2].",
    "Apple's revenue was $416.16 billion [r2].",
    "Apple's revenue was $416,161,000,000 [r2].",
    "Apple's revenue was 416.2 billion dollars [r2].",
    "Apple's revenue was US$416.2 billion [r2].",
    "Apple's revenue was USD 416.2 billion [r2].",
    "Apple's revenue was $416.2B [r2].",
    "Apple's revenue was $0.42 trillion [r2].",
    "Apple's revenue was **$416.2 billion** [r2].",
    "Apple's revenue was four hundred sixteen billion dollars [r2].",
    "Microsoft had total assets of $619.0 billion [r13].",
    "Microsoft had total assets of roughly $619 billion [r13].",
    "Microsoft had total assets of $0.62 trillion [r13].",
    "NVIDIA's revenue was $130.5 billion [r16].",
    "NVIDIA's revenue was about $61 billion in FY2024 [r15].",
    "Deere's operating income was $5 billion [r20].",
    "Deere's operating income was $5.0 billion [r20].",
    # ratios and amounts per share
    "Apple's gross margin was 46.9% [r6].",
    "Apple's gross margin was roughly 47% [r6].",
    "Apple's gross margin was 46.91 percent [r6].",
    "Apple's gross margin was 0.469 [r6].",
    "Apple's gross margin was forty-seven percent [r6].",
    "Apple earned $7.46 per share [r8].",
    "Apple earned about $7.5 per share [r8].",
    "Diluted earnings per share were 7.46 dollars [r8].",
    "Apple's revenue was 67% of Microsoft's total assets [r14].",
    "Apple's revenue was 0.67 times Microsoft's total assets [r14].",
    # changes with a direction
    "Apple's revenue grew 6.4% [r3].",
    "Apple's revenue rose by 6.4% [r3].",
    "Apple's revenue was up 6.4% [r3].",
    "Apple's revenue increased by about 6.4% [r3].",
    "Apple's 6.4% growth came from services [r3].",
    "A 6.4% increase in revenue followed [r3].",
    "Apple's revenue rose by $25.1 billion [r4].",
    "Apple's revenue did not fall 6.4%; it rose [r3].",
    "Apple's gross margin rose 0.7 percentage points [r7].",
    "Apple's gross margin rose 0.70 percentage points [r7].",
    "Apple's gross margin rose by 70 basis points [r7].",
    "Deere's revenue fell 11.7% [r11].",
    "Deere's revenue declined by 12% [r11].",
    "Deere's revenue was down 11.7% [r11].",
    "Deere's revenue changed by -11.7% [r11].",
    "Deere reported a drop of $6.0 billion in revenue [r12].",
    "Deere's 11.7% decline was the largest [r11].",
    "Deere had negative growth of 11.7% [r11].",
    "Deere's revenue fell sharply by 11.7% [r11].",
    "FY2024 revenue was down $25.1 billion from FY2025 [r4].",
    "NVIDIA's revenue rose 114% [r17].",
    "NVIDIA's revenue grew 114.2%, from $60.9 billion [r15] to $130.5 billion [r16, r17].",
    "Going from FY2025 back to FY2024, revenue was 6.0% lower, so it rose 6.0% of the later value [r18].",
    "Apple's revenue, up on the year, was $370.5 billion above Deere's [r19].",
    "Deere's revenue decreased to $45.7 billion [r10], from $51.7 billion [r9].",
    # sentences, lists and citations
    "Apple's revenue was $416.2 billion. [r2] Microsoft had $619.0 billion in assets. [r13]",
    "In FY2025, Apple Inc. had revenue of $416.2 billion vs. $391.0 billion in FY2024 [r1; r2].",
    "Revenue at Apple Inc. In all was $416.2 billion [r2].",
    "1. Revenue was $416.2 billion [r2].\n2. Gross margin was 46.9% [r6].",
    "- FY2024: $391.0 billion [r1]\n- FY2025: $416.2 billion [r2]",
    "In the year ended September 27, 2025, U.S. filers such as Apple had $416.2 billion [r2].",
    "One of the largest companies, Apple, had $416.2 billion in two of its segments [r2].",
    "This was the first year of growth. The filing gives 416,161 million [r2].",
    # passages, by the strict rule
    "Services were $109,158 million and grew 14% [p1].",
    "Two customers were 36% of sales [p1].",
    "Two customers were thirty-six percent of sales [p1].",
    "The H100 sold well after 2019 [p1].",
    "Apple's revenue was $416.2 billion [r2], and services grew 14% [p1].",
]

WRONG = [
    # the reviewer's four
    "Microsoft's total assets were about $1 trillion [r13].",
    "Apple's revenue was $619.0 billion [r2].",
    "Apple opened 7 factories and closed 0 [r8].",
    "Apple's revenue declined 6.4% [r3].",
    # the value of a result that the sentence does not cite
    "Apple's revenue was $391.0 billion in FY2025 [r2].",
    "Apple's gross margin was 6.4% [r6].",
    "Deere's revenue was $130.5 billion [r10].",
    "Apple earned $7.46 per share [r2].",
    "Apple's revenue was $416.2 billion. Microsoft had $619.0 billion in assets [r13].",
    "- Apple: $619.0 billion [r2]\n- Microsoft: $619.0 billion [r13]",
    "Services grew 14% [r2].",
    "Costs were 777 [p1].",
    # wrong scale or unit
    "Apple's revenue was $416.2 million [r2].",
    "Apple's revenue was $416,161 billion [r2].",
    "Apple's revenue was $416.2 [r2].",
    "Apple's revenue was €416.2 billion [r2].",
    "Apple's revenue was EUR 416.2 billion [r2].",
    "Apple's revenue was 416.2% [r2].",
    "Apple earned $7.46 million per share [r8].",
    "Apple's gross margin was $0.47 [r6].",
    "Apple's gross margin was 0.469% [r6].",
    "Services were $109,158 billion [p1].",
    # not real rounding
    "Apple's revenue was about $400 billion [r2].",
    "Apple's revenue was $0.4 trillion [r2].",
    "Apple's revenue was $417 billion [r2].",
    "Apple's revenue was $416.1 billion [r2].",
    "Apple's revenue was nearly $500 billion [r2].",
    "Microsoft had about $600 billion in assets [r13].",
    "Microsoft had $1 trillion in assets [r13].",
    "Deere's change was $0 billion [r12].",
    "Apple's gross margin was about 50% [r6].",
    "Apple's gross margin was 46% [r6].",
    "Apple's gross margin was 46.8% [r6].",
    "Apple's revenue grew 6% [r3].",
    "Apple's revenue grew 7% [r3].",
    "Apple's revenue grew 6.5% [r3].",
    "Apple earned $7 per share [r8].",
    "Apple earned $7.4 per share [r8].",
    "Apple's gross margin rose 0% [r7].",
    "Services were $0.11 trillion [p1].",
    # the opposite direction
    "Apple's revenue fell by 6.4% [r3].",
    "Apple's revenue was down 6.4% [r3].",
    "Apple's revenue decreased by about 6.4% [r3].",
    "Apple's 6.4% decline came from services [r3].",
    "A 6.4% drop in revenue followed [r3].",
    "Apple's revenue fell by $25.1 billion [r4].",
    "Apple's revenue changed by -6.4% [r3].",
    "Apple had revenue that, from FY2024, fell 6.4% in FY2025 [r3].",
    "Apple's gross margin declined 0.7 percentage points [r7].",
    "Deere's revenue rose 11.7% [r11].",
    "Deere's revenue was up 11.7% [r11].",
    "Deere reported growth of 11.7% [r11].",
    "Deere's revenue increased by $6.0 billion [r12].",
    # whole numbers without a unit
    "Apple made 1 acquisition [r14].",
    "Apple made 1 acquisition [r17].",
    "Apple closed 0 stores [r6].",
    "Apple opened 7 stores [r8].",
    "Apple hired 47 people [r6].",
    # numbers in words and in other characters
    "Apple's revenue was five hundred billion dollars [r2].",
    "Apple's revenue was nine hundred billion [r2].",
    "Apple's revenue was half a trillion dollars [r2].",
    "Apple's revenue grew nine percent [r3].",
    "Apple's revenue grew by a hundred million dollars [r4].",
    "Apple's revenue was 9 hundred billion dollars [r2].",
    "Apple earned eight dollars per share [r8].",
    "Apple's gross margin was fifty-five percent [r6].",
    "Apple opened forty-seven stores [r6].",
    "Apple's gross margin was ⑨% [r6].",
    "Apple's gross margin was ¾ [r6].",
    "Apple's gross margin was ⅔ [r6].",
    "Apple's gross margin was ５５% [r6].",
    # nothing stands behind it
    "Apple's revenue was $500 billion [r2].",
    "Apple's revenue was $416.2 billion in 2012 [r2].",
]


def _check(sentence):
    return check_agent_answer(sentence, [], RESULTS, QUESTION, AS_OF)


@pytest.mark.parametrize("sentence", CORRECT)
def test_a_correct_sentence_passes(sentence):
    check = _check(sentence)
    assert check.ok, check.failures


@pytest.mark.parametrize("sentence", WRONG)
def test_a_wrong_sentence_fails_the_number_check(sentence):
    assert {f.kind for f in _check(sentence).failures} == {"number"}


def test_the_table_is_large_enough():
    assert len(set(CORRECT)) >= 60 and len(set(WRONG)) >= 60


@pytest.mark.parametrize(("sentence", "says"), [
    ("Apple's revenue was $619.0 billion [r2].", "is the value of r13, which its sentence does not cite"),
    ("Apple's revenue declined 6.4% [r3].", "wrong direction beside it: r3 is a rise"),
    ("Deere's revenue rose 11.7% [r11].", "wrong direction beside it: r11 is a fall"),
    ("Microsoft had $1 trillion in assets [r13].", "at least two significant digits"),
    ("Services were $109,158 billion [p1].", "states it in million"),
])
def test_the_reason_says_what_to_correct(sentence, says):
    assert says in _check(sentence).feedback()


# ---- clarifying questions ----


@pytest.mark.parametrize("question", [
    "Which year do you mean?", "Do you mean 2024 or 2025?", "Do you mean FY2025 or Q3 FY2025?",
    "Which of the two companies do you mean?", "Do you mean Q3 or Q4?",
    "Do you mean the first or the third quarter?"])
def test_a_clarifying_question_may_name_years_and_periods(question):
    assert check_clarifying_question(question).ok


@pytest.mark.parametrize("question", [
    "Apple's revenue reached $500 billion. Which year do you mean?",
    "Apple's revenue was five hundred billion dollars. Which year?",
    "Apple's revenue was $416.2 billion. Which year?",
    "Do you mean the 14% growth?", "Do you mean the 7 factories?", "Do you mean the H100?",
    "Its margin was ¾. Which year?", "Do you mean 2025 billion?", "Do you mean $2025?",
    "In billions, which figure do you mean?", "Do you mean the figure in [r1]?"])
def test_a_clarifying_question_may_hold_no_other_number(question):
    assert not check_clarifying_question(question).ok
