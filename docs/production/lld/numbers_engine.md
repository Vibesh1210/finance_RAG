# LLD · Numbers engine

The numbers engine answers questions such as "What was Apple's revenue for fiscal 2025?" with one exact
figure from the companies' own tagged data. No model is involved. If the exact figure is not there, or
if the question holds a word it cannot account for, it declines; it never estimates. This low-level design (LLD) covers the part that reads the question and
the part that fetches the figure.

| File | Does |
|---|---|
| `query/numbers.py` | Reads metrics and periods from the question; writes the sentence |
| `query/metrics.py` | Fetches and calculates |
| `store/asof.py` | Reads the table `facts` as it was known on a date |
| `query/verify.py` | Checks the result once more before it is shown |

## 1. The path of one question

```text
 question ─1─► read metrics, periods ─2─► registry ─3─► facts, as of the date ─4─► verify ─5─► sentence
                                              │                  │
                                              └───── 6 ──────────┴─► abstain, with the reason
```

Arrows: 1 the text and the companies the router found; 2 pairs such as (`revenue`, `FY2025`); 3 the tag to
look for; 4 the value, its filing and its period; 5 the checked value; 6 a typed `Abstention`.

Example: "Apple's revenue for fiscal 2025", as of 2026-03-01 → `revenue`, `FY2025` → tag
`RevenueFromContractWithCustomerExcludingAssessedTax` → 416,161,000,000 → "AAPL's revenue for FY2025 was
$416,161 million [accession · FY2025 · as-of 2026-03-01]."

```python
answer_metric(conn, question, decision, as_of) -> NumbersOutcome(answer, escalate, missing)
```

`decision` is the router's choice with the companies it found. `escalate` is set when the question needs a calculation; `ask()` then tries the agent (see
[agent_lane.md](agent_lane.md)). `missing` lists each figure that was not found, for the trace.

## 2. The metric registry

Companies use different tags for the same idea. The registry (`fixtures/metric_mappings.yaml`, table
`metric_mappings`) says which us-gaap tag to use. A row for one company wins over the default. An empty
tag means "this company has no such figure: decline".

| Metric | Default tag | Different for |
|---|---|---|
| `revenue` | `Revenues` | Apple, Microsoft, Johnson & Johnson: `RevenueFromContractWithCustomerExcludingAssessedTax`. JPMorgan: same tag, marked not comparable |
| `net_sales` | None: decline | Apple, Walmart: `RevenueFromContractWithCustomerExcludingAssessedTax` |
| `sales` | None: decline | Apple, Walmart, Johnson & Johnson: the same tag |
| `net_income` | `NetIncomeLoss` | Caterpillar: `NetIncomeLossAvailableToCommonStockholdersBasic` |
| `diluted_eps` | `EarningsPerShareDiluted` | |
| `operating_income` | `OperatingIncomeLoss` | |
| `gross_profit` | `GrossProfit` | JPMorgan: decline |
| `cost_of_revenue` | `CostOfGoodsAndServicesSold` | Caterpillar, Walmart, NVIDIA: `CostOfRevenue`. JPMorgan: decline |
| `operating_cash_flow` | `NetCashProvidedByUsedInOperatingActivities` | |
| `capital_expenditure` | `PaymentsToAcquirePropertyPlantAndEquipment` | |
| `total_assets` | `Assets` | |
| `total_liabilities` | `Liabilities` | |
| `stockholders_equity` | `StockholdersEquity` | |
| `cash_and_equivalents` | `CashAndCashEquivalentsAtCarryingValue` | Mapped, but no wording in a question reaches it yet |

There are 29 rows. R1, the step that rebuilt the answering side, added eleven of them: Caterpillar's
net income, the three `CostOfRevenue` rows, and the seven for `net_sales` and `sales`. **All rows still wait for the owner's review.** A wrong
tag gives a correct number for a different thing, and no test can notice that.

**Why net sales is not revenue.** Some companies report both. Walmart's total revenue includes
"membership and other income"; its net sales do not. For fiscal 2025 that is $680,985 million against $674,538
million. Answering one for the other would be a real figure for the wrong thing. So:

