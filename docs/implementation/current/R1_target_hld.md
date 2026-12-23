# R1 · Target high-level design: a staged RAG pipeline with an agent lane

## 1. Document control

This section says what this document is, what state it is in, and how it relates to the other documents. Read the status line first.

> **This is the design as it was approved, kept as a record. R1 has since been built.** The finished system is described in [`docs/production/02_hld.md`](../../production/02_hld.md), which also lists where it differs from this design. The text below was not changed, so "today" means before R1, and "new" means what R1 was going to add.

| Item | Value |
|---|---|
| **Status** | **Approved and built.** See [`status.md`](../status.md) for what is still open |
| **Date** | 23 December 2026 |
| **Step name** | R1 (the first redesign step) |
| **Audience** | Anyone who wants to understand this project, including readers new to it and new to RAG |
| **System as built** | [`docs/production/02_hld.md`](../../production/02_hld.md). It describes what runs today |
| **What this document describes** | The system we intended to build. The as-built documents have been updated |
| **Decision record** | [ADR-0025](../../production/adr/ADR-0025-staged-text-lane-and-agent-lane.md) |
| **Next documents** | Low-level designs (LLDs): the detailed design of each part, with tables, function signatures and edge cases |

An **ADR** (architecture decision record) is a short numbered note that records one decision and its reasons. A **high-level design (HLD)** shows the parts of a system and how they work together.

**What R1 supersedes (ADR-0025)**

| Earlier decision | What changes |
|---|---|
| ADR-0024: finish the first version, then steps L1 to L5 (tracing and grading, chunking, reranking, graph, monitoring) in order | The order is replaced. The content of L1 to L4 is built together as R1 |
| ADR-0015: no web API and no multi-step agent | Both are revived |
| ADR-0017: an agent proof of concept was considered and not added | It is added. The answer-grading part of ADR-0017 is kept |
| ADR-0016: four chunk-size variants to compare | The list changes to three: today's, small, and parent-child. The "larger" and "no overlap" variants are dropped |
| ADR-0008: Gemini's free tier for every model call | Gemini becomes the judge. Gemma writes answers. The press-release extraction step is untouched |
| Roadmap step L5 (monitoring) | Dropped. Evaluation takes its place |

ADR-0025 is written and [`roadmap.md`](../roadmap.md) is updated.

**How to read the tags.** `[today]` means it exists and runs now. `[changed]` means it exists and R1 modifies it. `[new]` means R1 adds it. Names of new files, settings and tables are proposals for the LLDs to confirm.

### Contents

