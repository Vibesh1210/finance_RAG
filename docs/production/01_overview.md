# 01 · Overview: problem, users, scope, requirements

The system answers questions about ten US companies from their SEC filings, with a source for every
claim and nothing that was unknown on the date asked about. This document says what problem that
solves, for whom, what is inside the scope, and what counts as success. How it works is in the
[high-level design](02_hld.md); how each part works in detail is in the
[low-level design](lld/README.md). Both can be printed: `make docs-pdf` builds `02_hld.pdf` and `lld.pdf`.

## 1. The problem

**RAG** (retrieval-augmented generation) means: search the documents first, then let a language
model answer from what was found. Done naively, this is dangerous with financial filings, because
a wrong number looks exactly like a right one. Five failures, each with an example from our data:

| # | What a naive system does | Example |
|---|---|---|
| 1 | The model does arithmetic and gets it silently wrong | NVIDIA never files its fourth quarter alone. It must be computed: 130,497 − 26,044 − 30,040 − 35,082 = 39,331 (million dollars) |
| 2 | It uses information from the future | A question dated 28 April 2024 must not see the report Caterpillar filed on 1 May 2024 |
| 3 | It assumes the past never changes | Johnson & Johnson's revenue for the first half of 2023: $50,276M as first reported, $42,413M after a restatement |
| 4 | It computes things that do not exist | JPMorgan is a bank and has no gross profit, so "gross margin" must be declined |
| 5 | It treats "fiscal 2025" as one period | Microsoft's ends in June 2025, Apple's in September 2025, NVIDIA's in January 2025 |

The answer to all five is the same idea: **let code do what must be exact, let a model do only the
reading and writing, and check what it wrote.**

## 2. Users

One person in two roles:

- **Trader:** quick figures that are honest about when they became known.
- **Researcher:** comparisons between periods and companies, and what the filings say.

The system supports decisions. It does not give investment advice, and every answer says so.

## 3. Scope

**Companies:** Apple, Caterpillar, Costco, Deere, Johnson & Johnson, JPMorgan, Microsoft, NVIDIA,
Walmart, ExxonMobil. They were chosen to be difficult: five different year-ends, calendars of 52 or
53 weeks, a bank, a stock split and a restatement.

**Time:** each company's fiscal years 2024 and 2025.

**Sources:** only the SEC. Annual reports (10-K), quarterly reports (10-Q), earnings press releases
(attached to form 8-K), and the SEC's feed of tagged numbers (XBRL).

**Loaded on 24 December 2026** (read from the database): 389 filings, of which 350 are used and 39
only provide dates; 41,175 facts; 7,037 chunks (pieces of filing text), all with a vector for
meaning search. No market prices.

## 4. What it can do

| ID | Requirement | State |
|---|---|---|
| FR1 | Answer a question about one figure with the exact value and its source | Built |
| FR2 | Compare one figure across companies, and say when they are not comparable | Built |
| FR3 | Answer several periods and several figures named in one question | Built |
| FR4 | Compute fourth quarters and gross margins in code | Built |
| FR5 | Compute growth, differences and ratios on request | Built in the agent lane; needs an LLM |
| FR6 | Answer as of any date, from what was public then | Built, for numbers, text and graph |
| FR7 | Find the passages that answer a question about words | Built |
| FR8 | Write an answer from those passages, with every number and citation checked | Built; needs an LLM. Not yet run with the planned one |
| FR9 | Work without any LLM: exact numbers, and passages with sources | Built |
| FR10 | Answer questions that need several steps | Built (agent lane), off by default. One question answered with a real LLM (Gemini); no results row |
| FR11 | Refuse what the data cannot answer, and ask back when a question is ambiguous | Built |
| FR12 | Offer all this to other programs | Built: HTTP API, container, MCP server (a standard way to offer tools to LLM applications) |
| FR13 | Record every question so that its answer can be explained | Built (traces) |
| FR14 | Compare different techniques on the same questions | Built; 11 of 17 configurations have a result so far |
| FR15 | Answer who competes with or supplies whom, from stored links | Small example, off by default |
| FR16 | Exact figures for segments and products | Not built; answered from filing text (ADR-0013) |
| FR17 | Quarterly cash-flow figures | Built: companies file running totals, so code subtracts one from the next, and the answer says that it is calculated (ADR-0026) |
| FR18 | Preliminary figures from press releases | Extracted for three companies; waiting for a human check |
| FR19 | Share prices | Not loaded |

"ADR-0013" is an architecture decision record, a short note with one decision and its reasons. The
list is in [adr/](adr/README.md).

## 5. Hard rules

Breaking one of these fails a **gate** (a script that proves the system still keeps a promise).

| Rule | Why | Enforced in |
|---|---|---|
| No model does arithmetic | A wrong digit is invisible | `query/metrics.py`, `agent/tools.py`, number checks |
| A number written by a model must stand in a cited source | Models invent and round | `query/stages/check.py`, `agent/loop.py` |
| Nothing newer than the as-of date is read | Otherwise results look better than they could have been | In every SQL query; gates 3, 5 and R1 |
| Facts are only added, never changed | History must stay reproducible | A database trigger; gate 1 |
| Fiscal periods are looked up, never calculated | Companies' years differ | `fiscal.py`; gate 1 |
| When in doubt, decline | A refusal costs less than a wrong number | All lanes |
| At most ten requests per second to the SEC, with a contact address | The SEC's rules | `ingest/edgar.py`; gate 2 |
| Automatic checks never call outside services | They must give the same result every time | All gates and tests |
| Answering cannot write to the database | Limits the damage of any mistake | Role `usrag_ro` |

## 6. Success measures

| Measure | Target | Now |
|---|---|---|
| Exact numbers right | At least 90% | 17 of 18, provisional |
| Unanswerable questions declined | 100% | 10 of 10, provisional |
| Numbers with a source | 100% | 100% |
| Text newer than the as-of date | 0 | 0 |
| Right lane chosen | Recorded | 60 of 60, against labels taken from the gate itself |
| Right section among the ten best (recall@10) | Not below a frozen baseline | 0.67 on 26 questions, provisional; no baseline frozen |
| Quality of written answers | Recorded | Not measured yet |

**Provisional** means that the answer keys were drafted by an AI and nobody has checked them
against the filings yet. None of these figures may be quoted as a result until that is done
([checklist](../implementation/m0_signoff_checklist.md)). Sources: the gate runs named in commit
`33296d6`, and [`evaluation_results/report.md`](../../evaluation_results/report.md) for recall.

There is no speed target. Measured on the development laptop, search alone takes 0.06 to 0.09
seconds for a typical question (median, same report). Written answers have not been timed.

## 7. Not in scope

Logins, an answer cache, queues, live monitoring, conversation memory, news, training our own
models, real-time prices and call transcripts. Each is described with a reason in
[future_scope.md](../implementation/future_scope.md).