- Where the company's sales line **is** its revenue line (Apple; Johnson & Johnson for "sales"), the
  lookup uses `revenue`, and the answer keeps the user's words: "AAPL's net sales for FY2025 …".
- Costco, Deere and Caterpillar give net sales only in the text of their filings. The lane declines
  and says so: "Its total revenue is held, and is not given in its place."

`gross_margin` is not in the registry. It is calculated as gross profit / revenue.

**Pairs that decline.** Net sales and sales aside, there are 15. For these there is no full-year fact under the chosen tag (read-only query,
24 December 2026):

| Metric | Companies |
|---|---|
| `gross_profit` | Caterpillar, Costco, Deere, Walmart, Exxon Mobil |
| `operating_income` | Johnson & Johnson, JPMorgan, Exxon Mobil |
| `cost_of_revenue` | Deere, Exxon Mobil |
| `capital_expenditure` | JPMorgan, NVIDIA |
| `cash_and_equivalents` | JPMorgan |
| `stockholders_equity` | Caterpillar |
| `total_liabilities` | Walmart |

Some companies really do not report the figure; others use another tag. Which is which has not been
decided. Declining is safe in both cases.

## 3. Reading the question

The lane gives a plain figure only if it can account for **every word** of the question. Earlier it
looked for words that make a figure wrong ("growth", "iPhone"). Such a list is never complete: a word
nobody had thought of was ignored, and the user got a correct number for a different question. Now the
burden is the other way round: a word that nobody has listed stops the answer.

```text
 question ─1─► mark companies, metrics, periods ─2─► what words are left? ─3─► all harmless ──► look up
                                                              │
                                                              └──4── one is not ──► its position and
                                                                                    kind choose the way out
```

Arrows: 1 the text; 2 the same text with those parts taken out; 3 only words from the closed list; 4 the
first word that is not on it.

`read_question(question) -> Reading` does this. The list is `_HARMLESS` in `numbers.py`: words for
asking, articles, "total", "reported", units and similar. **To let a new phrasing through, extend that
list,** and only with words that can never change which figure is meant.

**Where a question goes when something is left**

| What is left | Example | Result |
|---|---|---|
| A name where a company would stand | "Compare Apple and Spotify revenue" | `clarify`, naming the company that is not covered. It is found by its position, not from a list of companies |
| A word for a change, sum or difference, or an unknown verb after "how much did revenue …" | "How much did revenue surge" | `needs_calculation`; the agent takes over when it is on |
| Any other word that changes what is measured | "revenue excluding iPhone", "revenue guidance" | The filing text, with the reason "a figure other than the company's reported total (excluding iPhone)" |
| A period that cannot be worked out | "year ended December 31, 2024" for Microsoft | `unresolved_period`, quoting the words or naming the nearest period ends |
| A metric we do not hold, beside one we hold | "revenue and free cash flow" | The held one is answered, the other is named as not available |

The router applies the first and third row itself, before the lane is reached (see
[answering.md](answering.md)). The lane checks them again and then declines with `not_a_company_total`.

**Metrics.** Every metric named is read, in order. Where names overlap, the longest wins: "cost of
revenue" is not also "revenue".

**Periods.** A period has a label, and its dates always come from the table `fiscal_calendars`, never
from a formula.

| Written | Read as |
|---|---|
| "FY25", "fiscal 2025", "Q1 and Q2 of fiscal 2025", "fiscal 2023 to 2025" | The periods named |
| "the 13 weeks ended June 28, 2025" | The period of that company that ends on that day: Apple's Q3 of fiscal 2025, $94,036 million |
| "the year ended December 31, 2024" | JPMorgan's fiscal 2024. Microsoft has no such year, so the lane declines and names fiscal 2024, fiscal 2025 and the second quarter of 2025 |
| "fiscal 2025 and the prior year" | Fiscal 2025 and 2024. Words such as "prior" are counted only from a fiscal year that the question names |
| "in 2024", "Q3 2024" | Asked back: fiscal or calendar? |
| Fiscal 2023 | Not in the loaded calendar; the answer says so |

