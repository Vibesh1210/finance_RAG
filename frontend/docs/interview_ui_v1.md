# Interview page, first version: a proposal

**Date:** 27 September 2026; brought up to date with the code on 24 December 2026. **State:** a proposal.
Nothing is built, and the owner has not given it a place in the
[roadmap](../../docs/implementation/roadmap.md).

The page lets someone watch the system work on the presenter's laptop: three pages, four prepared
questions and one fixed comparison over time.

## What it shows

| Page | Content | Kept simple |
|---|---|---|
| **Query and evidence** | A question and its as-of date; the answer beside the real passages or facts; links to the filings; the trace (the record of each step), folded away | Two columns; no interactive picture of the pipeline |
| **Metrics and evaluation** | The results report, with each score explained, the failed questions, and the label "provisional" | One report, one chart, one table |
| **Architecture** | The high-level design, one lane in detail, the main choices | Still pictures and links |

The query page has a second tab, **before and after**: Johnson & Johnson's revenue for the first half of
2023, as first reported and as restated. It shows both values, both filings, the rule that decides which
one is visible, and whether a person has confirmed the case.

**Prepared questions:** Apple's annual revenue; Apple's supply-chain risks; NVIDIA's fourth quarter, which
code calculates; JPMorgan's gross margin, where the system asks back.

## What it leaves out

- a separate JavaScript application;
- a browser for all data, or for any restatement;
- replaying old questions, animations, a presentation mode;
- hosting and logins.

A recorded video of about two minutes is the fallback if the live system fails.

## How it would be built

**Streamlit** (a Python tool for simple pages) is preferred, unless something it cannot do is needed. The
choice stays open until building starts.

What the backend already offers:

| The page needs | It exists as |
|---|---|
| The answer, its sources and its status | `POST /query`, or `ask()` in Python |
| What happened on the way | The trace, with `include_trace` |
| Scores | `evaluation_results/report.md` and `results.jsonl` |
| Both values of the restatement | The database; a small helper is still needed |

The code lives in `frontend/` (ADR-0022). Calculations, database access and model calls stay in
`backend/`.

## Done when

- [ ] All three pages work, and each prepared question shows real output with its real sources.
- [ ] Figures have the right unit and source; a question that cannot be answered says so clearly.
- [ ] Passages show the filing, the section and the time they became public.
- [ ] The evaluation page explains each score, the number of questions, and the word "provisional".
- [ ] The comparison over time uses one real fact, with both dates and its review status.
- [ ] Moving between pages does not run a model again. Failures are visible.
- [ ] The walkthrough has been rehearsed on the laptop, and the video exists and is labelled as such.
