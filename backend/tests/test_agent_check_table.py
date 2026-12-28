"""The agent's final check on sentences about real tool results: the correct ones must all pass
and the wrong ones must all fail. The values are the real ones (as of 2026-03-01), copied from
the tools; the labels are built by the real `calculate`. No model and no database."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from us_rag.agent.loop import check_agent_answer, check_clarifying_question
from us_rag.agent.tools import calculate
from us_rag.agent.types import FiledTotal, NumberResult, ResultList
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
    ("Apple's revenue was $619.0 billion [r2].", "$619.0 billion is r13, which is Microsoft, not Apple"),
    ("Apple's revenue declined 6.4% [r3].", "wrong direction beside it: r3 is a rise"),
    ("Deere's revenue rose 11.7% [r11].", "wrong direction beside it: r11 is a fall"),
    ("Microsoft had $1 trillion in assets [r13].", "too coarse for r13: write $0.62 trillion, not $1 trillion"),
    ("Apple's revenue grew 6% [r3].", "write 6.4%, not 6%"),
    ("The decline at Deere was $6 billion [r12].", "write $6.0 billion, not $6 billion"),
    ("Apple's gross margin rose 1 percentage point [r7].", "write 0.7 percentage point, not 1 percentage point"),
    ("Apple's revenue was $500 billion [r2].", "matches no result"),
    ("Apple's revenue was $500 billion [r2].", "r2 = 416161000000 USD ($416.16 billion)"),
    ("Apple's revenue declined 6.4% [r2].", "matches r3, but r3 is a rise"),
    ("Services were $109,158 billion [p1].", "states it in million"),
])
def test_the_reason_says_what_to_correct(sentence, says):
    assert says in _check(sentence).feedback()


# ---- answers in the shapes a real model writes, for the questions of golden/multi_step_v0.yaml ----


def _found(*entries, passages=()):
    """Looked-up figures as (ticker, metric, year, value in millions), and calculations as
    (operation, position of the first input, position of the second)."""
    found = ResultList()
    for entry in entries:
        if len(entry) == 3:
            operation, first, second = entry
            number = calculate(operation, found.number(f"r{first}"), found.number(f"r{second}"))
        else:
            ticker, metric, year, value = entry
            number = NumberResult(f"{ticker} {metric} FY{year}", Decimal(value) * 10**6, "USD",
                                  (f"[{ticker}-{year}]",), ticker, metric, f"FY{year}",
                                  date(year, 9, 30))
        found.add_number(number)
    found.add_passages([Passage("p1", f"0000000000-25-{n:06}", 1, "10-K", "Item 7",
                                datetime(2025, 10, 31, tzinfo=timezone.utc), text, (n,), 9)
                        for n, text in enumerate(passages, start=1)])
    return found


NVIDIA = _found(("NVDA", "revenue", 2024, 60922), ("NVDA", "revenue", 2025, 130497),
                ("percent_change", 1, 2))
MARGIN = _found(("AAPL", "gross_profit", 2024, 180683), ("AAPL", "revenue", 2024, 391035),
                ("AAPL", "gross_profit", 2025, 195201), ("AAPL", "revenue", 2025, 416161),
                ("ratio", 1, 2), ("ratio", 3, 4), ("difference", 5, 6))
MARGIN_BACK = _found(("AAPL", "gross_profit", 2024, 180683), ("AAPL", "revenue", 2024, 391035),
                     ("AAPL", "gross_profit", 2025, 195201), ("AAPL", "revenue", 2025, 416161),
                     ("ratio", 1, 2), ("ratio", 3, 4), ("difference", 6, 5))
RETAIL = _found(("WMT", "revenue", 2025, 680985), ("COST", "revenue", 2025, 275235),
                ("difference", 2, 1))
CASH = _found(("MSFT", "operating_cash_flow", 2025, 136162), ("MSFT", "capex", 2025, 64551),
              ("difference", 2, 1))
SHARES = _found(("AAPL", "operating_income", 2025, 133050), ("AAPL", "revenue", 2025, 416161),
                ("MSFT", "operating_income", 2025, 128528), ("MSFT", "revenue", 2025, 281724),
                ("ratio", 1, 2), ("ratio", 3, 4))
DEERE = _found(("DE", "revenue", 2024, 51716), ("DE", "revenue", 2025, 45684),
               ("percent_change", 1, 2), passages=[
    "Net sales decreased in 2025 primarily due to lower sales volumes driven by declining market conditions."])
EXXON = _found(("XOM", "net_income", 2024, 33680), ("XOM", "net_income", 2025, 28844),
               ("percent_change", 1, 2))
COSTCO = _found(("COST", "net_income", 2024, 7367), ("COST", "net_income", 2025, 8099),
                ("percent_change", 1, 2))
JOHNSON = _found(("JNJ", "revenue", 2024, 88821), ("JNJ", "revenue", 2025, 94193),
                 ("growth_rate", 1, 2))
REASONS = _found(passages=[
    "The increases in net sales were primarily due to increases in comparable sales of 4.8% and 5.5% "
    "for fiscal 2025 and 2024, respectively.",
    "(in millions) Net sales increased 8% to $269,912, driven by an increase in comparable sales and "
    "sales at new warehouses",
    "The decrease was primarily due to unfavorable manufacturing costs of $2.148 billion and "
    "unfavorable price realization of $817 million"])
KEPT = _found(("MSFT", "net_income", 2024, 88136), ("MSFT", "revenue", 2024, 245122),
              ("MSFT", "net_income", 2025, 101832), ("MSFT", "revenue", 2025, 281724),
              ("ratio", 1, 2), ("ratio", 3, 4))

REAL_SHAPES = [
    # the two answers that were wrongly refused in the first run with a real model
    (NVIDIA, "NVIDIA's revenue grew by 114.2% in fiscal 2025, from $60.92 billion in fiscal 2024 to $130.50 billion in fiscal 2025 [r3]."),
    (NVIDIA, "NVIDIA's revenue grew by 114.2% in fiscal 2025, from $60.92 billion in fiscal 2024 [r1] to $130.50 billion in fiscal 2025 [r2]."),
    (NVIDIA, "NVIDIA's revenue grew from $60.92 billion in fiscal 2024 to $130.50 billion in fiscal 2025, a 114.2% increase [r3]."),
    (NVIDIA, "In fiscal 2025, NVIDIA's revenue was $130.50 billion [r2]. This represents an increase of 114.2% from fiscal 2024 [r3]."),
    (NVIDIA, "NVIDIA's revenue rose from $60.92 billion to $130.50 billion [r1, r2]. This is an increase of 114.2%."),
    (NVIDIA, "NVIDIA's revenue was $130.50 billion in fiscal 2025. That compares with $60.92 billion a year earlier [r1, r2]."),
    (NVIDIA, "Over the 2 years, NVIDIA's revenue grew by 114.2% [r3]."),
    (MARGIN, "Apple's gross margin was 46.9% in fiscal 2025, compared with 46.2% in fiscal 2024 [r5, r6]."),
    (MARGIN, "Apple's gross margin increased from 46.2% in fiscal 2024 to 46.9% in fiscal 2025, an increase of 0.7 percentage points [r7]."),
    (MARGIN, "Gross margin improved to 46.9% from 46.2%, an increase of 0.7 points [r7]."),
    (MARGIN, "Apple's gross margin was 46.9%: gross profit of $195.20 billion on revenue of $416.16 billion [r6]."),
    (MARGIN, "Apple's gross margin rose by 0.70 percentage points, from 46.2% [r5] to 46.9% [r6]."),
    (RETAIL, "Walmart reported $405.75 billion more revenue than Costco in fiscal 2025 [r3]."),
    (RETAIL, "Walmart reported $680.99 billion [r1] and Costco reported $275.24 billion [r2], a difference of $405.75 billion."),
    (RETAIL, "Walmart's revenue of $680.99 billion exceeded Costco's $275.24 billion by $405.75 billion [r3]."),
    (CASH, "Microsoft had $71.61 billion of operating cash flow left after capital expenditure in fiscal 2025 [r3]."),
    (CASH, "Microsoft generated $136.16 billion in operating cash flow and spent $64.55 billion on capital expenditure, leaving $71.61 billion [r1, r2]."),
    (CASH, "Operating cash flow was $136.16 billion [r1]. After capital expenditure of $64.55 billion [r2], $71.61 billion was left [r3]."),
    (SHARES, "Microsoft kept a larger share: 45.6% of its revenue [r6], against 32.0% for Apple [r5]."),
    (SHARES, "Microsoft kept a larger share of its revenue as operating income (45.6%) than Apple (32.0%) in fiscal 2025 [r5, r6]."),
    (SHARES, "Of the 2 companies, Microsoft kept the larger share, 45.6% [r6]."),
    (SHARES, "Apple's operating income of $133.05 billion was 32.0% of its revenue of $416.16 billion [r1, r2]."),
    (SHARES, "Operating income made up 45.6% of Microsoft's revenue [r6]."),
    (DEERE, "Deere's revenue decreased by 11.7% in fiscal 2025 [r3]. Management said net sales decreased primarily due to lower sales volumes [p1]."),
    (DEERE, "Deere's revenue changed by -11.7%, from $51.72 billion to $45.68 billion [r3], due to lower sales volumes [p1]."),
    (DEERE, "Deere's revenue fell 11.7% to $45.68 billion in fiscal 2025, which management attributed to declining market conditions [r3, p1]."),
    (EXXON, "ExxonMobil's net income decreased by 14.4% from $33.68 billion in fiscal 2024 to $28.84 billion in fiscal 2025 [r3]."),
    (EXXON, "ExxonMobil's net income changed by -14.36% from fiscal 2024 to fiscal 2025 [r1][r2]."),
    (COSTCO, "Costco's net income grew by 9.9% in fiscal 2025, from $7.37 billion to $8.10 billion [r3]."),
    (COSTCO, "Costco's net income grew 9.9% to $8,099 million [r1, r2]."),
    (JOHNSON, "Johnson & Johnson's revenue grew by 6.0% in fiscal 2025, reaching $94.19 billion [r3]."),
    (REASONS, "Walmart's comparable sales increased 4.8% [p1]. Costco's net sales increased 8% to $269,912 million, driven by comparable sales and new warehouses [p2]."),
    (REASONS, "Operating profit fell because of unfavorable manufacturing costs of $2.148 billion and unfavorable price realization of $817 million [p3]."),
    (KEPT, "Microsoft kept 36.1% of its revenue as net income in fiscal 2025, compared with 36.0% in fiscal 2024 [r5, r6]."),
    (KEPT, "Microsoft's net income was $101.83 billion on revenue of $281.72 billion, or 36.1% [r6]."),
]

BACKWARDS = _found(("AAPL", "revenue", 2024, 391035), ("AAPL", "revenue", 2025, 416161),
                   ("percent_change", 2, 1), ("ratio", 2, 1), ("ratio", 1, 1))

ABUSE = [
    # an input of a calculation that is not cited, beside a result it has nothing to do with
    (SHARES, "Apple's revenue was $281.72 billion [r2]."),
    (SHARES, "Apple's revenue was $281.72 billion [r5]."),
    (RETAIL, "Costco's revenue was $680.99 billion [r2]."),
    # a calculation with only one input cited
    (NVIDIA, "NVIDIA's revenue grew by 114.2% [r2]."),
    (NVIDIA, "NVIDIA's revenue grew by 114.2% [r1]."),
    (SHARES, "Microsoft kept 45.6% of its revenue [r3]."),
    (SHARES, "Apple kept 45.6% of its revenue [r1, r2]."),
    (SHARES, "Apple kept 45.6% of its revenue [r2, r3]."),
    # chains: down is allowed, sideways is not
    (MARGIN, "Apple's gross margin rose by 0.70 percentage points [r5]."),
    (MARGIN, "Apple's gross margin rose by 0.70 percentage points [r1, r2, r3]."),
    (MARGIN, "Apple's gross margin was 46.9% [r5]."),
    (MARGIN, "Apple's gross profit was $195.20 billion [r5]."),
    # the direction rule also holds for results that are reached
    (NVIDIA, "NVIDIA's revenue fell by 114.2% [r1, r2]."),
    (EXXON, "ExxonMobil's net income grew by 14.4% [r1, r2]."),
    # a calculation back in time, a ratio read as growth, and a figure divided by itself
    (BACKWARDS, "Apple's revenue grew 6.0% [r1, r2]."),
    (BACKWARDS, "Apple's revenue grew 106.4% [r1, r2]."),
    (BACKWARDS, "Apple's revenue grew by 106.4% [r4]."),
    (BACKWARDS, "Apple met 100% of its target [r1]."),
    # a neighbouring sentence's citation: not for another company, a line of its own, or two away
    (SHARES, "Microsoft's revenue was $281.72 billion [r4]. Apple's revenue was $281.72 billion."),
    (SHARES, "Apple's revenue was $281.72 billion. Microsoft's revenue was $281.72 billion [r4]."),
    (SHARES, "Microsoft's revenue was $281.72 billion [r4].\nIt was $281.72 billion."),
    (NVIDIA, "NVIDIA's revenue was $130.50 billion [r2]. It rose. It was $130.50 billion."),
    (NVIDIA, "NVIDIA's revenue was $130.50 billion [r2]. It was $60.92 billion in fiscal 2024."),
    # counts that are not the periods or companies looked up
    (NVIDIA, "Over the 7 years, NVIDIA's revenue grew by 114.2% [r3]."),
    (NVIDIA, "NVIDIA opened 2 factories and grew by 114.2% [r3]."),
    (SHARES, "Of the 5 companies, Microsoft kept the larger share, 45.6% [r6]."),
    # "points" is only for a difference of two ratios
    (MARGIN, "Apple's gross margin rose 0.47 points [r6]."),
    (MARGIN, "Apple's gross margin rose 46.9 points [r6]."),
    (MARGIN, "Apple's gross margin fell 0.7 points [r7]."),
    (MARGIN_BACK, "Apple's gross margin fell by 0.7 percentage points [r7]."),
    (MARGIN_BACK, "Apple's gross margin fell by 0.7 percentage points [r5, r6]."),
]


def _judge(results, answer):
    return check_agent_answer(answer, [], results, QUESTION, AS_OF)


@pytest.mark.parametrize(("results", "answer"), REAL_SHAPES, ids=[a[:60] for _, a in REAL_SHAPES])
def test_a_correct_answer_in_a_real_models_words_passes(results, answer):
    check = _judge(results, answer)
    assert check.ok, check.failures


@pytest.mark.parametrize(("results", "answer"), ABUSE, ids=[a[:60] for _, a in ABUSE])
def test_the_provenance_and_neighbour_rules_cannot_be_abused(results, answer):
    assert {f.kind for f in _judge(results, answer).failures} == {"number"}


def test_the_feedback_adds_a_citation_and_never_replaces_one():
    text = _judge(NVIDIA, "NVIDIA's revenue grew by 114.2%, from $60.92 billion to $130.50 billion [r1].").feedback()
    for figure, result_id in (("114.2%", "r3"), ("$130.50 billion", "r2")):
        (line,) = [part for part in text.splitlines() if part.startswith(f"- {figure}")]
        assert f"add [{result_id}] in that sentence and keep the IDs already there" in line
    assert "$60.92" not in text


# ---- company, period and metric: what a figure is said to be about (agent/subjects.py) ----


def _about(*entries, passages=()):
    """Like _found, with full periods, real period ends and the other names of the same line."""
    ends = {("AAPL", 2024): "2024-09-28", ("AAPL", 2025): "2025-09-27", ("WMT", 2024): "2024-01-31",
            ("WMT", 2025): "2025-01-31", ("NVDA", 2024): "2024-01-28", ("NVDA", 2025): "2025-01-26",
            ("NVDA", 2023): "2023-01-29"}
    found = ResultList()
    for entry in entries:
        if len(entry) == 3:
            operation, first, second = entry
            found.add_number(calculate(operation, found.number(f"r{first}"), found.number(f"r{second}")))
            continue
        ticker, metric, period, value = entry
        year = int(period[-4:])
        end = date.fromisoformat(ends.get((ticker, year), f"{year}-06-30"))
        if period.startswith("Q3"):
            end = date(year, 6, 28)
        names = {"revenue", "net_sales", "sales"} if ticker == "AAPL" else (
            {"net_sales", "sales"} if metric != "revenue" else set())
        found.add_number(NumberResult(
            f"{ticker} {metric} {period}", Decimal(value) * 10**6, "USD", (f"[{ticker}-{period}]",),
            ticker, metric, period, end,
            also_called=tuple(sorted(names - {metric})) if metric in ("revenue", "net_sales") else ()))
    found.add_passages([Passage(f"p{n}", f"0000000000-25-{n:06}", 1, "10-K", "Item 7",
                                datetime(2025, 10, 31, tzinfo=timezone.utc), text, (n,), 9)
                        for n, text in enumerate(passages, start=1)])
    return found


TWO = _about(("AAPL", "revenue", "FY2024", 391035), ("AAPL", "revenue", "FY2025", 416161),   # r1 r2
             ("MSFT", "revenue", "FY2024", 245122), ("MSFT", "revenue", "FY2025", 281724),   # r3 r4
             ("percent_change", 1, 2), ("percent_change", 3, 4), ("difference", 4, 2),       # r5 6.4% r6 14.9% r7
             ("AAPL", "net_income", "FY2025", 112010), ("AAPL", "operating_income", "FY2025", 133050),  # r8 r9
             ("ratio", 9, 2), ("AAPL", "revenue", "Q3 FY2025", 94036),                       # r10 32.0% r11
             passages=["The Vision Pro launch in 2024 helped wearables. Demand was strong."])
LINES = _about(("WMT", "net_sales", "FY2024", 642637), ("WMT", "net_sales", "FY2025", 674538),  # r1 r2
               ("WMT", "revenue", "FY2024", 648125), ("WMT", "revenue", "FY2025", 680985),      # r3 r4
               ("percent_change", 1, 2), ("percent_change", 3, 4), ("difference", 2, 4),        # r5 4.96% r6 5.07% r7
               ("WMT", "operating_income", "FY2025", 29348), ("ratio", 8, 4))                   # r8 r9 4.3%
THREE = _about(("NVDA", "revenue", "FY2023", 26974), ("NVDA", "revenue", "FY2024", 60922),
               ("NVDA", "revenue", "FY2025", 130497), ("percent_change", 1, 3), ("percent_change", 2, 3))
BALANCE = _about(("MSFT", "total_assets", "FY2025", 619003), ("MSFT", "total_assets", "FY2024", 512163),
                 ("AAPL", "total_assets", "FY2025", 359241), ("AAPL", "capital_expenditure", "FY2025", 12715),
                 ("AAPL", "operating_cash_flow", "FY2025", 111482), ("difference", 4, 5),
                 ("percent_change", 2, 1))

RIGHT_SUBJECT = [
    # one company, the year in every place a model puts it
    (TWO, "Apple's revenue was $391.0 billion in fiscal 2024 [r1]."),
    (TWO, "In fiscal 2024, Apple's revenue was $391.0 billion [r1]."),
    (TWO, "Apple's fiscal 2024 revenue was $391.0 billion [r1]."),
    (TWO, "Apple reported revenue of $391.0 billion for FY2024 [r1]."),
    (TWO, "In FY24, Apple's revenue was $391.0 billion [r1]."),
    (TWO, "For the year ended September 28, 2024, Apple's revenue was $391.0 billion [r1]."),
    (TWO, "Apple's revenue was $94.0 billion in the third quarter of fiscal 2025 [r11]."),
    (TWO, "In Q3 FY2025, Apple's revenue was $94.0 billion [r11]."),
    (TWO, "In fiscal 2025, Apple's third-quarter revenue was $94.0 billion [r11]."),
    (TWO, "Apple's revenue in 2025 was $416.2 billion [r2]."),
    # two years in one sentence
    (TWO, "Apple's revenue rose from $391.0 billion in fiscal 2024 to $416.2 billion in fiscal 2025 [r1, r2]."),
    (TWO, "From fiscal 2024 to fiscal 2025, Apple's revenue grew by 6.4% [r5]."),
    (TWO, "Apple's revenue grew 6.4% year over year in fiscal 2025, to $416.2 billion [r5]."),
    (TWO, "Apple's revenue was $416.2 billion in fiscal 2025, up 6.4% from $391.0 billion a year earlier [r5]."),
    (TWO, "Apple's fiscal 2025 revenue of $416.2 billion was 6.4% higher than in fiscal 2024 [r5]."),
    (TWO, "In fiscal 2025 Apple's revenue rose to $416.2 billion from $391.0 billion the prior year [r1, r2]."),
    (TWO, "Compared with fiscal 2024, Apple's revenue rose 6.4% [r5]."),
    (TWO, "Compared with fiscal 2024, Apple's revenue of $416.2 billion was higher [r2]."),
    (TWO, "Apple's revenue in fiscal 2024 and fiscal 2025 was $391.0 billion and $416.2 billion, respectively [r1, r2]."),
    (TWO, "Apple's revenue for fiscal 2025 compared with fiscal 2024: $416.2 billion against $391.0 billion [r1, r2]."),
    (THREE, "NVIDIA's revenue rose from $26.97 billion in fiscal 2023 to $60.92 billion in fiscal 2024 and $130.50 billion in fiscal 2025 [r1, r2, r3]."),
    (THREE, "From fiscal 2023 to fiscal 2025, NVIDIA's revenue grew 383.8% [r4]."),
    (THREE, "- FY2023: $26.97 billion [r1]\n- FY2024: $60.92 billion [r2]\n- FY2025: $130.50 billion [r3]"),
    # a year that is only context
    (TWO, "After the launch of 2024, Apple's revenue reached $416.2 billion [r2, p1]."),
    (TWO, "Since fiscal 2024, Apple's revenue has grown to $416.2 billion [r2]."),
    # two companies in one sentence
    (TWO, "In fiscal 2025, Apple's revenue was $416.2 billion [r2], while Microsoft's was $281.7 billion [r4]."),
    (TWO, "Apple had $416.2 billion of revenue and Microsoft had $281.7 billion in fiscal 2025 [r2, r4]."),
    (TWO, "Apple and Microsoft had revenue of $416.2 billion and $281.7 billion in fiscal 2025 [r2, r4]."),
    (TWO, "Revenue was $416.2 billion for Apple and $281.7 billion for Microsoft [r2, r4]."),
    (TWO, "Microsoft's revenue grew faster than Apple's: 14.9% against 6.4% in fiscal 2025 [r5, r6]."),
    (TWO, "Apple's revenue was $134.4 billion higher than Microsoft's in fiscal 2025 [r7]."),
    (TWO, "Apple (AAPL) reported $416.2 billion, more than Microsoft (MSFT) with $281.7 billion [r2, r4]."),
    (TWO, "Unlike Microsoft, it had revenue of $416.2 billion [r2]."),
    # metrics
    (TWO, "Apple's net sales were $416.2 billion in fiscal 2025 [r2]."),
    (TWO, "Apple earned $112.0 billion on revenue of $416.2 billion [r8, r2]."),
    (TWO, "Apple's net income was $112.0 billion and its operating income was $133.1 billion [r8, r9]."),
    (TWO, "Apple's operating margin was 32.0% in fiscal 2025 [r10]."),
    (TWO, "Apple kept 32.0% of its revenue as operating income in fiscal 2025 [r10]."),
    (LINES, "Walmart's net sales were $674.5 billion in fiscal 2025, and its total revenue was $681.0 billion [r2, r4]."),
    (LINES, "Walmart's sales were $674.5 billion in fiscal 2025 [r2]."),
    (LINES, "Walmart's total revenue exceeded its net sales by $6.4 billion in fiscal 2025 [r7]."),
    (LINES, "Walmart's net sales grew 4.96% and its revenue 5.07% in fiscal 2025 [r5, r6]."),
    (LINES, "Walmart's operating income was 4.3% of revenue in fiscal 2025 [r9]."),
    (LINES, "It was $681.0 billion [r4]."),
    # written after the rule was built, to try it on
    (TWO, "Apple's total net sales came to $416.2 billion in fiscal 2025, an increase of 6.4% over fiscal 2024 [r2, r5]."),
    (TWO, "In fiscal 2025, Microsoft grew its revenue by 14.9% to $281.7 billion, while Apple grew by 6.4% to $416.2 billion [r5, r6]."),
    (TWO, "Microsoft (14.9%) grew faster than Apple (6.4%) in fiscal 2025 [r5, r6]."),
    (TWO, "Of the two companies, Microsoft grew faster in fiscal 2025, with 14.9% revenue growth compared to 6.4% for Apple [r5, r6]."),
    (TWO, "Microsoft's revenue growth of 14.9% in fiscal 2025 outpaced Apple's 6.4% [r5, r6]."),
    (TWO, "Revenue in fiscal 2025: Apple $416.2 billion [r2], Microsoft $281.7 billion [r4]."),
    (TWO, "| Apple | $391.0 billion | $416.2 billion | [r1, r2]"),
    (TWO, "Apple's revenue was $416.2 billion in FY2025 vs. $391.0 billion in FY2024, a 6.4% increase [r1, r2]."),
    (TWO, "Apple's revenue went up 6.4% between fiscal 2024 and fiscal 2025 [r5]."),
    (TWO, "Between fiscal 2024 and 2025, Apple's revenue rose from $391.0 billion to $416.2 billion [r1, r2]."),
    (TWO, "Apple's revenue for fiscal years 2024 and 2025 was $391.0 billion and $416.2 billion [r1, r2]."),
    (TWO, "Apple's revenue of $416.2 billion in fiscal 2025 exceeded Microsoft's revenue of $281.7 billion by $134.4 billion [r7]."),
    (TWO, "Apple's revenue rose 6.4% in fiscal 2025, compared to a 14.9% rise at Microsoft [r5, r6]."),
    (TWO, "Apple's revenue in fiscal 2025 was larger than Microsoft's by $134.4 billion [r7]."),
    (TWO, "Revenue rose 6.4% while net income was $112.0 billion in fiscal 2025 [r5, r8]."),
    (TWO, "Apple converted 32.0% of its revenue into operating income in fiscal 2025 [r10]."),
    (TWO, "Apple's operating income represented 32.0% of net sales in fiscal 2025 [r10]."),
    (TWO, "Apple's fiscal 2025 operating income was $133.1 billion on net sales of $416.2 billion, a margin of 32.0% [r10]."),
    (TWO, "Apple's revenue for the third quarter (Q3 FY2025) was $94.0 billion [r11]."),
    (TWO, "Apple's revenue was $416.2 billion in fiscal 2025, of which $94.0 billion came in the third quarter [r2, r11]."),
    (TWO, "In fiscal 2025, which ended September 27, 2025, Apple's revenue was $416.2 billion [r2]."),
    (TWO, "Apple's revenue for the fiscal year ended September 27, 2025 was $416.2 billion, up from $391.0 billion for the fiscal year ended September 28, 2024 [r1, r2]."),
    (THREE, "NVIDIA's revenue more than doubled in fiscal 2025, rising 114.2% to $130.50 billion [r5, r3]."),
    (THREE, "Over the two years from fiscal 2023 to fiscal 2025, NVIDIA's revenue grew by 383.8%, from $26.97 billion to $130.50 billion [r4]."),
    (BALANCE, "As of June 30, 2025, Microsoft had total assets of $619.0 billion [r1]."),
    (BALANCE, "Microsoft's total assets were $619.0 billion at the end of fiscal 2025, up 20.9% from $512.2 billion at the end of fiscal 2024 [r7]."),
    (BALANCE, "Apple's operating cash flow was $98.8 billion higher than its capital expenditures in fiscal 2025 [r6]."),
    (BALANCE, "Apple's free cash flow, operating cash flow of $111.5 billion less capital expenditure of $12.7 billion, was $98.8 billion in fiscal 2025 [r6]."),
    (LINES, "Walmart's net sales grew 4.96% in fiscal 2025, from $642.6 billion to $674.5 billion [r5]."),
    (LINES, "Walmart's revenue (net sales plus membership income) was $681.0 billion in fiscal 2025 [r4]."),
    (LINES, "The $6.4 billion gap between Walmart's revenue and net sales is membership and other income [r7]."),
    (LINES, "In fiscal 2025, net sales accounted for $674.5 billion of Walmart's $681.0 billion total revenue [r2, r4]."),
    (NVIDIA, "NVIDIA's revenue growth in fiscal 2025 was 114.2% [r3]."),
    (NVIDIA, "NVIDIA's revenue rose to $130.50 billion in fiscal 2025 from $60.92 billion in fiscal 2024, which is growth of 114.2% [r3]."),
    (NVIDIA, "NVIDIA's revenue of $130.50 billion in fiscal 2025 was up from $60.92 billion in the prior fiscal year [r1, r2]."),
    (NVIDIA, "NVIDIA's revenue, which was $60.92 billion in fiscal 2024, reached $130.50 billion in fiscal 2025 [r1, r2]."),
    (RETAIL, "Costco's revenue in fiscal 2025 was $275.24 billion, $405.75 billion less than Walmart's $680.99 billion [r3]."),
    (SHARES, "Apple's operating margin was 32.0% in fiscal 2025, compared with Microsoft's 45.6% [r5, r6]."),
    (SHARES, "In fiscal 2025 Microsoft generated $128.53 billion of operating income from $281.72 billion of revenue [r3, r4]."),
    (MARGIN, "Apple's gross margin in fiscal 2025 (46.9%) was higher than in fiscal 2024 (46.2%) [r5, r6]."),
    (MARGIN, "Compared with 46.2% in fiscal 2024, Apple's gross margin was 46.9% in fiscal 2025 [r5, r6]."),
    (MARGIN, "Gross profit rose to 46.9% of revenue in fiscal 2025 [r6]."),
    (EXXON, "ExxonMobil earned $28.84 billion in fiscal 2025, down 14.4% from the previous year [r3]."),
    (KEPT, "Microsoft's net margin was 36.1% in fiscal 2025 versus 36.0% in fiscal 2024 [r5, r6]."),
]

WRONG_SUBJECT = [
    # another year
    (TWO, "Apple's revenue was $391.0 billion in fiscal 2025 [r1].", "$391.0 billion is r1, which is fiscal 2024, not fiscal 2025"),
    (TWO, "In fiscal 2025, Apple's revenue was $391.0 billion [r1].", "fiscal 2024, not fiscal 2025"),
    (TWO, "Apple's fiscal 2025 revenue was $391.0 billion [r1].", "fiscal 2024, not fiscal 2025"),
    (TWO, "Apple's FY24 revenue was $416.2 billion [r2].", "fiscal 2025, not fiscal 2024"),
    (TWO, "Apple's revenue in 2024 was $416.2 billion [r2].", "fiscal 2025, not 2024"),
    (TWO, "Apple's revenue in 2024 was $416.2 billion [r2, p1].", "fiscal 2025, not 2024"),
    (TWO, "For the year ended September 28, 2024, Apple's revenue was $416.2 billion [r2].", "fiscal 2025, not the period ended 2024-09-28"),
    (TWO, "Apple's revenue rose from $416.2 billion in fiscal 2024 to $391.0 billion in fiscal 2025 [r1, r2].", "$416.2 billion is r2, which is fiscal 2025, not fiscal 2024"),
    (TWO, "- FY2024: $416.2 billion [r2]\n- FY2025: $391.0 billion [r1]", "$416.2 billion is r2, which is fiscal 2025, not fiscal 2024"),
    (TWO, "In fiscal 2025 Apple's revenue was $391.0 billion, against $416.2 billion a year earlier [r1, r2].", "$416.2 billion is r2, which is fiscal 2025, not the year before fiscal 2025"),
    (TWO, "Apple's revenue grew 6.4% in fiscal 2024 [r5].", "from fiscal 2024 to fiscal 2025, not fiscal 2024"),
    (TWO, "Apple's revenue grew 6.4% from fiscal 2023 to fiscal 2024 [r5].", "from fiscal 2024 to fiscal 2025, not fiscal 2023 and fiscal 2024"),
    (THREE, "NVIDIA's revenue grew 114.2% from fiscal 2023 to fiscal 2025 [r5].", "from fiscal 2024 to fiscal 2025, not fiscal 2023 and fiscal 2025"),
    (THREE, "NVIDIA's revenue grew 383.8% year over year in fiscal 2025 [r4].", "not a change over one year"),
    (THREE, "NVIDIA's revenue grew 383.8% in fiscal 2025 from fiscal 2024 [r4].", "not fiscal 2024"),
    (THREE, "NVIDIA's revenue was $26.97 billion in fiscal 2024 [r1].", "fiscal 2023, not fiscal 2024"),
    # a quarter for a year, and the other way round
    (TWO, "Apple's revenue was $94.0 billion in fiscal 2025 [r11].", "Q3 of fiscal 2025, not fiscal 2025"),
    (TWO, "Apple's revenue was $416.2 billion in the third quarter of fiscal 2025 [r2].", "fiscal 2025, not Q3 of fiscal 2025"),
    (TWO, "In Q3 FY2025, Apple's revenue was $416.2 billion [r2].", "fiscal 2025, not Q3 of fiscal 2025"),
    (TWO, "In Q2 FY2025, Apple's revenue was $94.0 billion [r11].", "Q3 of fiscal 2025, not Q2 of fiscal 2025"),
    # another company
    (TWO, "Apple's revenue was $281.7 billion in fiscal 2025 [r4].", "$281.7 billion is r4, which is Microsoft, not Apple"),
    (TWO, "Microsoft had revenue of $416.2 billion in fiscal 2025 [r2].", "Apple, not Microsoft"),
    (TWO, "MSFT revenue was $416.2 billion [r2].", "Apple, not Microsoft"),
    (TWO, "Deere's revenue was $416.2 billion [r2].", "Apple, not Deere"),
    (TWO, "Apple's revenue was $281.7 billion and Microsoft's was $416.2 billion [r2, r4].", "$281.7 billion is r4, which is Microsoft, not Apple"),
    (TWO, "Revenue was $281.7 billion for Apple and $416.2 billion for Microsoft [r2, r4].", "$416.2 billion is r2, which is Apple, not Microsoft"),
    (TWO, "Apple ($281.7 billion) sold more than Microsoft ($416.2 billion) [r2, r4].", "$281.7 billion is r4, which is Microsoft, not Apple"),
    (TWO, "Microsoft's revenue grew 6.4% in fiscal 2025 [r5].", "Apple, not Microsoft"),
    (TWO, "Apple's revenue was $134.4 billion [r7].", "Microsoft and Apple, not only Apple"),
    (TWO, "Deere's revenue was $134.4 billion higher than Microsoft's [r7].", "Microsoft and Apple, not Deere"),
    # another metric
    (LINES, "Walmart's revenue was $674.5 billion in fiscal 2025 [r2].", "$674.5 billion is r2, which is net sales, not revenue"),
    (LINES, "Walmart's net sales were $681.0 billion in fiscal 2025 [r4].", "revenue, not net sales"),
    (LINES, "Walmart's sales were $681.0 billion in fiscal 2025 [r4].", "revenue, not sales"),
    (LINES, "Walmart reported $681.0 billion in net sales [r4].", "revenue, not net sales"),
    (LINES, "Walmart's revenue was $674.5 billion and its net sales were $681.0 billion [r2, r4].", "$674.5 billion is r2, which is net sales, not revenue"),
    (LINES, "Walmart's net sales grew 5.07% in fiscal 2025 [r6].", "revenue, not net sales"),
    (LINES, "Walmart's operating income was 4.3% of net sales in fiscal 2025 [r9].", "operating income and revenue, not net sales"),
    (TWO, "Apple's net income was $133.1 billion [r9].", "operating income, not net income"),
    (TWO, "Apple's net income grew 6.4% in fiscal 2025 [r5].", "revenue, not net income"),
    (TWO, "Apple's gross profit was $416.2 billion [r2].", "revenue, not gross profit"),
    (TWO, "Apple's net income was 32.0% of its revenue [r10].", "operating income and revenue, not net income"),
    # written after the rule was built, to try it on
    (TWO, "Apple's revenue was $416.2 billion in fiscal 2024 and $391.0 billion in fiscal 2025 [r1, r2].", ""),
    (TWO, "Apple grew by 14.9% and Microsoft grew by 6.4% [r5, r6].", ""),
    (TWO, "Microsoft (6.4%) grew slower than Apple (14.9%) in fiscal 2025 [r5, r6].", ""),
    (TWO, "Microsoft's revenue growth of 6.4% trailed Apple's 14.9% [r5, r6].", ""),
    (TWO, "Revenue in fiscal 2025: Apple $281.7 billion, Microsoft $416.2 billion [r2, r4].", ""),
    (TWO, "In the second quarter of fiscal 2025, Apple's revenue was $94.0 billion [r11].", ""),
    (BALANCE, "As of June 30, 2024, Microsoft had total assets of $619.0 billion [r1].", ""),
    (BALANCE, "Apple's total assets were $619.0 billion [r1].", ""),
    (LINES, "In fiscal 2025, Walmart generated net sales of $681.0 billion [r4].", ""),
    (LINES, "Walmart's fiscal 2025 total revenue came in at $674.5 billion [r2].", ""),
    (LINES, "Walmart's net sales rose 4.96% to $680.99 billion [r5, r4].", ""),
    (SHARES, "Apple's operating margin was 45.6%, Microsoft's 32.0% [r5, r6].", ""),
    (MARGIN, "Apple's gross margin fell from 46.9% in fiscal 2024 to 46.2% in fiscal 2025 [r5, r6].", ""),
]


@pytest.mark.parametrize(("results", "answer"), RIGHT_SUBJECT, ids=[a[:70] for _, a in RIGHT_SUBJECT])
def test_a_figure_about_what_the_sentence_names_passes(results, answer):
    check = _judge(results, answer)
    assert check.ok, check.failures


@pytest.mark.parametrize(("results", "answer", "says"), WRONG_SUBJECT, ids=[w[1][:70] for w in WRONG_SUBJECT])
def test_a_figure_about_something_else_fails_and_the_reason_says_what(results, answer, says):
    check = _judge(results, answer)
    assert {f.kind for f in check.failures} == {"number"}
    assert says in check.feedback()


# ---- a cash-flow quarter calculated from two filed totals (ADR-0026), which may be quoted too ----


def _quarters(*names):
    """Apple's operating cash flow in fiscal 2025, as lookup_metric returns it: the totals of each
    quarter become results before it."""
    ends = {"Q1": "2024-12-28", "Q2": "2025-03-29", "Q3": "2025-06-28", "FY": "2025-09-27"}
    metric, found = "operating_cash_flow", ResultList()

    def total(end, period, label, millions):
        return FiledTotal(f"AAPL {metric} {label}", Decimal(millions) * 10**6, period,
                          date.fromisoformat(ends[end]), f"[{end}-FILING]")

    first = total("Q1", "Q1 FY2025", "Q1 FY2025", 29_935)
    half = total("Q2", "6M FY2025", "first 6 months of FY2025", 53_887)
    nine = total("Q3", "9M FY2025", "first 9 months of FY2025", 81_754)
    year = total("FY", "FY2025", "FY2025", 111_482)
    for name in names:
        whole, part = {"Q2": (half, first), "Q3": (nine, half), "Q4": (year, nine)}[name]
        found.add_number(NumberResult(
            f"AAPL {metric} {name} FY2025", whole.value - part.value, "USD",
            (whole.citation, part.citation), "AAPL", metric, f"{name} FY2025", whole.period_end,
            totals=(whole, part)))
    return found


Q2 = _quarters("Q2")                  # r1 six months 53,887 · r2 Q1 29,935 · r3 Q2 23,952
Q4 = _quarters("Q4")                  # r1 year 111,482 · r2 nine months 81,754 · r3 Q4 29,728
Q2_Q3 = _quarters("Q2", "Q3")         # r4 nine months · r5 Q3 27,867, made from r4 and r1

RIGHT_TOTALS = [
    (Q2, "Apple's operating cash flow was $23.95 billion in Q2 of fiscal 2025 [r3]."),
    (Q2, "Apple's operating cash flow was $53.9 billion for the first six months of fiscal 2025 [r3]."),
    (Q2, "Apple's operating cash flow was $23.95 billion in Q2 of fiscal 2025, calculated as $53.9 billion for the first six months minus $29.9 billion for the first quarter [r3]."),
    (Q2, "In the first 6 months of fiscal 2025, Apple's operating cash flow was $53.9 billion [r1]."),
    (Q2, "For the six months ended March 29, 2025, Apple's operating cash flow was $53.9 billion [r3]."),
    (Q2, "Apple's operating cash flow in the first half of fiscal 2025 was $53,887 million [r1]."),
    (Q2, "In Q2 of fiscal 2025 it was $23.95 billion: the six-month total of $53.9 billion less the $29.9 billion of the first quarter [r3]."),
    (Q2, "The year-to-date total was $53.9 billion [r1]."),
    (Q2, "Apple's operating cash flow was $53.9 billion in the first six months of fiscal 2025 [r1] and $29.9 billion in Q1 [r2], so Q2 was $23.95 billion [r1, r2]."),
    (Q4, "Apple's operating cash flow was $29.7 billion in Q4 of fiscal 2025: $111.5 billion for the full year minus $81.8 billion for the first nine months [r3]."),
    (Q4, "Apple's operating cash flow was $29.7 billion in Q4 of fiscal 2025, the full-year total of $111.5 billion less the nine-month total of $81.8 billion [r3]."),
    (Q4, "Apple's operating cash flow was $111.5 billion in fiscal 2025 [r3]."),
    (Q2_Q3, "Apple's operating cash flow was $27.87 billion in Q3 of fiscal 2025, from $81.8 billion for the first nine months and $53.9 billion for the first six months [r5]."),
]
WRONG_TOTALS = [
    # a running total given as the figure of a quarter, or of the year
    (Q2, "Apple's operating cash flow was $53.9 billion in Q2 of fiscal 2025 [r3].", "r1, which is the first 6 months of fiscal 2025, not Q2 of fiscal 2025"),
    (Q2, "Apple's operating cash flow was $53.9 billion in fiscal 2025 [r3].", "not fiscal 2025"),
    (Q2, "Apple's operating cash flow was $53.9 billion [r3].", "the first 6 months of fiscal 2025, and the sentence does not say so"),
    (Q2, "For the quarter ended March 29, 2025, Apple's operating cash flow was $53.9 billion [r3].", "the first 6 months"),
    (Q2, "Apple's operating cash flow was $53.9 billion in the first nine months of fiscal 2025 [r3].", "not the first 9 months of fiscal 2025"),
    (Q2, "Apple's operating cash flow was $53.9 billion in the first six months of fiscal 2024 [r1].", "not the first 6 months of fiscal 2024"),
    (Q4, "Apple's operating cash flow was $81.8 billion in Q3 of fiscal 2025 [r3].", "the first 9 months"),
    (Q4, "Apple's operating cash flow was $111.5 billion in Q4 of fiscal 2025 [r3].", "fiscal 2025, not Q4 of fiscal 2025"),
    (Q4, "In Q4 of fiscal 2025, which closed the full year, Apple's operating cash flow was $111.5 billion [r3].", "not Q4"),
    (Q4, "Q4 of fiscal 2024 was $29.7 billion less than the $111.5 billion of the full year [r3].", "not Q4 of fiscal 2024"),
    # a quarter given as a running total
    (Q2, "Apple's operating cash flow was $23.95 billion in the first six months of fiscal 2025 [r3].", "Q2 of fiscal 2025, not the first 6 months"),
    (Q2, "For the six months ended March 29, 2025, Apple's operating cash flow was $23.95 billion [r3].", "Q2 of fiscal 2025, not the first 6 months ended"),
    # swapped, another metric, another company, an input that is not one
    (Q2, "Q2 of fiscal 2025 was $23.95 billion: $29.9 billion for the first six months minus $53.9 billion for the first quarter [r3].", "$29.9 billion is r2"),
    (Q2, "Apple's net income was $53.9 billion in the first six months of fiscal 2025 [r3].", "operating cash flow, not net income"),
    (Q2, "Microsoft's operating cash flow was $53.9 billion in the first six months of fiscal 2025 [r3].", "Apple, not Microsoft"),
    (Q2, "In the first six months of fiscal 2025 Apple opened 6 months of stores for $54.9 billion [r3].", "matches no result"),
    (Q2_Q3, "Apple's operating cash flow was $81.8 billion in the first nine months of fiscal 2025 [r3].", "add [r4]"),
    (Q2, "Over the 9 months, Apple's operating cash flow was $53.9 billion [r3].", "9 matches no result"),
]


@pytest.mark.parametrize(("results", "answer"), RIGHT_TOTALS, ids=[a[:70] for _, a in RIGHT_TOTALS])
def test_the_totals_behind_a_calculated_quarter_may_be_quoted(results, answer):
    check = _judge(results, answer)
    assert check.ok, check.failures


@pytest.mark.parametrize(("results", "answer", "says"), WRONG_TOTALS, ids=[w[1][:70] for w in WRONG_TOTALS])
def test_a_running_total_is_never_the_figure_of_a_quarter(results, answer, says):
    check = _judge(results, answer)
    assert {f.kind for f in check.failures} == {"number"}
    assert says in check.feedback()


def test_a_total_that_was_looked_up_before_keeps_its_id():
    assert list(Q2_Q3.numbers) == ["r1", "r2", "r3", "r4", "r5"]
    assert Q2_Q3.numbers["r3"].inputs == ("r1", "r2") and Q2_Q3.numbers["r5"].inputs == ("r4", "r1")


def test_a_result_of_unknown_subject_is_not_compared():
    found = ResultList()
    found.add_number(NumberResult("x", Decimal(416161) * 10**6, "USD", ("[c]",)))
    assert _judge(found, "Deere's net income was $416.2 billion in fiscal 2025 [r1].").ok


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
