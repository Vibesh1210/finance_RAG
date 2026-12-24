# ADR-0025: R1: a text lane of switchable stages, an agent lane, and building before measuring

| | |
|---|---|
| **Status** | Accepted; built 2026-12-24. **Amended by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):** decision 13, how the judge is tested |
| **Date** | 2026-12-23 (rewritten 2026-12-24 to match what was built) |
| **Type** | Architecture and scope |

## Context

A **lane** is one complete path from question to answer. Until December 2026 there were two: the
numbers lane (exact database lookups) and the text lane (search the filings, then write). The text lane
had clear gaps: weak keyword search, no reranker (a slower model that re-orders the best results), chunk
sizes that nobody had tested, no check of numbers in written answers, and no record of what happened.

The plan was to work through these in five learning steps, L1 to L5, one after the other. On 23 December
2026 the owner changed it: keep the foundation, rebuild the text lane, add an agent, build everything
first and measure afterwards, then move to the cloud. In the owner's words: "everything should exist as
build and evals we will keep on doing later."

## Decision

The rebuild is one step, called **R1**.

**What is kept and what is rebuilt**

| # | Decision | Reason |
|---|---|---|
| 1 | Keep ingestion, the database, the numbers lane and the gates (scripts that prove the system keeps its promises). In the numbers lane, correct confirmed defects only | They work, and they carry the finance guarantees |
| 2 | Build the text lane as six stages: rewrite, search, rerank, context, generate, check. Each has several versions, chosen by a named configuration | Each technique can be switched, measured and explained by itself |
| 3 | Add an agent lane: an LLM (large language model) plans and calls the other two lanes as tools, in at most 6 steps by default | Some questions need several steps |
| 4 | Make the LLM and the agent optional. Without an LLM, the numbers lane works and the text lane returns passages with their sources | The lanes must work independently |
| 5 | Send simple questions straight to one lane. Rules choose it by default (ADR-0014) | Faster, cheaper and easier to check |

**Models and technology**

| # | Decision | Reason |
|---|---|---|
| 6 | The embedder (text to vectors), the reranker and the LLM can run on a server and be called over HTTP. Settings live in `.env.dev`. The embedder and the reranker can also run inside our process | The laptop has too little memory for all three |
| 7 | Gemma is planned to write the answers, and a different model grades them. That was Gemini; since [ADR-0031](ADR-0031-claude-code-as-judge-and-question-writer.md) it is a Claude Code agent | A model tends to be lenient with its own writing |
| 8 | PostgreSQL with pgvector stays the only database | Facts, dates and vectors stay in one store |
| 9 | Plain Python, and our own small JSON format for the agent's actions | Every line can be explained, and it works with any LLM that can write JSON |

**Trust and measurement**

| # | Decision | Reason |
|---|---|---|
| 10 | Check every number and citation in a written answer. If the check fails, try once more, then abstain | An invented number looks like a right one |
| 11 | Keep several chunk sets side by side: `standard`, `small` and `parent_child`. Answer keys name the filing, the section and a quote, never a chunk number | One key can score every way of cutting the text |
| 12 | Record every question as one line of JSON, called a trace | A failure can be explained from its record |
| 13 | The judge (the model that grades answers) never grades numbers, which code checks. It runs as a separate command. Its scores do not count until it has found enough planted mistakes (ADR-0032; at first: until compared with about 20 answers graded by the owner) | A grader has to be tested before it is trusted |

**Scope**

| # | Decision | Reason |
|---|---|---|
| 14 | Build a web API (`POST /query`, `GET /health`) and an MCP server (a standard way to offer our tools to other LLM applications) | Other programs and the cloud step need them |
| 15 | Build a small graph of suppliers, customers and competitors, off by default | Shows when a graph helps |
| 16 | Do not build monitoring of new filings. Leave caching, queues, logins and live dashboards for later | Keeps the work on RAG and its evaluation |

## Consequences

- The hard rules did not change: periods are looked up, facts are append-only, no LLM calculates, and
  nothing newer than the question's date is used.
- R1 has its own gate, `make gate-r1`, which uses stand-in models and small saved data.
- A new version becomes the default only when a measured result supports it. Until then the
  configuration `today` keeps the earlier search. The check stage is always on.
- Several versions exist without a measured benefit. [`status.md`](../status.md) and
  the [results](../../evaluation_results/report.md) say which.
- The API has no login, so it must stay on the laptop until access control exists.
- The move to the cloud needs its own ADR, which must also revisit ADR-0021.
- The demo page became step UI1 (ADR-0029), and E2 a part of step EV1 (ADR-0028). E3 (ADR-0021) has no place in
  the order; the owner decides.

The parts are described in the [high-level design](../hld.md). The contracts agreed before building are in
[`R1_lld.md`](../archive/R1_lld.md).
