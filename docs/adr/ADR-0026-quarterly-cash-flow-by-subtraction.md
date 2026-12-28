# ADR-0026: One quarter of a cash-flow figure is calculated from two filed totals

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-12-24 |
| **Type** | Numbers lane |

## Context

Companies file cash-flow figures as running totals from the first day of the fiscal year: 3, 6 and
9 months, then the full year. So "Apple's operating cash flow in Q2 of fiscal 2025" is in no filing.
The numbers lane declined such questions. Of our ten companies only Microsoft also files the second
and third quarter alone. Revenue and income are filed by quarter and do not have this problem.

## Decision

1. For `operating_cash_flow` and `capital_expenditure`, a quarter that no filing gives alone is
   calculated when the question is asked:

   | Quarter | Calculation |
   |---|---|
   | Q1 | None: the 3-month total is the quarter |
   | Q2 | 6 months − 3 months |
   | Q3 | 9 months − 6 months |
   | Q4 | Full year − 9 months |

2. **A filed quarter always wins.** For Q4 only, if a total is missing but all of Q1, Q2 and Q3 are
   filed alone, the older rule (year − Q1 − Q2 − Q3) still applies.
3. **Both totals must fit.** Same company, metric, unit and first day; both public on the question's
   as-of date. The last days come from `fiscal_calendars`, never from a formula.
4. **Restatements.** If only one of the two totals was restated, the lane declines: a new figure minus
   an old one belongs to no quarter.
5. **The reply says so.** It reads "$23,952 million (calculated, not filed: $53,887 million for the
   fiscal year up to 2025-03-29 minus $29,935 million up to 2024-12-28)" and cites both filings.
6. **Nothing is stored.** `facts` holds only what companies filed.
7. If a total is missing, the reply names its first and last day.

## Alternatives not chosen

- **Store the calculated quarters as facts.** They would look like filed figures, and every
  restatement would need new rows.
- **Leave it to the agent.** It would need an LLM for something plain code does exactly.

## Consequences

- With the data of 24 December 2026, all quarters of fiscal 2024 and 2025 are answered for operating
  cash flow (ten companies) and capital expenditure (eight; JPMorgan and NVIDIA have no such figure
  under the registry's tag).
- Microsoft's Q4 keeps its value, and now cites two filings instead of four.
- The agent's and the MCP server's metric tools use the same functions, so they give the same figure.
  They add the note "calculated from two filed year-to-date totals, not filed itself".
- The citation of a 6-month total is labelled "Q2 FY2025", for the filing it stands in. The reply's
  text gives the days that the total covers.
- The restatement rule can decline a quarter that was right. No cash-flow total in the loaded data has
  been restated so far.
- Totals over several quarters ("the first six months") are still declined.