**Several periods and the word "total".** Each figure is listed, with the note "These are separate
figures; no total of them was computed."

**How it was tested** (engineer's measurements, commit `f74139f`). The 60 test questions of gate 5 kept
their lane, status and value. None of 111 ordinary lookups stopped being answered. Of 197 adversarial
questions written beforehand, 47 were answered; each answer was read, and none was wrong or partial.

**The price.** Some fair questions are no longer answered with a plain figure. "Revenue from operations"
goes to the filing text, and "cash flow left after capital expenditure" is treated as a calculation.

## 4. Fetching

| Function | Gives | Used by |
|---|---|---|
| `metric_value` | One value for one period | Lane, agent |
| `metric_compare` | The same metric for several companies | Agent |
| `metric_series` | The last n fiscal years, newest first | Agent |
| `q4_value` | A fourth quarter (section 5) | Lane, agent |
| `derived_margin` | Gross margin | Lane, agent |
| `derived_yoy`, `derived_cagr` | Growth over one or several years | Tests, gates |
| `derived_ttm` | Last four quarters together | Tests, gates |
| `segment_value` | One segment | Always declines: no segment facts are loaded |

The lane fetches figure by figure, so fourth quarters and margins also work for several companies in one
question.

All take `as_of` and return either a result with a citation or an `Abstention(reason, detail)`.

**Choosing the row**

1. Only facts known on the as-of date, for the whole company, in the right unit.
2. The last day must be the period's last day.
3. The **first day** must fit as well. A quarter and the year to date end on the same day; only the
   start tells them apart. Up to 14 days of difference are accepted, because some companies have years
   of 52 or 53 weeks.
4. Of what is left, the one that became known last.

If only another period exists, the lane declines and names it: "the filings give … only for 2024-09-29
to 2025-03-29". That is why quarterly cash flow is declined for most quarters: companies file running
totals.

## 5. The fourth quarter

Companies do not file a report for the fourth quarter alone. `q4_value` tries, in this order:

| Step | Metric | Result |
|---|---|---|
| 1 | Any, if a filing gives the quarter by itself | That value |
| 2 | Balance sheet | The year-end value; it is the same day |
| 3 | Per share (EPS) | Decline: quarters do not add up |
| 4 | Adds up over time (revenue, income, cash flow …) | Year − Q1 − Q2 − Q3 |

Step 4 needs three quarters that follow each other without a gap and start with the year. The answer
cites all four filings, and the calculation is recorded.

NVIDIA, fiscal 2025, in millions: 130,497 − 26,044 − 30,040 − 35,082 = 39,331.

## 6. Reasons for declining

| Reason | Meaning |
|---|---|
| `needs_calculation` | Growth, change, sum or ratio was asked |
| `not_a_company_total` | A word in the question asks for something other than the reported total |
| `unmapped_metric` | The metric is not in the registry |
| `no_comparable_mapping` | The registry says that this company has no such figure |
| `no_data_as_of` | No fitting fact was known on that date |
| `unresolved_period` | The period is not in the calendar, or its words cannot be read |
| `non_additive` | A per-share figure cannot be found by subtraction |
| `insufficient_data` | An input of the fourth quarter is missing |
| `no_calendar`, `non_tiling_periods` | The quarters do not fill the year exactly |
| `insufficient_quarters`, `no_segment_data` | Only from `derived_ttm`, `segment_value` |

The user sees a plain sentence (`plain_reason`). The original wording goes into the trace.

If a question names several figures and one is missing, the others are given and the missing one is
named with its reason.

## 7. Tests that pin this

| File | Pins |
|---|---|
| `test_metrics.py` | Fetching, fourth quarter, growth, margins |
| `test_numbers_lane.py` | Reading metrics and periods, sentences, reasons |
| `test_metric_registry.py` | The registry rows |
| `test_segment_questions.py` | Products never get a company total |
| `test_facts_asof.py` | What was known when |
| Gate 4 | Known figures from real filings |