1. [Document control](#1-document-control)
2. [Summary](#2-summary)
3. [Background: the system today](#3-background-the-system-today)
4. [Goals, non-goals and failure conditions](#4-goals-non-goals-and-failure-conditions)
5. [Requirements and constraints](#5-requirements-and-constraints)
6. [System context](#6-system-context)
7. [Architecture overview](#7-architecture-overview)
8. [Component design](#8-component-design)
9. [Sequence diagrams](#9-sequence-diagrams)
10. [Data design](#10-data-design)
11. [Technology choices](#11-technology-choices)
12. [Evaluation design](#12-evaluation-design)
13. [Observability](#13-observability)
14. [Configuration and environments](#14-configuration-and-environments)
15. [Deployment view](#15-deployment-view)
16. [Security, safety and guardrails](#16-security-safety-and-guardrails)
17. [Failure modes and degraded behaviour](#17-failure-modes-and-degraded-behaviour)
18. [Scalability](#18-scalability)
19. [What is kept, changed and new](#19-what-is-kept-changed-and-new)
20. [Build and test approach](#20-build-and-test-approach)
21. [Next phase](#21-next-phase)
22. [Risks, open questions and items to verify](#22-risks-open-questions-and-items-to-verify)
23. [Decision summary](#23-decision-summary)
24. [Glossary](#24-glossary)

---

## 2. Summary

This section gives the whole design on one page. Every idea here is explained in more depth later.

The system answers questions about ten large US companies using the reports they file with the SEC, the US stock-market regulator. Each answer names the filing it came from. If the system cannot answer reliably, it says so.

It is a **RAG** system. RAG stands for retrieval-augmented generation: first find the relevant source material, then have a language model write an answer from that material only. A **large language model (LLM)** is a model that reads and writes text, such as Gemma or Gemini.

Three lanes answer questions. A **lane** is one complete path from question to answer.

| Lane | What it answers | How | State |
|---|---|---|---|
| **Numbers lane** | "What was Apple's revenue for fiscal year 2025?" | Exact database lookup. No model produces the number | `[today]`, defects fixed |
| **Text lane** | "What risks did Apple disclose about its supply chain?" | Search the filings, then write a cited answer | `[changed]`, rebuilt as six stages |
| **Agent lane** | "Why did Apple's gross margin change?" | An LLM plans, and calls the other two lanes as tools | `[new]` |

A **router** reads each question and picks the lane.

Five ideas shape the design:

1. **Every concept is a switch.** Each stage of the text lane has several versions, and one of them is often "off". A **configuration** is one named selection of versions.
2. **Every switch gets a measured row.** All configurations run on the same questions, and one results table shows what each concept gained and what it cost.
3. **The LLM never does arithmetic.** It may ask for a calculation. Code performs it.
4. **Nothing from the future.** Each question has an **as-of date**, and the system uses only what was public by then.
5. **The LLM is optional.** With no LLM, the numbers lane works, the text lane returns the best passages with citations, and the agent is off.

The models run on the owner's GPU server and are reached over the network. PostgreSQL remains the only database. Caching, scaling work and live monitoring are described as a next phase and not built now.

---

## 3. Background: the system today

This section describes what exists now, with real numbers, and the gaps that led to this redesign. All facts come from the repository on 23 December 2026.

### 3.1 What exists

The first working version is called **M0** (milestone 0). It downloads filings, stores them, and answers questions from Python. There is no web service.

| What is loaded `[today]` | Amount |
|---|---|
| Companies | 10: AAPL, CAT, COST, DE, JNJ, JPM, MSFT, NVDA, WMT, XOM |
| Time window | Each company's fiscal years 2024 and 2025 |
| Filings registered | 389: 350 downloaded, and 39 older ones registered by details only |
| Tagged numbers ("facts") | 41,175 |
| Restatement links (an old value linked to the revised one) | 405 |
| Fiscal-calendar rows | 100: 10 companies, 2 years, 5 periods each |
| Text chunks, all embedded | 7,037 |
| Stock prices | None |

The filings are of three kinds. A **10-K** is the annual report. A **10-Q** is a quarterly report. An **8-K** announces an event; the ones used here carry earnings press releases.

A **chunk** is a passage of a few paragraphs, the unit that search returns. An **embedding** is a list of numbers representing a text's meaning, so that similar meanings sit close together. The model that makes embeddings is the **embedder**; ours is `bge-m3`.

Most of the effort so far went into being correct about finance: restated figures, unusual fiscal calendars, and never using information from the future. That work is sound and R1 keeps it.

### 3.2 Scores so far

**These scores are provisional and must not be quoted as results.** The answer key was drafted by an AI, and the owner's check of it stands at 0 of 159 items.

| Measure | Provisional value |
|---|---|
| Exact match on number questions | 17 of 18 |
| Correct refusals | 10 of 10 |
| Look-ahead leaks (information from after the as-of date) | 0 |
| Router accuracy | 60 of 60, against labels produced by a rule in the test script, not by a person |
| Recall@10, both searches combined | 0.7115 before the last ingestion fix, 0.6731 after it |
| Recall@10, meaning search only | 0.63 |
| Recall@10, keyword search only | 0.15 |

**Recall@10** asks: of the passages that should be found, what share is in the top ten results? It is measured on only 26 questions, so one question moves the score by about 0.04. The fall from 0.7115 to 0.6731 is one question. Its earlier "hit" came from text stored under the wrong section label.

### 3.3 Gaps that motivate R1

| # | Gap | Evidence in the repository |
|---|---|---|
| 1 | Keyword search barely works | It uses `websearch_to_tsquery`, which requires every word of the question to appear in a chunk |
| 2 | No second look at search results | There is no reranker (a slower model that re-orders the best results) |
| 3 | Chunk size was never tested | Sizes are estimated as characters divided by 4. The target was 800 tokens; real chunks reach 1,634 |
| 4 | The LLM sees cut-off passages | `gemini_generate` keeps only the first 1,500 characters of each passage, less than half of a full-size chunk |
| 5 | Numbers in written answers are unchecked | The prompt forbids invented numbers, but no code verifies this |
| 6 | Citations are not the writer's own | The answer lists the top three search results, whichever passages the LLM actually used |
| 7 | Mixed questions have no home | The `hybrid` route goes to the text lane only. A "why" question about a metric often gets a request to name the period |
| 8 | Nothing grades written answers | Only search and numbers are scored |
| 9 | No record of what happened | No trace, no timing per stage, no token counts |
| 10 | No service | It can only be called from Python |
| 11 | The embedder runs inside the application | It takes memory on an 8 GB laptop, and is expected to be the first bottleneck |

A **token** is the unit a language model reads, roughly three-quarters of a word.

### 3.4 Known defects in the numbers lane

These are listed in [`lld/answering.md`](../../production/lld/answering.md) section 6 and [`status.md`](../status.md). R1 fixes them, each starting from a failing test.

| Defect | State of the evidence |
|---|---|
| Gross margin is shown as "$0 million", with no citation | Confirmed |
| "Revenue growth" is answered with the revenue itself | Confirmed |
| A year-to-date value can be returned under a quarter label | Reproduced with made-up data; to be confirmed on the real database |
| A comparison in which no company has data still reports "answered" | To be confirmed |
| A computed fourth quarter cites one filing, not all four inputs | To be confirmed |

---

## 4. Goals, non-goals and failure conditions

This section states what R1 is for, what it leaves out, and what would make it a failure even if the software runs. The last part matters most, because a working system is not the only aim.

### 4.1 Goals

1. **Cover the main RAG concepts used in industry**, each one built, measured and explainable by the owner.
2. **Show the effect of each concept** in one results table, on the same questions.
3. **Answer multi-step questions** through an agent that cannot invent numbers.
4. **Work with any LLM, or none.**
5. **Look like a real service**: an API, a record of every question, model servers reached over the network, and settings kept outside the code.
6. **Keep the finance guarantees** that already hold.

### 4.2 Concepts covered

This table maps each concept to its industry name and to the section that explains it.

| Plain description | Industry name | Section |
|---|---|---|
| Search by meaning and by words, then combine | Hybrid search, reciprocal rank fusion | 8.4.2 |
| Learned word weights instead of plain word matching | Learned sparse retrieval | 8.4.2 |
| Ask the question in several ways | Multi-query, RAG-fusion | 8.4.1 |
| Search with a made-up draft answer | HyDE | 8.4.1 |
| Split a comparison into separate searches | Query decomposition | 8.4.1 |
| Re-read the best results with a slower model | Reranking, cross-encoder | 8.4.3 |
| Search small pieces, read large ones | Parent-child (small-to-big) retrieval | 8.4.4 |
| Write only from the sources, with citations | Grounded generation | 8.4.5 |
| Check the answer, and refuse if it fails | Groundedness check, guardrails, abstention | 8.4.6 |
| Choose the path for each question | Query routing | 8.2 |
| A model that plans and calls tools | Agentic RAG, tool calling | 8.5 |
| A standard plug for tools | MCP (Model Context Protocol) | 8.6 |
| Answer from a map of relationships | GraphRAG | 8.7 |
| Grade search and answers | Retrieval evaluation, LLM-as-judge | 12 |
| Record every step | Tracing, observability | 13 |

### 4.3 Non-goals

- More companies, more years, stock prices or live market data.
- Investment advice, price targets or predictions.
- Caching, queues, user accounts, streaming answers or live monitoring (section 21).
- Choosing the cloud platform. That belongs to the cloud step.
- Tuning for the best possible score. R1 aims for a fair comparison first.

### 4.4 What would make this a failure even if it works

| Failure | Why it counts |
|---|---|
| The owner cannot explain a stage | Learning is half the purpose |
| Stages exist but the results table is empty | A concept without a measurement is only a claim |
| Scores are quoted without the question count or the word "provisional" | It would mislead readers |
| The agent gives fluent answers with wrong numbers | It would break the project's central promise |
| Turning on the LLM weakens a guarantee, such as the as-of date | Safety must not depend on the model |
| Results cannot be reproduced from the saved record | A number nobody can check has no value |

---

## 5. Requirements and constraints

This section lists what the system must do, how well, and under what limits. The hard rules come from the project's `CLAUDE.md` file and still apply without exception.

### 5.1 Functional requirements

| ID | Requirement | State |
|---|---|---|
| F1 | Answer a metric question for a company and period with an exact, cited number | `[today]`, defects fixed |
| F2 | Compare one metric across companies, and warn when values are not comparable | `[today]` |
| F3 | Answer a question about what a filing says, with citations | `[changed]` |
| F4 | Answer a multi-step question that needs numbers, a calculation or an explanation | `[new]` |
| F5 | Refuse out-of-scope questions with a reason; ask back when a question is ambiguous | `[today]` |
| F6 | Use only information public by the as-of date | `[today]`, extended to every new path |
| F7 | Let a request choose a configuration by name | `[new]` |
| F8 | Record a full trace for each question | `[new]` |
| F9 | Work without an LLM, in a reduced form | `[changed]` |
| F10 | Offer the same tools to other LLM applications | `[new]` |
| F11 | Run any configuration over the question sets and write a results row | `[new]` |

### 5.2 Quality requirements

| Quality | Requirement |
|---|---|
| Correctness | No number appears in an answer unless it matches a source |
| Traceability | Any evaluation failure can be reproduced from its trace alone |
| Repeatability | The same configuration and data give the same search results |
| Replaceability | Any model can be swapped by changing settings |
| Speed and cost | No target yet. Both are **to be measured** per stage |

### 5.3 Hard rules that still hold

| Rule | Meaning in plain words |
|---|---|
| Fiscal periods are looked up (rule U8) | Period dates come from the `fiscal_calendars` table and are never worked out by formula |
| Facts are append-only (rule U11) | A correction is a new row. Old rows are never edited, so history stays intact |
| No LLM arithmetic | Every number comes from the database or from ordinary code |
| Polite access to the SEC | Never bypass the rate limiter, and never remove the identifying header |
| Fixtures-only CI | Automatic checks never call outside services |

**CI** (continuous integration) is the set of checks that runs on GitHub for every proposed change. A **fixture** is a frozen input file saved with the code, so a test does not depend on anything outside.

### 5.4 Environment constraints

| Constraint | Effect on the design |
|---|---|
| The laptop has 8 GB of memory | Models move to the GPU server, and the application container stays small |
| The GPU server is reached by SSH tunnel | The connection can drop, so every model call needs a timeout and a clear failure |
| Gemini's free tier has a daily limit | Grading runs in resumable batches and only on chosen configurations |
| CI has no GPU server, no network models and no loaded filings | The new automatic check uses stand-in models and a small fixture dataset |
| The calendar holds only fiscal 2024 and 2025 | Growth can be computed for one step, 2024 to 2025. "Growth over three years" cannot be answered yet |
| The owner reviews results and documents, not code | Automated checks and an independent review carry more weight |

---

## 6. System context

This section shows what is outside the system and what crosses its border. It is the widest view; later sections zoom in.

```text
┌───────────────────────┐         ┌───────────────────────┐         ┌──────────────────────┐
│ Person or application │         │                       │         │      GPU server      │
│   (asks questions)    │◄── 1 ──►│                       │◄── 4 ──►│ embedder, reranker,  │
│                       │         │                       │         │      Gemma LLM       │
└───────────────────────┘         │      THIS SYSTEM      │         └──────────────────────┘
                                  │                       │
                                  │  API and MCP server   │
┌───────────────────────┐         │        router         │         ┌──────────────────────┐
│ Other LLM application │         │     numbers lane      │         │      Gemini API      │
│   (uses our tools)    │◄── 2 ──►│       text lane       │◄── 5 ──►│  (judge, free tier)  │
│                       │         │      agent lane       │         │                      │
└───────────────────────┘         │     model gateway     │         └──────────────────────┘
                                  │        tracing        │
                                  │   evaluation runner   │
┌───────────────────────┐         │ingestion and indexing │         ┌──────────────────────┐
│     Project owner     │         │                       │         │      SEC EDGAR       │
│   (runs evaluation)   │◄── 3 ──►│                       │◄── 6 ───│ (source of filings)  │
│                       │         │                       │         │                      │
└───────────────────────┘         └───────────────────────┘         └──────────────────────┘
                                       ▲             ▲
                                       │ 7           │ 8
                                       ▼             ▼
              ┌─────────────────────────────┐   ┌─────────────────────────────┐
              │  PostgreSQL 16 + pgvector   │   │     Files on the laptop     │
              │  facts, calendars, chunks,  │   │    raw filings, traces,     │
              │           vectors           │   │     evaluation results      │
              └─────────────────────────────┘   └─────────────────────────────┘
```

**How to read this diagram**

1. A question and an as-of date go in; an answer with citations, or a refusal, comes back.
2. Another LLM application calls our tools through the MCP server and receives exact values and passages.
3. The owner starts an evaluation run and reads the results table.
4. The system sends text to the model servers and receives embeddings, relevance scores or written text.
5. The evaluation runner sends finished answers with their passages to Gemini, which returns grades. Gemini is not needed to answer a question. (Ingestion can also use it to copy figures out of press releases, as today.)
6. Filings and tagged numbers come in from EDGAR, the SEC's public filing site. This happens only during ingestion, never while answering.
7. The system reads facts and chunks to answer questions. Only ingestion and indexing write to the database.
8. Ingestion reads raw filings; the answering path writes traces; evaluation writes its results.

---

## 7. Architecture overview

This section shows the three lanes and what surrounds them. The key point is that lanes never talk to a model directly: they go through one gateway, and every database read carries the as-of date.

```text
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                       ENTRY POINTS                                       │
│              API (POST /query)  ·  MCP server (tools)  ·  evaluation runner              │
└──────────────────────────────────────────────────────────────────────────────────────────┘
                                             ▲
                                             │ 1
                                             ▼
┌──────────────────────┐         ┌────────────────────────┐         ┌──────────────────────┐
│    CONFIGURATION     │         │         ROUTER         │         │     TRACE WRITER     │
│which version of each │─── 2 ──►│   decides which lane   │─── 3 ──►│    one JSON line     │
│ stage is switched on │         │  answers the question  │         │     per question     │
└──────────────────────┘         └───┬───────┬────────┬───┘         └──────────────────────┘
                                     │       │        │
            ┌────────── 4 ───────────┘       │ 5      └────────── 6 ───────────┐
            ▼                                ▼                                 ▼
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│                        │       │                        │       │       TEXT LANE        │
│      NUMBERS LANE      │       │       AGENT LANE       │       │  six stages: rewrite,  │
│   exact SQL lookups    │◄─ 7 ─►│    an LLM plans and    │◄─ 8 ─►│search, rerank, context,│
│   no model involved    │       │ calls tools in a loop  │       │    generate, check     │
│                        │       │                        │       │                        │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
            ▲                                ▲                        ▲              ▲
            │                                │ 9                      │ 10           │
            │                                ▼                        ▼              │
            │                    ┌───────────────────────────────────────────┐       │
            │                    │               MODEL GATEWAY               │       │
            │                    │ embedder  ·  reranker  ·  LLM interfaces  │       │
            │ 12                 └───────────────────────────────────────────┘       │ 13
            │                                           ▲                            │
            │                                           │ 11                         │
            │                                           ▼                            │
            │                    ┌───────────────────────────────────────────┐       │
            │                    │      Model servers on the GPU server      │       │
            ▼                    └───────────────────────────────────────────┘       ▼
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│  PostgreSQL 16 + pgvector (read-only connection; as-of date filter inside every query)   │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

**How to read this diagram**

1. An entry point hands over the question, the as-of date and an optional configuration name, and gets the answer back. MCP calls name a tool, so they go straight to that tool and skip the router.
2. The chosen configuration is fixed at the start and applies to the router and to every stage after it.
3. The record of the whole question, from routing to final check, is written as one line. It is drawn from the router because the record starts there.
4. A question with a company, a metric and a period goes to the numbers lane.
5. A multi-step question goes to the agent lane.
6. A question about what filings say goes to the text lane.
7. The agent asks the numbers lane for exact values and gets them back. In the other direction, the numbers lane passes over a question it cannot calculate, once.
8. The agent asks the text lane for passages and receives them with their citations.
9. The agent sends its instructions and results so far to the LLM, and receives the next action.
10. The text lane requests embeddings, reranking scores and written text.
11. The gateway forwards each request over HTTP to the right model server and returns the reply.
12. The numbers lane sends fixed SQL queries and receives facts.
13. The text lane sends search queries and receives chunks.

**Why three lanes and not one.** One path would treat every question the same. A number lookup needs no model and should not carry a model's risk. A text question needs search. A multi-step question needs planning, which is slower and harder to check. Keeping them apart lets simple questions stay simple.

**Principles behind the structure**

| Principle | Consequence |
|---|---|
| Safety is enforced by code, not by prompts | The as-of date, the read-only connection and the number check hold even if a model misbehaves |
| Small interfaces | Each stage takes a defined input and returns a defined output, so versions can be swapped |
| No silent fallback during evaluation | If a needed model is down, the run stops, so a row never mixes two configurations |

---

## 8. Component design

This section describes each part: its purpose, what goes in, what comes out, and why it exists. The text lane takes the most space because it is what R1 rebuilds.

### 8.1 API `[new]`

The API lets other programs ask questions over HTTP. It is a thin layer: it checks the request, calls the pipeline and returns the result.

| Endpoint | Input | Output |
|---|---|---|
| `POST /query` | Question, as-of date, optional configuration name, optional "include trace" flag | Status, route, text, citations, reason, and the trace if requested |
| `GET /health` | Nothing | Whether the database is reachable, and the state of each model server |

**Rules**

- The as-of date is required. Today's code has no default for it, so that no caller can forget it, and the API keeps that rule.
- Status takes the four values used today: `answered`, `abstained` (tried, but could not support an answer), `refused` (out of scope) and `clarify` (needs more detail).
- A refusal is a normal, successful response, not a server error.
- The API connects to the database with the read-only role `usrag_ro`, so it cannot change data even if it has a bug.
- The existing Python function `answer()` keeps working, because the current gates call it. A **gate** is a script that checks a build step still meets its promises.

### 8.2 Router `[changed]`

The router decides which lane answers a question. The industry name is **query routing**. It uses rules today and scores well on the existing questions, so the rules stay and are extended.

```text
         question + as-of date
               │ 1
               ▼
┌──────────────────────────────┐          ┌──────────────────┐
│       1. Out of scope?       │          │                  │
│  (CUSIP, stock price, other  │─── 2 ───►│  Typed refusal   │
│  company, call transcript)   │          │                  │
└──────────────────────────────┘          └──────────────────┘
               │ 3
               ▼
┌──────────────────────────────┐                                          ┌────────────────┐
│        2. Multi-step?        │                                          │                │
│ (why + number, calculation,  │─────────────────── 4 ───────────────────►│                │
│     comparison in words)     │                                          │                │
└──────────────────────────────┘                                          │                │
               │ 5                                                        │                │
               ▼                                                          │                │
┌──────────────────────────────┐          ┌──────────────────┐            │                │
│        3. Ambiguous?         │          │    Clarifying    │            │                │
│ (fiscal or calendar quarter, │─── 6 ───►│     question     │            │                │
│       missing period)        │          │                  │            │                │
└──────────────────────────────┘          └──────────────────┘            │                │
               │ 7                                                        │                │
               ▼                                                          │                │
┌──────────────────────────────┐          ┌──────────────────┐            │   AGENT LANE   │
│    4. What a filing says?    │          │                  │            │                │
│  (risks, strategy, segment   │─── 8 ───►│    TEXT LANE     │            │  (if no LLM:   │
│         discussion)          │          │                  │            │   text lane    │
└──────────────────────────────┘          └──────────────────┘            │    instead)    │
               │ 9                                                        │                │
               ▼                                                          │                │
┌──────────────────────────────┐          ┌──────────────────┐            │                │
│    5. Company + metric +     │          │                  │            │                │
│    period, nothing else?     │──── 10 ─►│   NUMBERS LANE   │───── 12 ──►│                │
│                              │          │                  │            │                │
└──────────────────────────────┘          └──────────────────┘            │                │
               │ 11                                                       │                │
               ▼                                                          │                │
┌──────────────────────────────┐                                          │                │
│                              │                                          │                │
│      6. No rule matched      │──────────────────── 13 ─────────────────►│                │
│                              │                                          │                │
└──────────────────────────────┘                                          └────────────────┘
```

**How to read this diagram**

1. The question enters, and the router finds company names and tickers in it before applying any rule.
2. A question about data we do not hold gets a refusal that states the reason.
3. An in-scope question moves on to the multi-step test.
4. A multi-step question goes to the agent. With no LLM available, it goes to the text lane.
5. A question that is not multi-step moves on to the ambiguity test.
6. An unclear question gets a clarifying question back, for example "fiscal or calendar quarter?".
7. A clear question moves on to the filing-text test.
8. A question about what a filing says goes to the text lane.
9. Any other question moves on to the numbers test.
10. A plain metric question goes to the numbers lane.
11. A question that fits no rule so far reaches the last box.
12. If the numbers lane finds that the question needs a calculation it does not support, it passes the question to the agent. This happens at most once per question.
13. A question no rule recognised with confidence goes to the agent. Today this is the `hybrid` route.

**What counts as simple.** A question is simple when one lane can answer it in one step.

| Question | Class | Lane |
|---|---|---|
| "What was Apple's total net sales for fiscal year 2025?" | Company, metric, period, nothing else | Numbers |
| "Compare Apple's and Microsoft's total revenue for fiscal year 2025." | One metric, one period, two companies; one existing lookup | Numbers |
| "What risks did Microsoft disclose related to artificial intelligence?" | What a filing says | Text |
| "Why did Apple's gross margin change?" | A number and an explanation | Agent |
| "How fast did NVIDIA's revenue grow in fiscal 2025?" | A calculation over two numbers | Agent |
| "How do NVIDIA and Microsoft each describe their exposure to AI?" | Comparison in words | Agent |
| "What was Apple's Q3 2024 revenue?" | Fiscal or calendar quarter? | Clarifying question |
| "What is Apple's CUSIP number?" | Not stored | Refusal |

**Why the multi-step test comes before the ambiguity test.** Today, "Why did Apple's margin fall?" contains a metric and a company but no period, so the rules reply with a clarifying question. Testing for multi-step first sends it to the agent. The agent may not guess silently: it must state the periods it used, or ask for them.

**Versions**

| Version | How it works | Default |
|---|---|---|
| Rules | Ordered patterns in `query/router.py`, extended with multi-step rules | Yes |
| Model-based | Gemma reads the question and names the lane. An invalid reply falls back to the rules | No |

Both return the same `RouteDecision` (route, confidence, companies, reason), so they are interchangeable. They are compared on questions that carry a correct lane label.

**Relationship questions.** The existing `graph` route is refused today, and stays refused unless the small GraphRAG example is switched on (section 8.7).

**An effect on existing checks.** One question in the current bank (F20, comparing how NVIDIA and Microsoft describe AI demand) is expected to go to the text lane. With the agent on, it goes to the agent. The existing gate therefore runs with the no-LLM configuration, where the expected routes stay as they are.

### 8.3 Numbers lane `[today, defects fixed]`

This lane returns exact figures with no model involved. It is the most reliable part of the system, so R1 changes only confirmed defects.

It works in four steps: find the company, look up the fiscal dates in a table, look up which accounting tag means "revenue" for that company, and read the value known by the as-of date. The numbers were tagged by the companies themselves in a machine-readable format called **XBRL**.

It already supports single values, comparisons, series, fourth-quarter derivation, margins, year-over-year change, compound growth and trailing twelve months. Not all of these can be reached from a typed question: the code for year-over-year growth exists, but the question parser does not recognise "growth". R1 detects such requests and passes them to the agent, whose tools reach that code.

When it cannot answer, it returns a **typed abstention**: a named reason such as `no_data_as_of`, never a guess.

### 8.4 Text lane `[changed]`

The text lane becomes a pipeline of six stages. Each stage has a fixed input and output and several versions, chosen by the configuration.

```text
      question, as-of date, company filter
                    │ 1
                    ▼
┌───────────────────────────────────────┐                   ┌──────────────────────────────┐
│              1  REWRITE               │◄─────── 8 ───────►│             LLM              │
│      make better search queries       │                   │ (needed only if stage is on) │
└───────────────────────────────────────┘                   └──────────────────────────────┘
                    │
                    │ 2
                    ▼                                       ┌──────────────────────────────┐
┌───────────────────────────────────────┐◄─────── 9 ───────►│      Embedder (bge-m3)       │
│               2  SEARCH               │                   └──────────────────────────────┘
│     meaning + keyword, then fuse      │◄───────┐
└───────────────────────────────────────┘        │          ┌──────────────────────────────┐
                    │                            └── 10 ───►│    PostgreSQL + pgvector     │
                    │ 3                                     │ as-of filter in every query  │
                    ▼                                       └──────────────────────────────┘
┌───────────────────────────────────────┐
│               3  RERANK               │                   ┌──────────────────────────────┐
│      re-read the best 20, keep 8      │◄─────── 11 ──────►│Reranker (bge-reranker-v2-m3) │
└───────────────────────────────────────┘                   └──────────────────────────────┘
                    │
                    │ 4
                    ▼
┌───────────────────────────────────────┐                   ┌──────────────────────────────┐
│              4  CONTEXT               │◄─────── 12 ──────►│    PostgreSQL + pgvector     │
│   expand, de-duplicate, fit budget    │                   │    (parent passages only)    │
└───────────────────────────────────────┘                   └──────────────────────────────┘
                    │
                    │ 5
                    ▼
┌───────────────────────────────────────┐                   ┌──────────────────────────────┐
│              5  GENERATE              │◄─────── 13 ──────►│             LLM              │
│         write a cited answer          │◄──────┐           │ (Gemma through the gateway)  │
└───────────────────────────────────────┘       │           └──────────────────────────────┘
                    │                           │
                    │ 6                         │
                    ▼                           │ 14 (one retry)
┌───────────────────────────────────────┐       │
│               6  CHECK                ├───────┘
│         citations and numbers         │
└───────────────────────────────────────┘
                    │
                    │ 7
                    ▼
         answer or abstention
```

**How to read this diagram**

1. The question arrives with its as-of date and any companies the router found.
2. One or more search texts pass to the search stage. With rewriting off, this is the original question.
3. The best 20 chunks after fusion pass to reranking.
4. The re-ordered chunks pass on, of which the best 8 are used.
5. The final passages, trimmed to a token budget, pass to generation.
6. The draft answer and the passages it was given pass to checking.
7. An answer that passes is returned. One that fails twice becomes an abstention.
8. If rewriting is on, the question goes to the LLM and new search texts come back.
9. Each search text goes to the embedder and a vector comes back.
10. Vectors and words go to the database, and ranked lists of chunks come back.
11. The question and 20 chunks go to the reranker, and one score per chunk comes back.
12. In the parent-child version only, the chosen small pieces are exchanged for their larger parent passages.
13. The question and passages go to the LLM, and a cited draft comes back.
14. A failed check returns the draft once, with the reason for the failure, for one new attempt.

**First defaults.** Until measurements exist, the default configuration keeps today's choices: rewriting off, today's search, reranking off, today's chunks. The check stage is always on, because it is a safety control. A version becomes the default only after its measured row justifies it.

#### 8.4.1 Stage 1: Rewrite `[new]`

| | |
|---|---|
| **Purpose** | Turn the question into better search text |
| **Input** | Question, companies found |
| **Output** | One or more search texts |
| **Default** | Off |
| **Needs an LLM** | Yes. Off when none is present |

| Version | What it does | Industry name | Helps when |
|---|---|---|---|
| Off | Searches with the question as typed | Baseline | The question already uses the filing's words |
| Several phrasings | The LLM writes a few versions; each is searched and the results are fused | Multi-query, RAG-fusion | The user's words differ from the filing's |
| Draft answer | The LLM writes a short imagined answer, used only as search text | **HyDE** (hypothetical document embeddings) | Answers look more like filing text than questions do |
| One search per company | A comparison becomes one search for each company | Query decomposition | One company's passages would crowd out the other's |

**Why it exists.** People and filings use different words. "Trouble getting parts" may appear in a filing as "supply constraints".

**Risk.** Rewriting adds an LLM call and can drift from the question. A made-up draft is never shown to the user and never treated as evidence.

#### 8.4.2 Stage 2: Search `[changed]`

| | |
|---|---|
| **Purpose** | Find candidate passages quickly in the whole collection |
| **Input** | Search texts, as-of date, company filter |
| **Output** | The best 20 chunks, with both ranks and the fused score |
| **Industry name** | **Hybrid search** with **reciprocal rank fusion (RRF)** |
| **Default** | Meaning search plus today's keyword search |

```text
                          ┌──────────────────────────────────────┐
                          │    Search query (one or several)     │
                          │    + as-of date + company filter     │
                          └──────────────────────────────────────┘
                                 │                        │
                                 │ 1                      │ 2
                                 ▼                        ▼
    ┌────────────────────────────────────┐        ┌────────────────────────────────────┐
    │     MEANING SEARCH (dense leg)     │        │    KEYWORD SEARCH (keyword leg)    │
    │  bge-m3 vector, cosine distance,   │        │      word matching or learned      │
    │         HNSW index, top 50         │        │      keyword vectors, top 50       │
    └────────────────────────────────────┘        └────────────────────────────────────┘
                                 │                        │
                                 │ 3                      │ 4
                                 ▼                        ▼
                          ┌──────────────────────────────────────┐
                          │        RECIPROCAL RANK FUSION        │
                          │    score = sum of 1 / (60 + rank)    │
                          └──────────────────────────────────────┘
                                             │
                                             │ 5
                                             ▼
                          ┌──────────────────────────────────────┐
                          │      Fused list, best 20 chunks      │
                          │    with text, filing and section     │
                          └──────────────────────────────────────┘
```

**How to read this diagram**

1. Each search text, as a vector, goes to meaning search with the date and company filters.
2. The same search text, as words or learned weights, goes to keyword search with the same filters.
3. Meaning search returns its best 50 chunks in order.
4. Keyword search returns its best 50 chunks in order.
5. The merged list is cut to 20 and each chunk's text and source are attached.

**Meaning search** (industry name: **dense retrieval**) compares vectors by **cosine distance**, the angle between them. The index is **HNSW**, a layered graph that finds near neighbours without comparing every vector. It trades a little accuracy for speed.

**Keyword search** finds exact terms that meaning search can miss, such as product names. It has three versions:

| Version | How it works | State |
|---|---|---|
| All words must match | PostgreSQL text search through `websearch_to_tsquery` | `[today]` |
| Fixed keyword query | The same text index, but a chunk can match on some of the words and ranks higher when more match | `[new]` |
| Learned keyword vectors | bge-m3 gives each important word a weight. These **sparse vectors** are mostly zeros and are stored in pgvector | `[new]`, needs verification |

**Fusion.** The two searches give scores on different scales, so the scores cannot simply be added. RRF uses positions instead: each list gives a chunk 1 / (60 + its position). A chunk placed 3rd by meaning and 10th by keyword gets 1/63 + 1/70 = 0.0302. A chunk placed 1st by meaning and missing from the other list gets 1/61 = 0.0164. Agreement between the two searches wins.

**Filters stay inside the search.** The as-of date and company conditions are part of the SQL in every version. Filtering afterwards would be unsafe, because a future document could push a valid one out of the top 50.

**A setting to check in the LLD.** The pgvector documentation gives HNSW a default candidate list of 40, which is smaller than the 50 results we request, and says filters are applied after the index is scanned. If the database uses the index, a filtered search could return fewer than 50 rows. The LLD must check the query plan and set these values explicitly.

#### 8.4.3 Stage 3: Rerank `[new]`

| | |
|---|---|
| **Purpose** | Put the truly relevant passages first |
| **Input** | Question and 20 fused chunks |
| **Output** | The same 20, re-ordered. The best 8 go forward |
| **Versions** | Off, or cross-encoder `BAAI/bge-reranker-v2-m3` |
| **Industry name** | **Reranking** with a **cross-encoder** |
| **Default** | Off until measured |

**Why it exists.** The embedder reads the question and each chunk separately, so chunk vectors can be prepared in advance. That is fast but approximate. A cross-encoder reads the question and one chunk together, which is more accurate but must run at question time. So search narrows 7,037 chunks to 20, and the reranker reads only those.

**Two details for the LLD**

- The full re-ordered list of 20 must be recorded, not only the 8 kept. Recall@10 cannot be measured fairly on a list of 8.
- Chunks reach 1,634 tokens. The reranker server's input limit must be set so that long chunks are not silently cut.

#### 8.4.4 Stage 4: Context `[new]`

| | |
|---|---|
| **Purpose** | Decide exactly what text the LLM sees |
| **Input** | Ranked chunks |
| **Output** | Final passages with their sources, within a token budget |
| **Default** | Top results as they are, fitted to the budget |

| Version | What it does | Industry name |
|---|---|---|
| Top results | Uses the best chunks as they are | Baseline |
| Parent expansion | Swaps each small chunk for its larger parent passage. Works only with the parent-child chunk set | Parent-child or small-to-big retrieval |
| Remove near-duplicates | Drops a passage that largely repeats a better-ranked one | Context de-duplication |

**Why it exists.** Filings repeat themselves from quarter to quarter, and chunks overlap by design. Repeats waste the LLM's limited reading space.

The token budget replaces today's cut at 1,500 characters. Whole passages are kept or dropped, best first, so the LLM never reads half a sentence. The budget depends on the Gemma version, which is not yet chosen.

#### 8.4.5 Stage 5: Generate `[changed]`

| | |
|---|---|
| **Purpose** | Write the answer |
| **Input** | Question and final passages |
| **Output** | Text with citations in the form `[accession · section]` |
| **Versions** | With an LLM: a written answer. Without: the best passages and their citations |
| **Industry name** | **Grounded generation** |
| **Default** | Written answer if an LLM is configured |

An **accession number** is the SEC's unique ID for a filing.

The prompt gives four rules: use only the passages; cite each claim; copy numbers exactly as written; and say so if the passages do not contain the answer. Passages are marked as source material so that text inside them is not read as an instruction.

Every answer ends with the existing line stating that it is sourced information and not investment advice.

#### 8.4.6 Stage 6: Check `[new]`

| | |
|---|---|
| **Purpose** | Stop unsupported statements from reaching the user |
| **Input** | Draft answer and the passages given to the LLM |
| **Output** | Pass, or a list of failures |
| **Industry name** | Groundedness check, guardrail |
| **Default** | Citation and number checks always on; the LLM-based check is optional |

| Check | Rule | Done by |
|---|---|---|
| Citations | Every citation must match a passage the LLM was given | Code |
| Numbers | Every number in the text must appear in a cited passage | Code |
| Groundedness (optional) | Each claim must be supported by the passages | An LLM |

If a check fails, the answer is regenerated once with the failure explained. If it fails again, the system abstains.

**What the number check does.** It treats "416,161" and "416161" as equal. It does not accept a rescaled figure, such as "$416 billion" where the passage says "416,161" in millions, because changing the scale is arithmetic. Numbers that are not claims, such as "Item 7" or a year repeated from the question, need explicit handling in the LLD. If the rule is too strict, correct answers will be rejected, so the rejection rate is recorded.

**What it cannot do.** It proves a number is present in a source, not that it is used correctly. An answer could attach a real figure to the wrong year. The judge and the owner's spot checks cover that risk.

### 8.5 Agent lane `[new]`

The agent answers questions that need more than one step. The industry name is **agentic RAG**: an LLM decides which tool to call next, reads the result, and repeats until it can answer.

```text
      ┌────────────────────────────┐
      │           Router           │
      │(or numbers lane escalation)│
      └────────────────────────────┘
                    │
                    │ 1
                    ▼
      ┌────────────────────────────┐              ┌────────────────────────────────────────┐
      │   AGENT LOOP (our code)    │              │    LLM (Gemma through the gateway)     │
      │                            │───── 2 ─────►│                                        │
      │  holds the step counter,   │              │ reads the question and results so far, │
      │   the as-of date and the   │◄──── 3 ──────│      replies with one JSON action      │
  ┌───┤    list of tool results    │              │                                        │
  │   └────────────────────────────┘              └────────────────────────────────────────┘
  │          │              ▲
  │          │ 4            │ 5
  │          ▼              │
  │   ┌────────────────────────────┐              ┌────────────────────────────────────────┐
  │   │                            │              │              NUMBERS LANE              │
  │   │                            │◄──── 6 ─────►│           (existing engine)            │
  │   │           TOOLS            │              │                                        │
  │   │                            │              └────────────────────────────────────────┘
  │   │look up metric, get series, │
  │   │      compare metrics,      │              ┌────────────────────────────────────────┐
  │   │ search filings, calculate  │              │               TEXT LANE                │
  │   │                            │◄──── 7 ─────►│            (stages 1 to 4)             │
  │   │                            │              │                                        │
  │   └────────────────────────────┘              └────────────────────────────────────────┘
  │
  │ 8
  │
  │   ┌────────────────────────────────────────────┐
  │   │                FINAL CHECK                 │             answer, or abstain
  └──►│    every number matches a tool result;     │──── 9 ────► after one retry
      │   every citation was returned by a tool    │
      └────────────────────────────────────────────┘
```

**How to read this diagram**

1. The router, or the numbers lane, hands over the question.
2. The loop sends the LLM the question, the tool list and all results so far.
3. The LLM replies with one action: call a tool, finish with a draft answer, or ask for a missing detail.
4. The loop checks the action and runs the tool, adding the as-of date itself.
5. The tool's result returns to the loop with an ID and its citation.
6. The metric tools call the numbers lane and receive exact values.
7. The search tool calls the text lane, up to the context stage, and receives passages.
8. The loop sends the finished draft to the final check, together with all tool results.
9. The checked answer leaves the system. A draft that fails gets one retry through the loop; if that also fails, an abstention leaves instead.

**Controls**

| Control | Rule | Why |
|---|---|---|
| Step budget | At most 6 steps, configurable. One step is one action by the LLM | Prevents endless loops and unbounded cost |
| As-of date | Set by our code. The LLM cannot see it as an input it may change | The model must not be able to look into the future |
| Arithmetic | Only the calculate tool computes. It takes the IDs of earlier results, not typed-in numbers | The LLM cannot slip in an invented figure |
| Final check | Every number must match a tool result, with ordinary rounding allowed | Same promise as the numbers lane |
| Bad action | An unreadable reply gets an error message and uses up a step | Models sometimes break the format |
| Repeats | The same call with the same inputs is not run again | Saves steps |
| Trace | Every step is recorded | The path to an answer can be inspected |

**What the LLM is shown.** At each step the prompt holds the question, the list of tools with a one-line description of each, and the earlier results with their IDs (`r1`, `p3` and so on). It also states how many steps remain. Prompts are versioned like code, and the version used is written to the trace, so a change in behaviour can be linked to a change in wording. The exact text belongs to the LLD.

**Action format.** The LLM replies in a small JSON format of our own. An illustration, to be settled in the LLD:

```json
{"action": "lookup_metric", "company": "AAPL", "metric": "gross_margin", "period": "FY2025"}
{"action": "calculate", "operation": "difference", "inputs": ["r1", "r2"]}
{"action": "finish", "answer": "...", "citations": ["r1", "r2", "p3"]}
```

**When the agent is off.** The agent runs only if its setting is on and an LLM is available. Otherwise its questions go to the text lane, and the answer's reason states that the agent was unavailable, so a list of passages is not mistaken for a finished calculation.

**Why six steps.** A typical question needs two lookups, one calculation, one search and one final answer: five steps. Six leaves room for one correction. It is a starting value, to be reviewed against the traces.

### 8.6 Tools and MCP server `[new]`

A **tool** is a function an LLM can ask us to run. Ours are thin wrappers over existing code, so there is only one implementation of each behaviour.

| Tool | What it does | Existing code behind it |
|---|---|---|
| Look up a metric | One value for one company and period, including margins and fourth quarters | `metric_value`, `q4_value`, `derived_margin` |
| Get a series | A metric over several periods | `metric_series` |
| Compare metrics | One metric across companies | `metric_compare` |
| Search the filings | Passages with citations | Text lane stages 1 to 4 |
| Calculate | Difference, percentage change, ratio, growth rate | New wrapper in exact decimal arithmetic, following `derived_yoy`, `derived_cagr` |

**MCP** (Model Context Protocol) is an open standard that lets any LLM application discover and call tools. Our MCP server publishes these tools, so a desktop assistant could use our data without custom code. Callers must supply the as-of date, and the server uses the read-only database role.

MCP is built last. After GraphRAG, it is the first thing to cut if time runs short.

### 8.7 GraphRAG example `[new, small]`

**GraphRAG** answers questions from a map of things and their relationships, instead of from passages. It is included as a small example, so the concept can be explained from experience.

| | |
|---|---|
| **Content** | Suppliers, customers and competitors named in the filings |
| **Rule** | Each link carries the quote and filing it came from. The graph stores no financial figures |
| **Scope** | Enough to answer one or two relationship questions |
| **Storage** | Ordinary PostgreSQL tables |
| **Default** | Off. Relationship questions are then refused, as today |

**When a graph pays off.** It helps when the answer depends on following links across many documents, such as "which suppliers do these two companies share?". It does not help when one passage already holds the answer. Companies often do not name their suppliers or customers, so the filings may not contain enough links; finding that out is a valid result.

The first step is therefore to test whether the graph questions already in the bank (F29 to F32) can be answered from the filings at all. This is the first item to cut if time runs short.

### 8.8 Model gateway `[new]`

The gateway is the only place that talks to models. It hides where a model runs, so the rest of the code does not change when a model moves.

```text
┌──────────────────────────┐    ┌──────────────────────────┐    ┌──────────────────────────┐
│       Search stage       │    │                          │    │Rewrite, generate, agent, │
│  and indexing pipeline   │    │       Rerank stage       │    │   model router, judge    │
│                          │    │                          │    │                          │
└──────────────────────────┘    └──────────────────────────┘    └──────────────────────────┘
             ▲                               ▲                               ▲
             │ 1                             │ 2                             │ 3
             ▼                               ▼                               ▼
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                      MODEL GATEWAY                                       │
│                                                                                          │
│   Embedder interface            Reranker interface            LLM interface              │
│   - HTTP server                 - HTTP server                 - OpenAI-compatible        │
│   - in-process bge-m3           - stand-in for tests          - Gemini                   │
│   - stand-in for tests                                        - stand-in for tests       │
└──────────────────────────────────────────────────────────────────────────────────────────┘
             ▲                               ▲                      ▲                ▲
             │ 4                             │ 5                    │ 6              │ 7
             ▼                               ▼                      ▼                ▼
┌──────────────────────────┐    ┌────────────────────────┐   ┌─────────────┐  ┌────────────┐
│      bge-m3 server       │    │   bge-reranker-v2-m3   │   │    Gemma    │  │ Gemini API │
│       (GPU server)       │    │  server (GPU server)   │   │ server (GPU │  │  (judge)   │
│                          │    │                        │   │   server)   │  │            │
└──────────────────────────┘    └────────────────────────┘   └─────────────┘  └────────────┘
```

**How to read this diagram**

1. Search and indexing send text and receive vectors.
2. The rerank stage sends a question with passages and receives scores.
3. Every text-writing task sends a prompt and receives text with token counts.
4. The embedder interface calls the bge-m3 server.
5. The reranker interface calls the reranker server.
6. The LLM interface calls Gemma through the OpenAI-compatible format.
7. The LLM interface calls Gemini, used as the judge.

**The OpenAI-compatible format** is an HTTP request style that many model servers and providers accept. Two implementations, this one and Gemini, are how the design meets "works with any LLM".

**Common behaviour**

| Behaviour | Rule |
|---|---|
| Address | Taken from settings, never written in the code |
| Timeout | Short and set per model. The LLM needs a longer limit than the embedder |
| Start-up check | Each server is tested, and the result appears in `/health` |
| Error | Names the model, the address and the likely cause, such as a closed tunnel |
| Stand-ins | Tests use fake models with fixed replies |

**One embedder for chunks and questions.** Vectors can be compared only if both sides were made the same way. A different server may use another number format or length limit and give slightly different vectors. So:

- Each chunk set records which embedder setup built it, and a search with a different setup is refused.
- After the move to the GPU server, existing chunks are embedded once more, into a new chunk set. The current vectors are kept.
- The in-process embedder stays as a second implementation, for offline work and for today's gates, which use the current vectors.

### 8.9 Configuration `[new]`

A configuration is a named choice of one version for every stage. It is what makes experiments fair and repeatable.

All configurations live in one settings file. An illustration:

```yaml
today:                        # reproduces the current behaviour
  router: rules
  rewrite: off
  search: {meaning: on, keyword: all_words}
  rerank: off
  context: top_results
  chunk_set: standard
  agent: off

with_rerank:
  based_on: today             # changes exactly one thing
  rerank: bge-reranker-v2-m3
```

**Rules.** An unknown name or version stops the program at start-up. An impossible combination, such as parent expansion without the parent-child chunk set, is rejected. The full resolved configuration is copied into every trace.

A configuration says **which versions** to use. The environment file (section 14) says **where things are**. Keeping them apart means the same experiment can run on another machine.

### 8.10 Tracing `[new]`

A **trace** is the record one question leaves behind. It is written as one line of JSON in a file, and section 13 lists its contents. It exists so that a wrong answer can be explained later without guessing.

### 8.11 Storage `[changed]`

PostgreSQL with the pgvector extension stays the only database. It holds facts, calendars, filing details, chunk text and vectors. Section 10 describes what is added. Raw filings, traces and evaluation results are files.

### 8.12 Indexing pipeline `[changed]`

Indexing turns filings into searchable chunks. R1 lets several **chunk sets** exist side by side: complete, separately named versions of the same filings cut in different ways.

```text
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│   Raw filing (HTML)    │       │   Section extraction   │       │     Section audit      │
│       in blobs/        │── 1 ─►│ Items 1, 1A, 7, 7A ... │── 2 ─►│  wrong-boundary check  │
│        [today]         │       │        [today]         │       │        [today]         │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
                                             │
                                             │ 3
                                             ▼
                ┌──────────────────────────────────────────────────────────┐
                │              Chunker, one run per chunk set              │
                │  standard 800/100   ·   small 400/50   ·   parent-child  │
                │              [new versions; real tokenizer]              │
                └──────────────────────────────────────────────────────────┘
                                │                          │
                                │ 4                        │ 5
                                ▼                          ▼
      ┌────────────────────────────────────┐    ┌────────────────────────────────────┐
      │              Embedder              │    │   Text, section, knowledge time,   │
      │      dense and sparse vectors      │    │            parent link             │
      └────────────────────────────────────┘    └────────────────────────────────────┘
                                │                          │
                                │ 6                        │ 7
                                ▼                          ▼
                ┌──────────────────────────────────────────────────────────┐
                │             PostgreSQL: one named chunk set,             │
                │     with the identity of the embedder that built it      │
                └──────────────────────────────────────────────────────────┘
```

**How to read this diagram**

1. The raw HTML of a filing is read from disk. Nothing is downloaded again.
2. The extracted sections go to an audit that detects wrongly placed boundaries.
3. The same sections go to the chunker. No chunk ever crosses a section boundary.
4. Chunk text goes to the embedder.
5. Chunk details are prepared, including the time the filing became public and, for parent-child, a link to the parent.
6. Vectors are stored.
7. Text and details are stored in the same chunk set.

| Chunk set | Size and overlap | Token counting | Trade-off |
|---|---|---|---|
| Standard `[today]` | About 800 with 100 overlap | Estimated as characters / 4 | Keeps context, but matches less precisely |
| Small `[new]` | About 400 with 50 overlap | Real tokenizer | Matches precisely, but may split an answer in two |
| Parent-child `[new]` | Small child pieces inside larger parents; sizes set in the LLD | Real tokenizer | Precise search and full context, at the cost of more storage and an extra lookup |

**Overlap** repeats the end of one chunk at the start of the next, so a sentence on the border is not lost.

---

## 9. Sequence diagrams

This section follows six real situations step by step. Time runs downward, each column is one participant, and each arrow is a message from one to another. A loop drawn on one column is work that participant does by itself.

### 9.1 A number question

"What was Apple's total net sales for fiscal year 2025?", as of 1 March 2026.

```text
 ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐
 │   Client  │  │    API    │  │   Router  │  │  Numbers  │  │ PostgreSQL│  │   Trace   │
 │           │  │           │  │           │  │    lane   │  │           │  │   writer  │
 └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
       │              │              │              │              │              │
       │  question,   │              │              │              │              │
       │  as-of date  │              │              │              │              │
       │───── 1 ─────►│              │              │              │              │
       │              │              │              │              │              │
       │              │  route this  │              │              │              │
       │              │───── 2 ─────►│              │              │              │
       │              │              │              │              │              │
       │              │              │    read company names and   │              │
       │              │              │           tickers           │              │
       │              │              │───────────── 3 ────────────►│              │
       │              │              │              │              │              │
       │              │   numbers    │              │              │              │
       │              │ lane, reason │              │              │              │
       │              │◄──── 4 ──────│              │              │              │
       │              │              │              │              │              │
       │              │  question, companies, as-of │              │              │
       │              │             date            │              │              │
       │              │───────────── 5 ────────────►│              │              │
       │              │              │              │              │              │
       │              │              │              │   look up    │              │
       │              │              │              │ fiscal dates │              │
       │              │              │              │───── 6 ─────►│              │
       │              │              │              │              │              │
       │              │              │              │   look up    │              │
       │              │              │              │  metric tag  │              │
       │              │              │              │───── 7 ─────►│              │
       │              │              │              │              │              │
       │              │              │              │  read facts  │              │
       │              │              │              │   known by   │              │
       │              │              │              │  as-of date  │              │
       │              │              │              │───── 8 ─────►│              │
       │              │              │              │              │              │
       │              │              │              │ exact value, │              │
       │              │              │              │  filing ID   │              │
       │              │              │              │◄──── 9 ──────│              │
       │              │              │              │              │              │
       │              │              │              ├─┐ 10         │              │
       │              │              │              │ │ verify and │              │
       │              │              │              │ │ format     │              │
       │              │              │              │◄┘            │              │
       │              │              │              │              │              │
       │              │   answer, citation, value   │              │              │
       │              │◄─────────── 11 ─────────────│              │              │
       │              │              │              │              │              │
       │              │       one JSON line: route, SQL inputs, value, time       │
       │              │─────────────────────────── 12 ───────────────────────────►│
       │              │              │              │              │              │
       │   status,    │              │              │              │              │
       │ route, text, │              │              │              │              │
       │  citations   │              │              │              │              │
       │◄──── 13 ─────│              │              │              │              │
       │              │              │              │              │              │
```

**How to read this diagram**

1. The client sends the question and date to the API.
2. The API asks the router for a decision.
3. The router reads the known company names, and finds "Apple".
4. The router picks the numbers lane and gives its reason.
5. The API calls the numbers lane.
6. The lane asks for Apple's fiscal 2025 dates: 29 September 2024 to 27 September 2025.
7. The lane asks which accounting tag means revenue for Apple.
8. The lane asks for the matching fact, limited to what was public by the as-of date.
9. The database returns $416,161 million and the filing ID.
10. The lane verifies the value and formats the sentence.
11. The answer, value and citation go back to the API.
12. The API writes the trace line.
13. The client receives the answer. No model was called.

### 9.2 A text question through all six stages

"What risks did Apple disclose about its supply chain?", with rewriting and reranking switched on. The router has already chosen the text lane.

```text
 ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐
 │    API    │  │ Text lane │  │    LLM    │  │  Embedder │  │ PostgreSQL│  │  Reranker │
 │           │  │           │  │  (Gemma)  │  │           │  │           │  │           │
 └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
       │              │              │              │              │              │
       │  question,   │              │              │              │              │
       │    as-of,    │              │              │              │              │
       │   company    │              │              │              │              │
       │───── 1 ─────►│              │              │              │              │
       │              │              │              │              │              │
┄┄ stage 1, rewrite (only if switched on) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │   ask for    │              │              │              │
       │              │    other     │              │              │              │
       │              │  phrasings   │              │              │              │
       │              │───── 2 ─────►│              │              │              │
       │              │              │              │              │              │
       │              │  phrasings   │              │              │              │
       │              │◄──── 3 ──────│              │              │              │
       │              │              │              │              │              │
┄┄ stage 2, search ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │    each phrasing, as text   │              │              │
       │              │───────────── 4 ────────────►│              │              │
       │              │              │              │              │              │
       │              │   one vector per phrasing   │              │              │
       │              │◄──────────── 5 ─────────────│              │              │
       │              │              │              │              │              │
       │              │  meaning search and keyword search, as-of  │              │
       │              │               filter inside                │              │
       │              │──────────────────── 6 ────────────────────►│              │
       │              │              │              │              │              │
       │              │   two ranked lists per phrasing, 50 each   │              │
       │              │◄─────────────────── 7 ─────────────────────│              │
       │              │              │              │              │              │
       │              ├─┐ 8          │              │              │              │
       │              │ │ fuse to 20 │              │              │              │
       │              │◄┘            │              │              │              │
       │              │              │              │              │              │
┄┄ stage 3, rerank (only if switched on) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │           question with each of the 20 passages           │
       │              │──────────────────────────── 9 ───────────────────────────►│
       │              │              │              │              │              │
       │              │                    20 relevance scores                    │
       │              │◄────────────────────────── 10 ────────────────────────────│
       │              │              │              │              │              │
┄┄ stage 4, context ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              ├─┐ 11         │              │              │              │
       │              │ │ keep 8, fit│              │              │              │
       │              │ │ budget     │              │              │              │
       │              │◄┘            │              │              │              │
       │              │              │              │              │              │
┄┄ stage 5, generate ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │ question and │              │              │              │
       │              │   passages   │              │              │              │
       │              │───── 12 ────►│              │              │              │
       │              │              │              │              │              │
       │              │  cited text  │              │              │              │
       │              │◄──── 13 ─────│              │              │              │
       │              │              │              │              │              │
┄┄ stage 6, check (on failure: repeat 12 and 13 once, then abstain) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              ├─┐ 14         │              │              │              │
       │              │ │ check      │              │              │              │
       │              │ │ citations, │              │              │              │
       │              │ │ numbers    │              │              │              │
       │              │◄┘            │              │              │              │
       │              │              │              │              │              │
       │  answer and  │              │              │              │              │
       │  trace data  │              │              │              │              │
       │◄──── 15 ─────│              │              │              │              │
       │              │              │              │              │              │
```

**How to read this diagram**

1. The text lane receives the question, the date and the company filter "Apple".
2. The lane asks the LLM for other ways to phrase the question.
3. The phrasings come back. The original question is always kept too.
4. All phrasings go to the embedder.
5. One vector per phrasing comes back.
6. Both searches run in the database, with the date and company conditions inside the queries.
7. Each search returns its best 50 chunks.
8. The lane fuses all lists into one and keeps 20.
9. The question and the 20 chunks go to the reranker.
10. A relevance score for each chunk comes back.
11. The lane keeps the best 8 and fits them to the token budget.
12. The question and passages go to the LLM.
13. A cited draft comes back.
14. The lane checks citations and numbers. A failure repeats 12 and 13 once.
15. The answer goes back to the API, which writes the trace.

### 9.3 An agent question

"Why did Apple's gross margin change in fiscal 2025?" This needs two values, a calculation and an explanation.

```text
 ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐
 │   Router  │  │ Agent loop│  │    LLM    │  │   Tools   │  │  Numbers  │  │ Text lane │
 │           │  │           │  │  (Gemma)  │  │           │  │    lane   │  │           │
 └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
       │              │              │              │              │              │
       │  question,   │              │              │              │              │
       │  as-of date  │              │              │              │              │
       │───── 1 ─────►│              │              │              │              │
       │              │              │              │              │              │
┄┄ loop: at most 6 steps (configurable) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │  question,   │              │              │              │
       │              │    tools,    │              │              │              │
       │              │  results so  │              │              │              │
       │              │     far      │              │              │              │
       │              │───── 2 ─────►│              │              │              │
       │              │              │              │              │              │
       │              │ JSON action: │              │              │              │
       │              │   look up    │              │              │              │
       │              │    margin    │              │              │              │
       │              │◄──── 3 ──────│              │              │              │
       │              │              │              │              │              │
       │              │  run tool; as-of date added │              │              │
       │              │           by code           │              │              │
       │              │───────────── 4 ────────────►│              │              │
       │              │              │              │              │              │
       │              │              │              │    gross     │              │
       │              │              │              │   margin,    │              │
       │              │              │              │    FY2025    │              │
       │              │              │              │───── 5 ─────►│              │
       │              │              │              │              │              │
       │              │              │              │    value,    │              │
       │              │              │              │   formula,   │              │
       │              │              │              │  citations   │              │
       │              │              │              │◄──── 6 ──────│              │
       │              │              │              │              │              │
       │              │          result r1          │              │              │
       │              │◄──────────── 7 ─────────────│              │              │
       │              │              │              │              │              │
┄┄ 2 to 7 repeat for FY2024 (result r2); 2 and 3 also come before 8 and before 10 ┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │    calculate: r1 minus r2   │              │              │
       │              │───────────── 8 ────────────►│              │              │
       │              │              │              │              │              │
       │              │ result r3, with its formula │              │              │
       │              │◄──────────── 9 ─────────────│              │              │
       │              │              │              │              │              │
       │              │ search filings: reasons for │              │              │
       │              │        margin change        │              │              │
       │              │──────────── 10 ────────────►│              │              │
       │              │              │              │              │              │
       │              │              │              │      run stages 1 to 4      │
       │              │              │              │──────────── 11 ────────────►│
       │              │              │              │              │              │
       │              │              │              │     passages, citations     │
       │              │              │              │◄─────────── 12 ─────────────│
       │              │              │              │              │              │
       │              │      passages p1 to p8      │              │              │
       │              │◄─────────── 13 ─────────────│              │              │
       │              │              │              │              │              │
┄┄ end of loop ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │ JSON action: │              │              │              │
       │              │   finish,    │              │              │              │
       │              │  draft text  │              │              │              │
       │              │◄──── 14 ─────│              │              │              │
       │              │              │              │              │              │
       │              ├─┐ 15         │              │              │              │
       │              │ │ check      │              │              │              │
       │              │ │ numbers    │              │              │              │
       │              │◄┘            │              │              │              │
       │              │              │              │              │              │
       │   answer,    │              │              │              │              │
       │  citations,  │              │              │              │              │
       │    steps     │              │              │              │              │
       │◄──── 16 ─────│              │              │              │              │
       │              │              │              │              │              │
```

**How to read this diagram**

1. The router hands over the question and date.
2. The loop sends the LLM the question, the tools and an empty list of results.
3. The LLM asks for Apple's gross margin for fiscal 2025.
4. The loop checks the action, adds the as-of date and runs the tool.
5. The tool asks the numbers lane.
6. The numbers lane returns the margin, the formula used and the source filings.
7. The result is stored as `r1`. The same steps then produce `r2` for fiscal 2024.
8. The LLM asks for the difference, naming `r1` and `r2`, and the loop runs the calculate tool.
9. The exact result returns as `r3`, with its formula.
10. The LLM asks for passages explaining the change, and the loop runs the search tool.
11. The tool runs the text lane up to the context stage.
12. Passages with citations come back.
13. They are stored as `p1` to `p8`.
14. The LLM finishes with a draft that uses these results.
15. The loop checks every number against `r1` to `r3` and the passages, and every citation against the list.
16. The checked answer goes back with its citations and step list.

This uses five steps of the budget: two lookups, one calculation, one search and the finish.

### 9.4 The same text question with no LLM present

The question from 9.2 again, on a system with no LLM configured.

```text
 ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐
 │    API    │  │   Router  │  │ Text lane │  │  Embedder │  │ PostgreSQL│  │  Reranker │
 └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
       │              │              │              │              │              │
       │   question   │              │              │              │              │
       │───── 1 ─────►│              │              │              │              │
       │              │              │              │              │              │
       │  text lane   │              │              │              │              │
       │◄──── 2 ──────│              │              │              │              │
       │              │              │              │              │              │
       │    question, as-of date,    │              │              │              │
       │        company filter       │              │              │              │
       │───────────── 3 ────────────►│              │              │              │
       │              │              │              │              │              │
       │              │              ├─┐ 4          │              │              │
       │              │              │ │ skip       │              │              │
       │              │              │ │ rewrite    │              │              │
       │              │              │◄┘            │              │              │
       │              │              │              │              │              │
       │              │              │ question as  │              │              │
       │              │              │     text     │              │              │
       │              │              │───── 5 ─────►│              │              │
       │              │              │              │              │              │
       │              │              │  one vector  │              │              │
       │              │              │◄──── 6 ──────│              │              │
       │              │              │              │              │              │
       │              │              │ both searches, as-of filter │              │
       │              │              │            inside           │              │
       │              │              │───────────── 7 ────────────►│              │
       │              │              │              │              │              │
       │              │              │       two ranked lists      │              │
       │              │              │◄──────────── 8 ─────────────│              │
       │              │              │              │              │              │
       │              │              │     20 passages, if the reranker is up     │
       │              │              │──────────────────── 9 ────────────────────►│
       │              │              │              │              │              │
       │              │              │                 20 scores                  │
       │              │              │◄─────────────────── 10 ────────────────────│
       │              │              │              │              │              │
       │              │              ├─┐ 11         │              │              │
       │              │              │ │ keep best, │              │              │
       │              │              │ │ no writing │              │              │
       │              │              │◄┘            │              │              │
       │              │              │              │              │              │
       │   passages with citations,  │              │              │              │
       │         mode: no LLM        │              │              │              │
       │◄─────────── 12 ─────────────│              │              │              │
       │              │              │              │              │              │
```

**How to read this diagram**

1. The API asks the router, which uses rules and needs no model.
2. The router picks the text lane.
3. The text lane receives the question.
4. The rewrite stage is skipped, because it needs an LLM.
5. The question goes to the embedder, which is a separate model and still available.
6. One vector comes back.
7. Both searches run, with the same date filter.
8. Two ranked lists come back and are fused.
9. If the reranker is switched on and reachable, the 20 chunks go to it.
10. Scores come back.
11. The lane keeps the best passages and writes nothing.
12. The passages return with their citations, and the reply states that no LLM was used.

Citations are correct by construction here, because the passages themselves are the answer.

### 9.5 Indexing a filing into a chunk set

The owner builds the "small" chunk set from filings already on disk.

```text
 ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
 │    Index     │  │  Raw files   │  │   Chunker    │  │   Embedder   │  │  PostgreSQL  │
 │   command    │  │   (blobs/)   │  │              │  │              │  │              │
 └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘
         │                 │                 │                 │                 │
         │       register chunk set: name, chunking rule, embedder identity      │
         │────────────────────────────────── 1 ─────────────────────────────────►│
         │                 │                 │                 │                 │
         │                which filings are missing from this set?               │
         │────────────────────────────────── 2 ─────────────────────────────────►│
         │                 │                 │                 │                 │
         │                 list of filings with acceptance times                 │
         │◄───────────────────────────────── 3 ──────────────────────────────────│
         │                 │                 │                 │                 │
         │   read filing   │                 │                 │                 │
         │─────── 4 ──────►│                 │                 │                 │
         │                 │                 │                 │                 │
         │       HTML      │                 │                 │                 │
         │◄────── 5 ───────│                 │                 │                 │
         │                 │                 │                 │                 │
         ├─┐ 6             │                 │                 │                 │
         │ │ extract       │                 │                 │                 │
         │ │ sections      │                 │                 │                 │
         │◄┘               │                 │                 │                 │
         │                 │                 │                 │                 │
         │      sections, chunking rule      │                 │                 │
         │──────────────── 7 ───────────────►│                 │                 │
         │                 │                 │                 │                 │
         │     chunks, real token counts     │                 │                 │
         │◄─────────────── 8 ────────────────│                 │                 │
         │                 │                 │                 │                 │
         │                  store chunk text with knowledge time                 │
         │────────────────────────────────── 9 ─────────────────────────────────►│
         │                 │                 │                 │                 │
         │                 batch of chunk texts                │                 │
         │──────────────────────── 10 ────────────────────────►│                 │
         │                 │                 │                 │                 │
         │      dense vectors, sparse vectors if available     │                 │
         │◄─────────────────────── 11 ─────────────────────────│                 │
         │                 │                 │                 │                 │
         │                             store vectors                             │
         │───────────────────────────────── 12 ─────────────────────────────────►│
         │                 │                 │                 │                 │
┄┄ repeat 4 to 12 for each filing, then build the search indexes ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
         │                 │                 │                 │                 │
         │                  mark set complete: chunk count, date                 │
         │───────────────────────────────── 13 ─────────────────────────────────►│
         │                 │                 │                 │                 │
```

**How to read this diagram**

1. The command registers the new set: its name, chunking rule and embedder setup.
2. The command asks which filings this set does not yet contain, so a stopped run can resume.
3. The database returns those filings and the time each became public.
4. The command asks for one raw filing.
5. Its HTML comes back from disk.
6. The command extracts the sections.
7. The sections and the chunking rule go to the chunker.
8. Chunks come back with real token counts.
9. The chunk text is stored with the filing's public time, which the as-of filter relies on.
10. Chunk texts go to the embedder in batches.
11. Vectors come back.
12. The vectors are stored.
13. After all filings, the set is marked complete. Only complete sets can be used to answer or evaluate.

### 9.6 One evaluation run

The owner runs one configuration over the question sets to produce one row of the results table.

```text
 ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
 │    Runner    │  │ Settings and │  │   Pipeline   │  │    Judge     │  │ Result files │
 │              │  │question sets │  │              │  │   (Gemini)   │  │              │
 └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘
         │                 │                 │                 │                 │
         │    load row's   │                 │                 │                 │
         │     switches    │                 │                 │                 │
         │─────── 1 ──────►│                 │                 │                 │
         │                 │                 │                 │                 │
         │    settings,    │                 │                 │                 │
         │ questions, keys │                 │                 │                 │
         │◄────── 2 ───────│                 │                 │                 │
         │                 │                 │                 │                 │
         │  check all models this row needs  │                 │                 │
         │               are up              │                 │                 │
         │──────────────── 3 ───────────────►│                 │                 │
         │                 │                 │                 │                 │
         │           ready, or stop          │                 │                 │
         │◄─────────────── 4 ────────────────│                 │                 │
         │                 │                 │                 │                 │
┄┄ repeat 5 to 7 for each question ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
         │                 │                 │                 │                 │
         │ question, as-of date, strict mode │                 │                 │
         │──────────────── 5 ───────────────►│                 │                 │
         │                 │                 │                 │                 │
         │       answer and full trace       │                 │                 │
         │◄─────────────── 6 ────────────────│                 │                 │
         │                 │                 │                 │                 │
         │                           append trace line                           │
         │────────────────────────────────── 7 ─────────────────────────────────►│
         │                 │                 │                 │                 │
         ├─┐ 8             │                 │                 │                 │
         │ │ score with    │                 │                 │                 │
         │ │ code          │                 │                 │                 │
         │◄┘               │                 │                 │                 │
         │                 │                 │                 │                 │
         │       question, answer, passages (in batches)       │                 │
         │───────────────────────── 9 ────────────────────────►│                 │
         │                 │                 │                 │                 │
         │             supported or not, per claim             │                 │
         │◄─────────────────────── 10 ─────────────────────────│                 │
         │                 │                 │                 │                 │
         │                  scores, settings, code version, date                 │
         │───────────────────────────────── 11 ─────────────────────────────────►│
         │                 │                 │                 │                 │
         │                    add one row to the results table                   │
         │───────────────────────────────── 12 ─────────────────────────────────►│
         │                 │                 │                 │                 │
```

**How to read this diagram**

1. The runner asks for the switches of this row.
2. The switches, questions and answer keys come back.
3. The runner asks whether every model this row needs is reachable.
4. The answer is yes, or the run stops. A row must never mix configurations.
5. Each question goes through the real pipeline in strict mode, which turns any fallback into an error.
6. The answer and its full trace come back.
7. The trace line is saved immediately, so a stopped run can resume.
8. The runner computes search scores, exact matches, leaks and timings with ordinary code.
9. Written answers go to the judge in batches, within the daily limit.
10. The judge returns a verdict for each claim.
11. All scores are saved with the configuration, the code version and the date.
12. One row is added to the results table.

---

## 10. Data design

This section shows what is stored and what R1 adds. Existing tables keep their meaning, and all additions sit beside them. Column-level detail belongs to the LLD.

```text
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│  companies, tickers,   │       │       documents        │       │         facts          │
│        aliases         │── 1 ─►│   one row per filing   │── 2 ─►│  exact tagged numbers  │
│        [today]         │       │        [today]         │       │        [today]         │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
            │                                │
            │ 3                              │ 4
            ▼                                ▼
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│   fiscal_calendars,    │       │       chunk text       │       │    parent passages     │
│    metric_mappings     │       │  in named chunk sets   │── 5 ─►│for the parent-child set│
│        [today]         │       │  [new: several sets]   │       │         [new]          │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
                                             │
                                             │ 6
                                             ▼
                                 ┌────────────────────────┐
                                 │ dense vectors [today]  │
                                 │  sparse vectors [new]  │
                                 │                        │
                                 └────────────────────────┘

┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄ files, outside the database ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

┌──────────────────────────────────────┐            ┌──────────────────────────────────────┐
│       trace files (JSON lines)       │            │       evaluation result files        │
│        one line per question         │──── 7 ────►│          one folder per run          │
│                [new]                 │            │                [new]                 │
└──────────────────────────────────────┘            └──────────────────────────────────────┘
```

**How to read this diagram**

1. Each filing belongs to one company.
2. Each fact names the filing that reported it.
3. Each company has its own fiscal calendar and, where needed, its own metric tags.
4. Each filing's text is cut into chunks, once per chunk set.
5. In the parent-child set, each small chunk points to its larger parent.
6. Each chunk has a dense vector and, where available, a sparse one.
7. An evaluation result refers to the traces it was computed from.

### 10.1 Existing data that stays

| Data | Purpose | State |
|---|---|---|
| `companies`, `tickers`, `name_aliases` | Turn a name into one company | `[today]` |
| `documents` | One row per filing, with the exact time the SEC accepted it | `[today]` |
| `facts` | Exact numbers. Each has the period it describes and the time it became known | `[today]` |
| `fiscal_calendars` | The only source of period dates | `[today]` |
| `metric_mappings` | Which accounting tag means "revenue" for each company | `[today]` |
| `chunks` | Today's chunks with text index and dense vectors | `[today]`, left as it is so existing gates stay valid |
| `prices`, `corporate_actions` | Designed for stock prices | `[today]`, empty |

Storing two times per fact is called **bitemporal** data. It is how the system can answer "what was known on that date?" even after a company revises a figure.

### 10.2 What R1 adds

| Addition | Purpose | Where |
|---|---|---|
| Chunk-set register | Name, chunking rule, embedder setup, complete or not | Database |
| Chunks per set | Text, section, public time and dense vector for each variant | Database |
| Parent passages | Larger text for the parent-child set | Database |
| Sparse vectors | Learned keyword weights | Database |
| Graph links | GraphRAG example, with source quotes | Database |
| Traces | One line per question | Files |
| Evaluation results | One folder per run, plus one results table | Files |

**Why traces and results are files.** The answering path uses a read-only database role. Writing traces to the database would require giving it write access. Files avoid that, and are easy to copy and inspect.

**A choice for the LLD.** Chunk sets can share one table or have one table each. A shared HNSW index over several sets would find neighbours from the wrong set and discard them, so each set needs its own index either way.

### 10.3 Answer keys never use chunk IDs

An answer key names the filing, the section and a short quote. It never names a chunk, because chunk IDs change whenever text is cut differently. This lets one key score every chunk set fairly.

---

## 11. Technology choices

This section explains each main choice: what was chosen, why, what else was considered, and what would change the decision. Statements about outside tools that we have not tested are listed again in section 22.

### 11.1 Database: PostgreSQL with pgvector

| | |
|---|---|
| **What we chose** | PostgreSQL 16 with the pgvector extension, as the only database |
| **Why** | Facts, filing details and vectors sit together, so one SQL query can combine search with the date and company filters. It already works. One system to run, back up and move. The current size is small for it |
| **Alternatives considered** | **Qdrant**, **Milvus**: open-source databases built for vectors. **Pinecone**: a paid hosted service. **OpenSearch**: a search engine with strong keyword search and vector support. Each adds a second system to keep in step with the facts |
| **When we would change** | If filtered vector search becomes too slow or inaccurate with many companies, if the vectors no longer fit in memory, or if keyword search in PostgreSQL stays too weak |

**How the options compare.** This is a comparison on paper, from each project's public pages read on 23 December 2026. None of the alternatives was tested here.

| | pgvector | Qdrant | Milvus | Pinecone | OpenSearch |
|---|---|---|---|---|---|
| **Second system to run?** | No, it is part of our database | Yes | Yes | Yes, but the provider runs it | Yes |
| **Date and company filters with search** | Yes, in SQL. With an HNSW index, filters apply after the index scan, which needs care (section 8.4.2) | Yes, applied while walking the index | Yes | Yes, on stored metadata | Yes, can be applied during the search |
| **Keyword search** | PostgreSQL text search (not BM25), and sparse vectors | BM25 and sparse vectors | BM25 and sparse vectors | BM25 and sparse vectors | BM25 by default |
| **Scale it is built for** | One PostgreSQL server; millions of vectors by our estimate (section 18) | Data split across several servers | Its documentation claims billions of vectors | Provider scales it; limits to verify | Data split across several servers |
| **Where it runs** | Self-hosted, or on managed PostgreSQL such as AWS | Self-hosted or managed | Self-hosted or managed | Managed | Self-hosted or managed |
| **Cost** | No extra licence or server | Open-source version is free; plus a server | Open source; plus a server | Free starter plan; the Standard plan lists a $50 monthly minimum | Open source; plus a server |

The table shows that the dedicated systems are stronger at keyword search and very large scale. Our reason for pgvector is different: the facts, the filing dates and the vectors must agree with each other. With a second system, every filing would have to be written to two places and kept in step, and a mistake there could break the as-of rule. At 7,037 chunks, we would pay that price and gain almost nothing.

**Which index inside pgvector.** pgvector offers two index types. **IVFFlat** groups vectors into clusters and searches only the nearest clusters. HNSW links each vector to its neighbours and walks the links. According to pgvector's documentation, HNSW gives a better balance of speed and accuracy, while IVFFlat builds faster and uses less memory. HNSW also needs no training step, so it can be created before any data is loaded; IVFFlat should be created after the table has data. We keep HNSW because our data is small enough that build time and memory do not matter, and because new chunk sets can be added without re-planning clusters. IVFFlat would be worth another look if building or storing the index became the problem.

### 11.2 Embedder: bge-m3

| | |
|---|---|
| **What we chose** | `BAAI/bge-m3`, 1,024 numbers per vector |
| **Why** | Already used for all 7,037 chunks. Open and self-hosted. Accepts long inputs (its model card states 8,192 tokens). It can also produce the learned keyword weights we want to test |
| **Alternatives considered** | See the table below |
| **When we would change** | If the results show that search misses are caused by the embedder itself, after chunking, keywords and reranking are addressed |

| Option | Type | Main strength | Why not chosen here |
|---|---|---|---|
| **bge-m3** (chosen) | Open, self-hosted (MIT licence) | 1,024 numbers, 8,192-token input, dense and sparse output from one model | Chosen |
| `Qwen/Qwen3-Embedding-0.6B` | Open, self-hosted (Apache 2.0) | Same size of up to 1,024 numbers; 32,000-token input; larger versions exist | Its page describes no sparse output, and it works best with an instruction added to each question. The strongest candidate for a later comparison |
| `intfloat/e5-large-v2` | Open, self-hosted (MIT licence) | Well-known English model, 1,024 numbers | Reads at most 512 tokens. Our chunks reach 1,634, so much of the text would be ignored |
| OpenAI `text-embedding-3-large` | Hosted, paid per token | 3,072 numbers, 8,192-token input, nothing to run | Costs money, needs an outside service for every question, and conflicts with the zero-cost aim |

Facts are from each model's public page. No quality comparison has been run on our questions, so this table explains the choice but does not prove bge-m3 is the most accurate.

### 11.3 Reranker: bge-reranker-v2-m3

| | |
|---|---|
| **What we chose** | `BAAI/bge-reranker-v2-m3` |
| **Why** | Open and self-hosted, about 0.6 billion parameters according to its model card, from the same family as the embedder. The roadmap had already chosen it |
| **Alternatives considered** | No reranker, which is the baseline row; and the models below |
| **When we would change** | If its measured gain does not justify its added time |

| Option | Type | Main strength | Why not chosen here |
|---|---|---|---|
| **bge-reranker-v2-m3** (chosen) | Open, self-hosted (Apache 2.0) | Same family as our embedder; medium size | Chosen |
| `cross-encoder/ms-marco-MiniLM-L6-v2` | Open, self-hosted (Apache 2.0) | Very small, about 23 million parameters, so very fast | English only and trained on web-search questions. Its input limit must be checked against our long chunks (to verify). A good fallback if speed becomes the problem |
| `Qwen/Qwen3-Reranker-0.6B` | Open, self-hosted (Apache 2.0) | Similar size, with a 32,000-token input | It scores by generating a yes-or-no judgement and expects an instruction, so it is less of a drop-in part. Worth a later comparison |
| Cohere Rerank | Hosted service | Nothing to run | Outside dependency, billed by use (price to verify) |
| The working LLM as ranker | Self-hosted | No extra model | Slower, and less repeatable |

### 11.4 Working LLM: Gemma

| | |
|---|---|
| **What we chose** | Gemma, self-hosted. **The version and size are not chosen yet** |
| **Why** | It runs on the owner's GPU server, so there is no daily limit and no price per call. It can be used for the many calls that rewriting and the agent need |
| **Roles** | Writes answers, rewrites queries, runs the agent, can act as the router, generates test questions |
| **Alternatives considered** | See the table below |
| **When we would change** | If it cannot follow the action format reliably, or the check stage rejects too many of its answers |

| Option | Type | Main strength | Why not chosen here |
|---|---|---|---|
| **Gemma** (chosen; version open) | Open, self-hosted. Licence depends on the version (to verify) | Several sizes, so one can be matched to the GPU server | Chosen by the owner, who will host it |
| Qwen3, for example `Qwen/Qwen3-8B` | Open, self-hosted (Apache 2.0) | Its publisher highlights tool calling and agent tasks | The first one to try if Gemma struggles with the action format |
| Mistral Small, for example version 3.2 (24B) | Open, self-hosted (Apache 2.0) | Its publisher highlights function calling | Large: its page states about 55 GB of GPU memory at normal precision |
| Llama 3.1 8B Instruct | Open weights, self-hosted (Meta's own licence) | 128,000-token input, tool use supported | A custom licence, and no clear advantage for us on paper |
| Gemini free tier | Hosted | Nothing to run; already connected | Its daily limit is too small for agent loops. Kept as the judge |

This choice was made for practical reasons, not because Gemma won a test. Strengths marked as a publisher's claim have not been checked by us. Because every option can sit behind the same interface, changing the model is a settings change followed by a new results row.

### 11.5 Judge: Gemini

| | |
|---|---|
| **What we chose** | Gemini's free tier, used only to grade answers |
| **Why** | A model tends to be lenient with its own writing, so the judge should be a different model from the writer. Grading can run slowly, in batches |
| **Limitation** | Gemma and Gemini both come from Google. They may share habits and blind spots, so the independence is only partial. The hand-graded answers are the real safeguard |
| **Alternatives considered** | See the table below |
| **When we would change** | If agreement with the hand grades is poor, or the daily limit makes grading impractical |

| Option | Independence from the writer | Why not chosen here |
|---|---|---|
| **Gemini free tier** (chosen) | Partial: different model, same company | Chosen |
| Gemma judging itself | None | A model tends to forgive its own mistakes |
| A self-hosted Qwen or Mistral model | Good: different company, no daily limit | Needs GPU memory beside or instead of Gemma. The best alternative if Gemini's limit blocks us |
| A paid model from Anthropic or OpenAI | Good | Costs money |
| People only | Best | Too slow for many configurations; used for calibration instead |

### 11.6 Fusion: reciprocal rank fusion

| | |
|---|---|
| **What we chose** | RRF with constant 60, taking the top 50 from each search |
| **Why** | It uses positions only, so it needs no score scaling and no training data. It extends naturally to several phrasings. It is already built |
| **Alternatives considered** | **Weighted score fusion**: puts both scores on a common scale and adds them with weights. It can do better, but the weights must be tuned, and 26 questions are too few to tune on without fooling ourselves |
| **When we would change** | When the question set is large enough to tune weights on one part and test on another |

### 11.7 Keyword search options

| Option | Position | Reason |
|---|---|---|
| Today's query, all words required | Kept as the comparison row | Shows the size of the problem |
| Fixed query in PostgreSQL | **Chosen, build first** | Small change, no new software, works in the cloud |
| Learned sparse vectors from bge-m3 | **Chosen, to test** | Can weight words by importance. Depends on two items to verify |
| BM25 extension for PostgreSQL | Avoided | Expected not to be allowed on the AWS managed database (to verify) |
| Separate search engine such as OpenSearch | Not now | A second system to run |

**BM25** is the standard keyword-ranking formula in search engines. It rewards rare words and adjusts for passage length. PostgreSQL's built-in ranking is not BM25: it does not weigh how rare a word is across the collection. We would change course if both chosen options stay clearly weaker than meaning search on questions containing exact terms.

### 11.8 Models over HTTP

| | |
|---|---|
| **What we chose** | Embedder, reranker and LLM each behind a URL |
| **Why** | The laptop has too little memory for three models. The application starts quickly, and models can be scaled or replaced separately. This is a common industry arrangement |
| **Alternatives considered** | Models inside the application, as today: simpler with no network, but heavy and slow to start |
| **Cost of the choice** | Network delay, and new ways to fail. Section 17 covers these |
| **When we would change** | If the application moves to a machine with its own GPU and simplicity matters more |

The software that serves the models is open. It must support each model and, ideally, bge-m3's sparse output. Section 11.15 lists the candidates.

### 11.9 Plain Python

| | |
|---|---|
| **What we chose** | Plain Python with small interfaces |
| **Why** | Every line can be explained. The date filter and checks sit exactly where we need them. The existing code has this style |
| **Alternatives considered** | **LangChain** and **LlamaIndex**: ready-made parts and quick prototypes, but they hide the steps this project exists to learn, and change often |
| **When we would change** | If we needed many outside connectors that a framework already provides |

### 11.10 API: FastAPI

| | |
|---|---|
| **What we chose** | FastAPI |
| **Why** | Widely used in Python, checks request data automatically and generates API documentation. The cloud plan already assumes it |
| **Alternatives considered** | **Flask**: simpler, but with less built-in checking. **Django**: far more than two endpoints need |
| **When we would change** | No likely reason at this size |

### 11.11 Traces: JSON lines

| | |
|---|---|
| **What we chose** | One JSON line per question, in files |
| **Why** | No extra service. Works offline. Can be read by any tool. Evaluation reads the same record |
| **Alternatives considered** | **Langfuse**: a tool with screens for LLM traces. **OpenTelemetry**: a standard for sending traces to monitoring systems. Both are useful, and both add a service to run |
| **When we would change** | When several people need to browse traces, or when the service runs continuously. We would then export from the JSON lines, which stay the main record |

### 11.12 Agent format: our own JSON

| | |
|---|---|
| **What we chose** | A small JSON action format, parsed by our code |
| **Why** | Built-in tool calling depends on both the model and the server. Our format works with any LLM that can write JSON, and is easy to test with fake replies |
| **Alternatives considered** | **Built-in tool calling**: usually more reliable where it is well supported. **Forcing valid JSON at the server**: a useful addition if the chosen server offers it |
| **When we would change** | If Gemma breaks the format too often. How often is **to be measured** |

### 11.13 Tool sharing: MCP

| | |
|---|---|
| **What we chose** | An MCP server that offers the agent's tools |
| **Why** | One standard connection for many LLM applications, and a concept worth being able to explain |
| **Alternatives considered** | API only: every client then needs custom code. Vendor plug-ins: tied to one product |
| **When we would change** | It is optional. Nothing inside the system depends on it |

### 11.14 Chunking strategies

| | |
|---|---|
| **What we chose** | Three sets built from sections: standard, small and parent-child |
| **Why** | They show the central trade-off: small pieces match precisely, large pieces keep context, and parent-child aims for both |
| **Alternatives considered** | **Fixed size, ignoring sections**: mixes unrelated topics. **Semantic chunking**, which splits where the meaning changes: more processing and harder to repeat. **Whole sections**: far too long for precise search |
| **When we would change** | The measured rows decide the default |

### 11.15 Software that serves the models: candidates, not a decision

A **model server** is a program that loads a model onto the GPU and answers HTTP requests. This subsection lists realistic candidates; the LLD will choose. The findings come from public documentation read on 23 December 2026, and nothing has been tried on the GPU server.

**For the embedder and the reranker**

| Candidate | What it offers | What must be verified for us |
|---|---|---|
| **Text Embeddings Inference** (Hugging Face) | Built for embedding and reranking. Endpoints for dense vectors, reranking and an OpenAI-style embeddings call. Supports the model family (XLM-RoBERTa) that both our models belong to | Its documentation shows sparse output only for a different kind of model (SPLADE), so bge-m3's sparse vectors may not be available. It names older bge rerankers, not v2-m3. Long input is cut silently by default, so that setting must be changed |
| **vLLM** | Serves both LLMs and embedding models. Its documentation lists `bge-reranker-v2-m3`, and describes sparse output for bge-m3 with a special setting | Sparse output arrives as one weight per token, and our code must turn it into a sparse vector. The result must be compared with the model's reference library |
| **Infinity** | Endpoints for embeddings and reranking | Support for our two models and for bge-m3's sparse output. Its newest version uses a custom licence that must be read |
| **Our own small server** around FlagEmbedding, the model authors' library | Direct access to dense and sparse output | We would have to write and maintain batching, health checks and error handling |

**For the LLM**

| Candidate | What it offers | What must be verified for us |
|---|---|---|
| **vLLM** | OpenAI-compatible endpoint. Can force output to follow a JSON schema. Built for many requests at once | Support for the chosen Gemma version, and whether it fits in GPU memory |
| **llama.cpp server** | OpenAI-compatible endpoint, JSON-schema output, runs compressed models on small GPUs or a CPU | Speed with our prompt sizes, and quality after compression |
| **Ollama** | Simple to install. OpenAI-compatible endpoint with JSON-schema output | Behaviour under several requests at once, and its default limit on input length |

**What the choice must satisfy**

| Need | Why |
|---|---|
| OpenAI-compatible endpoint for the LLM | The gateway relies on it |
| JSON-constrained output | Would make agent actions more reliable. Useful, not required: our parser must work without it |
| Reranker input covering the question plus 1,634 tokens | Otherwise long chunks are judged on their first part only |
| bge-m3 sparse output | Needed for one results row only. If it is missing, that row is dropped or the vectors are produced offline |
| Refuses, or reports, input that is too long | Silent cutting would damage results without any error |

Using one program for all three models would be simpler to run. Using a specialised one for the small models may be lighter. The LLD should settle this with a short trial on the GPU server.

---

## 12. Evaluation design

This section explains how we will know whether each concept helps. It covers the question sets, the scores, the judge, the results table and the limits of what the numbers can prove.

```text
┌──────────────────────────┐    ┌──────────────────────────┐    ┌──────────────────────────┐
│      Question sets       │    │      Configuration       │    │       Hand grades        │
│ hand-written, generated, │    │  which switches are on   │    │ about 20 answers graded  │
│ multi-step, route labels │    │                          │    │       by the owner       │
└──────────────────────────┘    └──────────────────────────┘    └──────────────────────────┘
             │                               │                               │
             │ 1                             │ 2                             │
             ▼                               ▼                               │
┌──────────────────────────────────────────────────────────┐                 │
│                    EVALUATION RUNNER                     │                 │ 3
│runs every question through the real pipeline, strict mode│                 │
└──────────────────────────────────────────────────────────┘                 │
             │                               │                               │
             │ 4                             │ 5                             │
             ▼                               ▼                               ▼
┌──────────────────────────┐    ┌──────────────────────────────────────────────────────────┐
│      Scores by code      │    │                      Judge (Gemini)                      │
│ recall, MRR, nDCG, exact │    │      faithfulness and relevance of written answers;      │
│  match, leaks, latency   │    │trusted only after agreement with hand grades is recorded │
│                          │    │                                                          │
└──────────────────────────┘    └──────────────────────────────────────────────────────────┘
             │                                               │
             │ 6                                             │ 7
             ▼                                               ▼
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                      RESULTS TABLE                                       │
│                 one row per configuration, with the run that produced it                 │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

**How to read this diagram**

1. Questions with their answer keys go to the runner.
2. The runner applies one configuration.
3. The hand grades are compared with the judge's grades on the same answers.
4. Answers and traces go to ordinary code for everything that can be scored exactly.
5. Written answers and their passages go to the judge.
6. Exact scores go to the results table.
7. Judge scores go to the results table, marked "not calibrated" until agreement is recorded.

### 12.1 Question sets

| Set | Size | Source | Used for | State |
|---|---|---|---|---|
| Golden bank | 60: 40 about facts and text, 20 about numbers | Drafted by AI, owner's check pending | Search (26 questions), numbers, refusals, clarifications | `[today]` |
| Engine cases | 25 | Same | The numbers engine directly | `[today]` |
| Quotes for the 26 | One or more per question | To be drafted, then confirmed by the owner | Chunk-level scores | `[new]` |
| Generated questions | About 120 | Gemma, from filing passages; spot-checked by the owner | Search with less noise | `[new]` |
| Multi-step questions | 10 to 15 | Hand-written | Agent lane | `[new]` |
| Route labels | For the questions above | Labelled with the correct lane | Rules versus model router | `[new]` |
| Hand-graded answers | About 20 | Owner | Calibrating the judge | `[new]` |

The **golden bank** is the fixed set of test questions with known answers. New sets go into separate files, because an existing gate checks that the bank holds exactly 40 and 20 questions.

**Hand-written and generated questions are always reported separately.** A model that writes a question while looking at a passage tends to reuse its words. That makes the passage easier to find and flatters every search version, keyword search most of all. The generated set is good for comparing versions with each other, not for claiming real-world quality.

#### How the generated set is made and checked

This is done once, before any configuration is scored, and the result is then frozen. All counts are proposals for the LLD.

```text
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│    SAMPLE passages     │       │     WRITE (Gemma)      │       │  SET THE DATE (code)   │
│across companies, filing│── 1 ─►│    question, quote,    │── 2 ─►│  day after the filing  │
│   types and sections   │       │   filing and section   │       │     became public      │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
                                                                              │
                                                                              │ 3
                                                                              ▼
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│       FROZEN SET       │       │   SPOT CHECK (owner)   │       │     FILTER (code)      │
│  saved with the code,  │◄─ 5 ──│    30 of about 120     │◄─ 4 ──│   quote, duplicates,   │
│  reported separately   │       │                        │       │     copied wording     │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
                                             │                                │
                                             │ 7                              │ 6
                                             ▼                                ▼
                                 ┌─────────────────────────────────────────────────────────┐
                                 │           REJECTED LIST, each with its reason           │
                                 └─────────────────────────────────────────────────────────┘
```

**How to read this diagram**

1. Selected passages go to Gemma, one at a time.
2. Gemma's question, quote, filing and section go to a code step that attaches the as-of date.
3. The dated question goes to the automatic filters.
4. Questions that pass every filter go to the owner's spot check.
5. The approved set is frozen and saved.
6. A question that fails a filter goes to the rejected list with its reason.
7. A question the owner rejects goes to the same list.

**Step by step**

1. **Sample.** Code picks passages at random within fixed shares, so that no company dominates: for example 12 kept questions for each of the 10 companies, spread over annual reports, quarterly reports and press releases, and over business, risk and results sections. About 200 passages are sampled, expecting some to be rejected. Passages come from whole sections rather than from one chunk set, so that no chunk size is favoured.
2. **Write.** Gemma sees one passage and returns a question, one supporting quote copied exactly, and the filing and section it was given. It is told to name the company and period, to use its own words, and to ask something the passage fully answers. Code compares the filing and section with the ones it supplied.
3. **Set the date.** Code, not Gemma, sets the as-of date to the day after the filing became public. A date counts from midnight UTC, so using the same day could hide the filing itself.
4. **Filter.** Code applies these rules:

| Filter | Rule | Action |
|---|---|---|
| Quote is real | The quote appears word for word in the passage, ignoring spacing | Reject |
| Quote is unique, or fully listed | If the same quote appears in other filings public by that date, those are added to the key | Extend the key |
| Near-duplicates | The question is almost the same as one already kept | Reject |
| Copied wording | The question shares a long run of words with the passage | Flag, and report as its own group |
| Leaks its answer | The question contains the filing ID or the quote | Reject |

5. **Spot check.** The owner reads 30 of the roughly 120 questions, three per company. For each: is the question clear, does the quote answer it, and would a real person ask it? If more than 3 of the 30 are bad, the instructions or filters are corrected and the set is made again. Even a perfect 30 leaves room for up to about 10% bad questions in the rest, so the set is described as "spot-checked", never as "verified".
6. **Freeze.** The set is saved with the model name, the prompt version and the rejection counts. Later changes make a new version.

Gemma also writes the answers being tested. Using it here may favour questions it finds easy, which is one more reason to report this set separately.

### 12.2 Why the size of the question set matters

With 26 questions, one question moves recall@10 by about 0.04. A rough statistical estimate, treating each question as found or not found, puts the uncertainty of a score near 0.67 at about plus or minus 0.18 (a 95% range). With 120 questions it falls to about 0.08.

Three consequences follow:

- A small gain on 26 questions proves nothing. It may be luck.
- Configurations are compared **question by question**. "Four questions improved and one got worse" says more than two averages.
- Every score is printed with its number of questions.

### 12.3 Metrics

| Metric | Question it answers | Method |
|---|---|---|
| Recall@10 | What share of the right (filing, section) pairs are in the top ten? | Code |
| MRR (mean reciprocal rank) | How high is the first right one? | Code |
| nDCG@10 | Are the right ones near the top? | Code |
| Answer-hit@k | Does one of the top k chunks contain the quoted answer? | Code |
| Split answers | How many quoted answers are cut across two chunks? | Code |
| Exact match | Is the number exactly right? | Code |
| Refusal and clarification correctness | Did it refuse or ask when it should? | Code |
| Look-ahead leaks | Was anything newer than the as-of date used? **Must be 0** | Code |
| Router accuracy | Did the question reach the right lane? | Code |
| Faithfulness | Is every claim supported by the passages? | Judge |
| Relevance | Does the answer address the question? | Judge |
| Rejection rate | How often did the check stage reject a draft? | Code |
| Latency p50 and p95, per stage | How long does each stage take? | Trace |
| Tokens and cost estimate | What did it use? | Trace |

**p50** is the middle value. **p95** is the value that 95% of questions stay under, which reveals slow cases an average hides.

**Two levels of search scoring.** Scoring by section is easy to label but coarse: any chunk from the right section counts, even one without the answer. Scoring by quote is stricter and is the only way to compare chunk sizes properly.

**One change to the current test code.** Today's scoring takes the company from the answer key, while a real question gets it from the router. The new runner uses the real pipeline, so routing mistakes show up in the result.

#### Worked example: computing the scores by hand

**Everything in this example is made up to show the method. None of it is a result.**

**Search scores.** Question: "Why did Company A's shipping costs rise in fiscal 2025?" The answer key holds two correct passages, each with a quote:

- Key 1: the annual report, Item 7. Quote: "fuel prices raised our delivery costs".
- Key 2: the second-quarter report, MD&A. Quote: "a new carrier contract increased rates".

The search returns these ten chunks:

| Position | Chunk comes from | Correct section? | Contains the quote? |
|---|---|---|---|
| 1 | Annual report, Item 1A | No | No |
| 2 | Third-quarter report, MD&A | No | No |
| 3 | Annual report, Item 7 | **Yes, key 1** | No |
| 4 | Annual report, Item 1 | No | No |
| 5 | Press release, January | No | No |
| 6 | Annual report, Item 7 (another chunk) | Already counted | **Yes, quote 1** |
| 7 to 10 | Four other wrong sections | No | No |

| Score | Working | Value |
|---|---|---|
| Recall@10 | 1 of the 2 correct sections was found | 1 / 2 = 0.50 |
| Reciprocal rank | The first correct section is at position 3 | 1 / 3 = 0.33 |
| Answer-hit@5 | Neither quote is inside the top five chunks | 0 / 2 = 0.00 |
| Answer-hit@10 | Quote 1 is inside the chunk at position 6 | 1 / 2 = 0.50 |

Position 3 shows why both levels matter. Section scoring calls it a success, although that chunk does not contain the answer. If the LLM saw only the top five, it could not answer. MRR is simply the average of the reciprocal rank over all questions. The real code first merges chunks from the same section and then takes the top ten sections; here we assume the next section in line is also wrong.

**Faithfulness.** The system then writes: "Shipping costs rose because fuel became more expensive. A new carrier contract also raised rates. Management expects costs to fall next year." The judge splits this into claims and compares each with the passages the writer was given:

| Claim | Supported by a supplied passage? |
|---|---|
| Fuel became more expensive and raised costs | Yes |
| A new carrier contract raised rates | No. That passage was never found |
| Management expects costs to fall next year | No. No passage says this |

Faithfulness is 1 supported claim out of 3, or 0.33. The second claim happens to be true in the real report, but the writer had no source for it, so it still counts as unsupported. Relevance is judged separately: this answer does address the question, so it would pass on relevance and fail on faithfulness.

### 12.4 The judge and its calibration

An **LLM-as-judge** is a model that grades another model's answers. It is useful only if its grades match a careful person's.

1. The system writes about 20 answers from a mix of question types.
2. The owner grades each one: is each claim supported, and is the question answered? This is done before seeing the judge's grades.
3. The judge grades the same answers.
4. The agreement is recorded, along with the kind of disagreement. A judge that passes bad answers is worse than a strict one.
5. If agreement is poor, the judge's instructions are changed and the test repeated on answers not used for tuning.

Until this is done, judge scores are not quoted. The judge never grades numbers, since code does that exactly. With only 20 answers, agreement is itself a rough figure and is reported as "x of 20".

### 12.5 Planned results table

Every cell is **to be measured**. Each row changes one thing compared with its parent row, so a difference can be attributed.

| # | Configuration | Compared with | Main question |
|---|---|---|---|
| 1 | Baseline: meaning search only, no reranking | None | How good is plain RAG? |
| 2 | Add keyword search (today's) | 1 | Does hybrid search help? |
| 3 | Fixed keyword query | 2 | Was the all-words rule the problem? |
| 4 | Learned keyword vectors | 3 | Are learned weights better than word matching? |
| 5 | Add reranker | Best of 2 to 4 | Is a second look worth its time? |
| 6 | Add several phrasings | 5 | Does rewording help? |
| 7 | Draft-answer search (HyDE) | 5 | Does an imagined answer help? |
| 8 | Small chunks | 5 | Precision or context? |
| 9 | Parent-child chunks | 8 | Can we have both? |
| 10 | Agent lane, multi-step set | Same questions with the agent off | Can it answer what the lanes cannot? |
| 11 | Rule router versus model router | Each other | Is a model router worth a call? |

Query decomposition is reported as a further row on the comparison questions only. Each row shows the question count, search scores, faithfulness, p50 and p95 time, and tokens. The agent row also shows the average number of steps.

**Guard against self-deception.** Choosing the best of many rows on the same questions favours lucky rows. The hand-written set therefore serves as a second opinion on choices made with the generated set.

### 12.6 What runs where

| Check | Where | Needs models? |
|---|---|---|
| Unit and database tests | CI and laptop | No |
| New R1 gate: the whole pipeline on stand-in models | CI and laptop | No |
| Existing gates 0 and 1 | CI and laptop | No |
| Existing gates 2 to 5 | Laptop | Gate 3 uses the in-process embedder; the data must be loaded |
| Results table rows | Laptop, with the GPU server | Yes |
| Judge | Laptop | Gemini |

---

## 13. Observability

This section describes how to see what the system did. **Observability** means being able to explain an outcome from recorded evidence, without re-running or guessing.

**The rule:** any evaluation failure must be reproducible from its trace alone.

| Group | Recorded |
|---|---|
| Request | Trace ID, time, question, as-of date |
| Settings | Configuration name and full contents, code version, chunk set, model names |
| Routing | Lane, confidence, reason, companies found |
| Each stage | Version, time taken, input and output as IDs and scores |
| Numbers | Fixed query used, its inputs, value, citation |
| LLM calls | Model, prompt version, reply, tokens in and out, cost estimate |
| Checks | Each verdict and its reason, whether a retry happened |
| Agent | Every step: action, tool, inputs, result ID |
| Outcome | Status, text, citations, any fallback used, total time |

Chunks are stored as IDs and scores because their text is in the database. A chunk set used in a reported run must therefore not be deleted.

**Reproducible does not mean identical.** Search and number results repeat exactly. LLM wording may vary between runs, so the trace keeps the actual reply.

**Cost.** Self-hosted models have no price per call, so tokens and time are reported. For Gemini, tokens are multiplied by a published price and labelled as an estimate, since the free tier bills nothing.

A small command-line report summarises quality, time and tokens per stage across a run. Live dashboards and alerts are next phase.

---

## 14. Configuration and environments

This section explains where settings live. There are two kinds: the environment file says where things are, and the configuration (section 8.9) says which versions to use.

| Environment | Settings source | State |
|---|---|---|
| Local | `.env.dev` | `[new]`. Today the code reads only `.env` |
| CI | Values in the workflow, stand-in models | `[changed]` |
| Cloud | A Helm chart (a packaged set of Kubernetes settings) if Kubernetes is chosen, or a task definition (the ECS equivalent) if ECS | Deferred to the cloud step |

**Two changes are needed before `.env.dev` is used.** The loader in `env.py` must learn to read it. And `.gitignore` lists only `.env`, so `.env.dev` must be added **before the file is created**, or its secrets could be committed.

**Proposed setting names, for the LLD to confirm**

| Setting | Meaning | If missing |
|---|---|---|
| `DATABASE_URL_RO` | Read-only database address | Local default, as today |
| `EMBED_URL` | Embedder address | Use the in-process embedder |
| `RERANK_URL` | Reranker address | Reranking unavailable |
| `LLM_URL`, `LLM_MODEL` | Working LLM address and name | No LLM: reduced mode |
| `LLM_API_KEY` | Key, if the server needs one | None sent |
| `JUDGE_MODEL`, `GEMINI_API_KEY` | Judge model and key | Grading unavailable |
| `MODEL_TIMEOUT_SECONDS` | Limit per call, per model | Safe default |
| `RAG_CONFIGURATION` | Default configuration name | Today's behaviour |
| `AGENT_ENABLED` | Turns the agent on or off | Off |
| `AGENT_MAX_STEPS` | Step budget | 6 |
| `TRACE_DIR` | Folder for traces | A local folder ignored by Git |

An illustration with no real values:

```bash
# from inside Docker, "localhost" is the container itself, so use the host's name
EMBED_URL=http://host.docker.internal:<port>
RERANK_URL=http://host.docker.internal:<port>
LLM_URL=http://host.docker.internal:<port>/v1
AGENT_ENABLED=true
```

When the application runs directly on the laptop, outside Docker, the same settings use `localhost`.

---

## 15. Deployment view

This section shows where each part runs. The local setup is what R1 builds; the cloud setup is outlined only to show what this design changes in the existing plan.

### 15.1 Local setup

```text
┌─ LAPTOP (8 GB, Apple M2) ────────────────┐      ┌──────────┐     ┌─ GPU SERVER ──────────┐
│                                          │      │          │     │                       │
│ ┌──────────────────┐ ┌─────────────────┐ │      │          │     │                       │
│ │Browser, script or│ │  Raw filings,   │ │      │          │     │  ┌──────────────────┐ │
│ │    MCP client    │ │ traces, results │ │      │          │     │  │ Embedder server  │ │
│ └──────────────────┘ └─────────────────┘ │      │          │◄─ 5 ──►│      bge-m3      │ │
│          ▲                    ▲          │      │          │     │  │                  │ │
│          │                    │          │      │          │     │  └──────────────────┘ │
│          │ 1                  │ 2        │      │          │     │                       │
│ ┌─ Docker│────────────────────│────────┐ │      │          │     │                       │
│ │        ▼                    ▼        │ │      │SSH TUNNEL│     │  ┌──────────────────┐ │
│ │ ┌──────────────────────────────────┐ │ │      │          │     │  │ Reranker server  │ │
│ │ │           Application            │ │ │      │  three   │◄─ 6 ──►│bge-reranker-v2-m3│ │
│ │ │       (FastAPI container)        │◄── 4 ───►│forwarded │     │  │                  │ │
│ │ │                                  │ │ │      │  ports   │     │  └──────────────────┘ │
│ │ └──────────────────────────────────┘ │ │      │          │     │                       │
│ │                  ▲                   │ │      │          │     │                       │
│ │                  │ 3                 │ │      │          │     │  ┌──────────────────┐ │
│ │                  ▼                   │ │      │          │     │  │    LLM server    │ │
│ │ ┌──────────────────────────────────┐ │ │      │          │◄─ 7 ──►│      Gemma       │ │
│ │ │     PostgreSQL 16 + pgvector     │ │ │      │          │     │  │                  │ │
│ │ │       (database container)       │ │ │      │          │     │  └──────────────────┘ │
│ │ └──────────────────────────────────┘ │ │      │          │     │                       │
│ └──────────────────────────────────────┘ │      │          │     │                       │
└──────────────────────────────────────────┘      └──────────┘     └───────────────────────┘
```

**How to read this diagram**

1. The client sends questions to the application through a port open only on the laptop, and receives answers.
2. The application writes traces and results to laptop folders. Indexing reads raw filings from them.
3. The application queries the database container and receives rows.
4. The application calls model addresses on the laptop, where the near end of the tunnel is listening, and receives replies.
5. The first forwarded port carries embedding requests and vectors.
6. The second carries reranking requests and scores.
7. The third carries prompts and written text.

An **SSH tunnel** is an encrypted connection that makes a port on the GPU server appear as a port on the laptop. The model servers therefore need no public address.

`host.docker.internal` is the name a container uses to reach the laptop it runs on. That it can reach the tunnel's local ports must be confirmed during the build.

### 15.2 Cloud target in brief

The cloud step begins on 26 December 2026. Its plan is [`RAG_AWS_Deployment_Plan.md`](../../../cloud_migration/RAG_AWS_Deployment_Plan.md): a container service behind a load balancer, a managed PostgreSQL database and secrets kept in a vault. The database travels as a dump (one export file), and raw filings are copied to S3, Amazon's file storage.

**What this design changes in that plan**

| Topic | Plan today | After R1 |
|---|---|---|
| Application container | Contains bge-m3; 2 CPUs and 8 GB of memory | Small, with no model inside |
| Embedder, reranker, LLM | Embedder in the container; Gemini writes answers | Three model servers need a home in the cloud. **Open** |
| Platform | ECS; Kubernetes excluded | ECS or Kubernetes, **open** |
| Cost estimate | About $0.18 per hour | Does not include GPU hosting; must be redone |
| Expected bottleneck | Embedding on the CPU | Moves elsewhere; to be measured |
| Comparison baseline | Saved local answers | Must also name the configuration used |
| Database password | Read-only role | The password in migration `003_metrics.sql` is a known default and must be replaced |
| Decision number | Uses ADR-0024 | Already taken by another decision; needs a new number |
| Dates | 24 to 28 December | Starts 26 December |

Options for the model servers include a rented GPU machine, a hosted model service, or running only the embedder on a CPU with the LLM off. The no-LLM mode gives the cloud step a working system even before this is settled.

---

## 16. Security, safety and guardrails

This section lists the protections and where each one is enforced. A **guardrail** is a check that stops a bad outcome even when another part goes wrong.

| Risk | Protection | Enforced by |
|---|---|---|
| Data changed by accident or attack | Answering uses the read-only role `usrag_ro` | Database |
| Future information used | As-of filter inside every query | Code and tests |
| Agent changes the date | The date is added by our code | Code |
| Invented or miscalculated numbers | No LLM arithmetic; number checks | Code |
| False citations | Citations must match supplied passages | Code |
| Harmful SQL | The LLM never writes SQL. Queries are fixed, with values passed separately | Code |
| Instructions hidden in a filing | Retrieved text is marked as data. Tools can only read | Prompt and code |
| Endless agent loop | Step budget and timeouts | Code |
| Out-of-scope or advice-seeking questions | Typed refusal; "not investment advice" line | Router and code |
| Leaked secrets | Environment files stay out of Git; CI scans for secrets; traces never record keys | Git, CI, code |
| Exposed model servers | Reached only through the SSH tunnel | Network |
| Breaking SEC access rules | Requests limited to 8 per second, below the SEC's limit of 10, with an identifying header | Ingestion code |

**Prompt injection** is text that tries to give the model orders, such as "ignore previous instructions". Official filings make it unlikely, but the design does not rely on that. Marking text as data reduces the risk without removing it. The stronger protection is that the model has nothing harmful to call: every tool only reads.

**What is not protected yet.** The API has no login and must stay on the laptop. Access control is next phase, and is needed before anyone else can reach the service.

---

## 17. Failure modes and degraded behaviour

This section says what happens when a part fails. The principle is to do less, honestly, and never to guess.

| Failure | Numbers lane | Text lane | Agent lane | What the user sees |
|---|---|---|---|---|
| Tunnel down, all models unreachable | Works | Unavailable | Off | Numbers answered; text questions get an error naming the unreachable model |
| LLM absent or down | Works | Returns passages with citations | Off; its questions go to the text lane | Answer marked "no LLM" |
| Reranker absent or down | Works | Uses the fused order | Works with less precise search | Answer; fallback recorded |
| Embedder down | Works | Unavailable | Numbers tools only; search returns an error | Clear message for text questions |
| Database down | Unavailable | Unavailable | Unavailable | Service error; `/health` shows it |
| Judge limit reached | Not affected | Not affected | Not affected | Evaluation pauses and resumes later |
| Agent reaches its step budget | Not affected | Not affected | Abstains, listing what it found | Abstention with the reason |
| Check fails twice | Not affected | Abstains | Abstains | Abstention with the reason |
| No passage found for that date | Not affected | Abstains | May finish with numbers only | Reason stated |

**Why not fall back to keyword search when the embedder is down?** Provisional keyword recall is 0.15. Answers would look normal and be much worse. A clear error is safer.

**Why not switch to the in-process embedder automatically?** It may produce slightly different vectors from the server, and it would strain the laptop. Switching is a deliberate choice of setup.

**Evaluation is stricter than normal use.** In normal use, a missing reranker is noted and skipped. In an evaluation run it stops the run.

---

## 18. Scalability

This section explains what would happen with far more data or users. The estimates are arithmetic from today's numbers, not measurements.

### 18.1 Data size

| | Today | S&P 500 over 10 years (estimate) |
|---|---|---|
| Companies | 10 | 500 |
| Annual and quarterly filings | 80 | About 20,000 (500 companies, 4 a year, 10 years) |
| Chunks | 7,037 | About 1.8 million |
| Dense vectors | About 29 MB | About 7 GB |

The estimate uses 88 chunks per annual or quarterly filing, which is 7,037 divided by 80. Press-release chunks are included in the 7,037, so this slightly overstates the filings themselves. Each vector takes about 4 KB. The index and text come on top.

One well-sized PostgreSQL server can still handle that. At 7,037 chunks, comparing against every vector is already cheap, so the HNSW index is not yet doing real work. That should be said plainly in any discussion of this project's performance.

### 18.2 Bottlenecks, in the order we expect them

| # | Bottleneck | Response |
|---|---|---|
| 1 | Embedding the question on a laptop CPU | Moved to the GPU server in R1 |
| 2 | LLM speed and rate limits | Self-hosted Gemma in R1; more servers later |
| 3 | Keyword search quality | New versions in R1 |
| 4 | Vector search with filters across many companies | Next phase: split the index by company |
| 5 | Rule-based routing as question types grow | Model router in R1 |
| 6 | Ingestion as a single process | Next phase: queues and several workers |

**Why filters make vector search harder.** The index finds near neighbours first and applies filters afterwards. If only 1 chunk in 500 belongs to the right company, most neighbours are thrown away and few remain. Splitting the index by company avoids this.

### 18.3 More users

The API holds no state between requests, so several copies can run side by side. The database and model servers are shared, and the LLM is likely to be the limit. How many requests the system can serve is **to be measured** in the cloud step.

---

## 19. What is kept, changed and new

This section maps the design to files in the repository. Paths for new parts are proposals.

| Part | Path | State | What happens |
|---|---|---|---|
| Download, facts, prices, press releases | `backend/src/us_rag/ingest/edgar.py`, `backfill.py`, `facts_load.py`, `prices.py`, `headline.py` | Kept | No change |
| Section extraction and audit | `ingest/narrative.py`, `ingest/section_audit.py` | Kept | Reused for every chunk set |
| Chunking and embedding | `ingest/narrative.py` | Changed | Several chunk sets, real tokenizer, gateway embedder |
| Date rule, calendars, company names | `store/asof.py`, `fiscal.py`, `entities.py` | Kept | No change |
| Numbers engine | `query/metrics.py` | Changed | Confirmed defects fixed |
| Router | `query/router.py` | Changed | Multi-step rules; second version |
| Search | `query/retrieve.py` | Changed | Becomes the search stage; current functions kept for the gates |
| Answer pipeline | `query/generate.py` | Changed | `answer()` kept as an entry point; logic moves into stages |
| Verifier | `query/verify.py` | Changed | Gains checks on written text |
| Evaluation | `eval/` | Changed | New metrics, runner, judge; existing scoring kept |
| Environment loader | `env.py` | Changed | Reads `.env.dev` |
| Database changes | `backend/db/migrations/` | New files | Added after `003_metrics.sql`; old files untouched |
| Text-lane stages | `query/stages/` | New | One module per stage |
| Agent and tools | `agent/` | New | Loop, action parser, tools |
| Model gateway | `models/` | New | Three interfaces and stand-ins |
| API and MCP server | `serve/` | New | The folder exists as an empty placeholder |
| Configurations | `configurations.yaml` | New | Named version choices |
| Application container | `docker-compose.yml`, a Dockerfile | Changed, new | Adds the application beside the database |
| Existing gates | `backend/gates/phase_00.py` to `phase_05.py` | Kept | Must stay as green as they are now |
| R1 gate | `backend/gates/` | New | See section 20 |
| Question sets | `golden/` | New files | Existing files keep their questions |
| Project Explorer (static site) | `frontend/`, parked on branch `px1/sources-preview` | Kept, parked | May later present this design |

Shortened paths are inside `backend/src/us_rag/`.

---

## 20. Build and test approach

This section explains how the system is built safely when the owner does not review code. It also states what to expect on 26 December and what is cut first.

### 20.1 Order of work

1. This HLD, reviewed by the owner.
2. ADR-0025, the roadmap update and the LLDs.
3. Documentation for the build.
4. Agents build all parts.
5. The cloud step, from 26 December 2026.
6. Evaluation runs continue afterwards.

### 20.2 How quality is protected

| Measure | What it does |
|---|---|
| Tests before code | Each behaviour starts as a failing test |
| One new gate | Runs the whole pipeline with stand-in models and small fixture data. No network or GPU |
| Existing gates | Keep passing. Gates 2 and 3 still contain items only the owner can close |
| Independent review | A separate reviewing agent checks the work against this document |
| Results report | Shows outcomes in a form the owner can judge |
| Learning documents | Written after the build, one per part, in plain language |

**The gate should cover** each lane; the no-LLM mode; a leak attempt with a future document; a draft with an invented number; a false citation; an agent that never finishes; an unreadable agent reply; and a model that times out.

**Two practical points about gates.** The script that runs all gates finds only files named `phase_*.py`, so the R1 gate must match that name or the script must change. The script also stops at the first failure, and gate 2 is red because of open owner tasks, so the R1 gate needs its own command and its own line in CI.

### 20.3 What should exist on 26 December

| Item | Expected |
|---|---|
| All lanes and stages, API, tracing, configurations | Built, passing the R1 gate |
| Confirmed numbers-lane defects | Fixed |
| Chunk sets | Built, if embedding time on the GPU server allows |
| Results table | Layout ready; rows filled as runs complete |
| Judge scores | Later, after the owner has graded about 20 answers |
| Owner's 159-item check | Still open, so numbers-lane scores stay provisional |

The time available is short. If the build falls behind, the cut order below applies, and evaluation is never replaced by claims.

### 20.4 Cut order if time runs short

1. GraphRAG example.
2. MCP server.
3. Proposed next: draft-answer search (HyDE) and the optional LLM-based groundedness check.
4. Proposed next: the model-based router.

**Never cut:** the as-of filter, number and citation checks, tracing, the no-LLM mode, and the baseline row. Without these, the rest cannot be trusted or measured.

---

## 21. Next phase

This section lists what is deliberately left out, and what would make each item worth building. These topics are understood and documented, not forgotten.

| Topic | What it is | When it becomes worthwhile |
|---|---|---|
| Caching | Reuse answers or question embeddings. The key must include the as-of date, configuration and data version | Repeated questions, or measured slowness |
| Vector index scaling | Split by company, store vectors with less precise, smaller numbers (quantisation), tune filtered search | Hundreds of companies |
| Ingestion queues and schedules | Pick up new filings automatically, with several workers | The collection must stay current |
| Access control | Logins and permissions | Anyone else uses the service |
| Streaming answers | Show text as it is written. This conflicts with checking before showing, so it needs design | Users wait too long |
| Live monitoring and feedback | Dashboards, alerts, user ratings | The service runs continuously |
| Embedder fine-tuning | Train it on generated questions | Search stops improving by other means |
| Tables in filings | Read tables as tables, not as plain text | Questions need table detail beyond tagged facts |
| Follow-up questions | Remember the conversation, as in "and for Costco?" | Interactive use |
| Segment numbers | Exact figures for business units, now answered from text | Segment questions need exact values |
| Trace export | Send traces to Langfuse or OpenTelemetry | Several people inspect traces |

---

## 22. Risks, open questions and items to verify

This section lists what could go wrong and what is not known. Nothing here should be treated as settled.

### 22.1 Risks

| Risk | Effect | Response |
|---|---|---|
| Too much scope for the time available | Many half-finished parts | Cut order in section 20.4 |
| Question sets too small to show differences | Wrong conclusions | Question-by-question comparison; counts always shown |
| Gemma breaks the action format | Agent fails often | Error message and retry; review the format |
| Number check rejects correct answers | Too many abstentions | Record the rate; refine with tests |
| Judge is unreliable | Misleading quality scores | Calibration before quoting |
| GPU server or tunnel unavailable | Text and agent lanes stop | Numbers lane still works; cloud plan decides hosting |
| Answer key contains errors | Scores mean little | Owner's check; scores stay provisional |
| Owner sees too little of the internals | Learning goal missed | Learning documents and readable traces |

### 22.2 Open questions

| # | Question | Decided by |
|---|---|---|
| 1 | Which Gemma version and size? This also sets the token budget | Owner, given the GPU server |
| 2 | Which software serves each model? | LLD |
| 3 | One chunk table or one per set? | LLD |
| 4 | Sizes of parent and child passages? | LLD |
| 5 | Should comparisons be split by company without an LLM, since the router already knows the companies? | LLD |
| 6 | Should fiscal 2023 calendar rows be added, so growth over more years works? | Owner; this touches ingestion, which R1 keeps unchanged |
| 7 | Where do the models run in the cloud, and on ECS or Kubernetes? | Cloud step |
| 8 | Who writes the route labels, and how are they checked? | Owner |

### 22.3 Items to verify in the LLD

Where a public page was read on 23 December 2026, the finding is noted. It is still to be confirmed on our own setup.

| # | Item | What we know so far |
|---|---|---|
| V1 | Does the chosen model server expose bge-m3's sparse vectors? | The model can produce them. vLLM's documentation describes this with a special setting; the other candidates are unclear (section 11.15) |
| V2 | Which pgvector version is in our Docker image, and does it support sparse vectors? | The image tag `pg16` does not fix a pgvector version. pgvector's documentation lists sparse vectors from 0.7.0 |
| V3 | Which pgvector version does the AWS managed database provide? | AWS's page lists 0.7.0 or later from PostgreSQL 16.4, and 0.8.x on newer minor versions |
| V4 | Which PostgreSQL extensions does AWS allow? | We found no BM25 extension in AWS's list for PostgreSQL 16 |
| V5 | How reliably does the chosen Gemma follow the JSON action format? | Unknown; to be measured |
| V6 | Gemini's current free limits and data terms | An earlier ADR recorded 20 requests a day for one model. Limits change |
| V7 | Sparse vector size limits | pgvector's documentation gives 1,000 non-zero entries for an HNSW index. Long chunks must be checked |
| V8 | Does the HNSW index return enough rows with our filters? | See section 8.4.2 |
| V9 | Do the server and in-process embedders give nearly identical vectors? | To be compared on a sample |
| V10 | The reranker server's input limit | Must cover chunks of up to 1,634 tokens plus the question. One candidate server cuts long input silently by default (section 11.15) |
| V11 | Can a container reach the tunnel through `host.docker.internal`? | To be tested on the laptop |
| V12 | Licence terms of the chosen Gemma version | To be read when chosen |

---

## 23. Decision summary

This section lists the decisions that ADR-0025 records.

| # | Decision | Main reason |
|---|---|---|
| 1 | Keep ingestion, database, numbers lane and gates | They work and carry the finance guarantees |
| 2 | Rebuild the text lane as six switchable stages | Each concept can be measured and explained |
| 3 | Add an agent lane that calls the other lanes as tools | Some questions need several steps |
| 4 | Make the LLM and agent optional | The lanes must work independently |
| 5 | Send simple questions straight to a lane; keep the rule router as default | Faster, cheaper and easier to check |
| 6 | Serve models over HTTP from the GPU server | The laptop is too small; matches common practice |
| 7 | Gemma writes, Gemini judges | The judge should differ from the writer |
| 8 | Stay on PostgreSQL with pgvector; avoid extra extensions | One store, and a simple move to the cloud |
| 9 | Plain Python, own JSON action format | Every line can be explained; works with any LLM |
| 10 | Check all numbers and citations in written answers; retry once, then abstain | Closes the known gap |
| 11 | Store several chunk sets; keys use quotes, not chunk IDs | Fair comparison |
| 12 | Trace every question as one JSON line | Failures can be explained |
| 13 | Revive the web API (cut in ADR-0015) | The cloud step and other clients need it |
| 14 | Replace the step order of ADR-0024; drop monitoring | Everything is built first, evaluation follows |
| 15 | Document engineering topics as next phase | Keeps the focus on RAG |

---

## 24. Glossary

This section defines the terms used in this document. A fuller list is in [`docs/learning_docs/glossary.md`](../../learning_docs/glossary.md).

### Finance and data

| Term | Meaning |
|---|---|
| **10-K, 10-Q, 8-K** | Annual report, quarterly report, and event announcement filed with the SEC |
| **Accession number** | The SEC's unique ID for one filing |
| **As-of date** | The date whose knowledge is used. Nothing published later may appear |
| **Bitemporal** | Storing two times: the period a fact describes, and when it became known |
| **EDGAR** | The SEC's public website of filings |
| **Fact** | One tagged number from a filing |
| **Fiscal year** | A company's own accounting year. Microsoft's fiscal 2025 ended in June 2025 |
| **Look-ahead** | The error of using information from after the as-of date |
| **MD&A** | Management's discussion and analysis: the section where a company explains its results |
| **Restatement** | A company's official revision of an earlier number |
| **SEC** | The US regulator of stock markets |
| **XBRL** | The format in which companies tag their numbers for computers |

### Search and RAG

| Term | Meaning |
|---|---|
| **BM25** | The standard keyword-ranking formula in search engines |
| **Chunk, chunk set** | A passage used for search; a complete set of passages cut in one particular way |
| **Cosine distance** | A measure of how different the directions of two vectors are |
| **Cross-encoder** | A model that reads a question and a passage together to score relevance |
| **Dense vector** | An embedding in which every position holds a value |
| **Embedding, embedder** | Numbers representing a text's meaning; the model that produces them |
| **GraphRAG** | Answering from a map of things and their relationships |
| **Grounded** | Supported by the supplied sources |
| **HNSW** | An index that finds similar vectors quickly without checking all of them |
| **Hybrid search** | Meaning search and keyword search combined |
| **HyDE** | Searching with an imagined answer in place of the question |
| **Multi-query** | Searching with several phrasings of one question |
| **Parent-child retrieval** | Searching small pieces, then reading the larger passage around them |
| **pgvector** | The PostgreSQL extension that stores and searches vectors |
| **Query decomposition** | Splitting one question into several searches |
| **RAG** | Retrieval-augmented generation: find sources, then write from them |
| **Reranker** | A slower, more accurate model that re-orders the best results |
| **RRF** | Reciprocal rank fusion: combining lists by position |
| **Sparse vector** | A vector that is mostly zeros, with a weight for each important word |

### Models and agents

| Term | Meaning |
|---|---|
| **Agent** | An LLM that chooses tools step by step to reach an answer |
| **Gemma, Gemini** | Google's open models, which can be self-hosted; Google's hosted model service |
| **Judge** | A model that grades answers |
| **LLM** | Large language model |
| **MCP** | Model Context Protocol: an open standard for offering tools to LLM applications |
| **Prompt injection** | Text that tries to give a model unwanted instructions |
| **Token** | The unit a model reads; roughly three-quarters of a word |
| **Tool** | A function an LLM may ask our code to run |

### Evaluation

| Term | Meaning |
|---|---|
| **Answer-hit@k** | Whether one of the top k chunks contains the exact quoted answer |
| **Baseline** | The plain version that others are compared with |
| **Calibration** | Checking the judge against human grades |
| **Faithfulness** | Whether every claim is supported by the sources |
| **Golden bank** | The fixed set of test questions with known answers |
| **MRR** | Mean reciprocal rank: how high the first right result appears |
| **nDCG@10** | A score that rewards placing right results near the top |
| **p50, p95** | The middle value; the value 95% of cases stay under |
| **Provisional** | Measured against an answer key no person has confirmed |
| **Recall@10** | The share of right results found in the top ten |

### Project and engineering

| Term | Meaning |
|---|---|
| **Abstain, refuse, clarify** | Decline for lack of support; decline as out of scope; ask for detail |
| **ADR** | Architecture decision record |
| **CI** | Automatic checks run on every proposed change |
| **Configuration** | A named choice of one version for every stage |
| **ECS, Kubernetes** | Two systems for running containers in the cloud |
| **Fixture** | A frozen input file used by tests |
| **Gate** | A script that proves a build step still works |
| **HLD, LLD** | High-level design; low-level design |
| **Lane** | One complete path from question to answer |
| **M0** | The first working version of the project |
| **R1, L1 to L5** | This redesign; the earlier planned steps it reorganises |
| **SSH tunnel** | An encrypted connection that brings a remote port to the laptop |
| **Stand-in** | A fake model with fixed replies, used in tests |
| **Strict mode** | An evaluation setting in which any fallback is an error |
| **Trace** | The complete record of one question |
