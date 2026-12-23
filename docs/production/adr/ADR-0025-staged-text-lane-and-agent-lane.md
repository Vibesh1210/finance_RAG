# ADR-0025: R1: rebuild the text lane as switchable stages, add an agent lane, build before evaluating

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-12-23 (written down 2026-12-24) |
| **Type** | Scope |

## Context

ADR-0024 set the order: finish M0 (the first working version), then the learning steps
L1 to L5 one at a time: tracing and answer grading, chunking, reranking, a graph example,
monitoring. By 2026-12-23 the ingestion fixes (step I1) were merged and none of L1 to L5
had started.

On 2026-12-23 the owner changed the approach, in conversation:

- On the reason: "I am learning to build scaleable industrial level RAG and I am not
  really happy with this project right now."
- On the order: design first (one architecture, then the detailed designs and
  documentation), "then spin up agent and build it", then "move it to cloud from 26th
  night slowly slowly".
- On the scope: "keep the foundation and rebuild the text lane."
- On the agent lane: "that agent approach I like it. lets go in that way only."
- On monitoring: "rather than monitoring we will focus of evals".
- On running without an LLM (large language model, a model that reads and writes text):
  "in case LLM is not present make it confiurable so that both the lane work
  indeppednetly rather than agentic rag".
- On build and evaluation: "everything should exist as build and evals we will keep on
  doing later."

A **lane** is one complete path from question to answer. Today there are two: the numbers
lane (exact database lookups) and the text lane (search the filings, then write). The
review behind this change found gaps in the text lane: keyword search barely works, there
is no reranker (a slower model that re-orders the best results), chunk sizes were never
tested, numbers in written answers are unchecked, and there is no trace of what happened.

The approved design is the high-level design (HLD, the document that shows the parts and
how they fit): [`R1_target_hld.md`](../../implementation/current/R1_target_hld.md). This
record holds the decisions and their reasons; the HLD holds the detail.

## Decision

The next step is **R1**, which replaces the L1-to-L5 sequence. It makes fifteen decisions,
numbered as in HLD §23.

**What is kept and what is rebuilt**

| # | Decision | Reason |
|---|---|---|
| 1 | Keep ingestion, the database, the numbers lane and the gates (the scripts that prove a build step still works). In the numbers lane, only confirmed defects are fixed | They work, and they carry the finance guarantees |
| 2 | Rebuild the text lane as six stages: rewrite, search, rerank, context, generate, check. Each has several versions, chosen by a named configuration | Each concept can be switched, measured and explained by itself |
| 3 | Add an agent lane: an LLM plans, and calls the other two lanes as tools, in at most 6 steps by default | Some questions need several steps, such as "why did the margin change?" |
| 4 | Make the LLM and the agent optional. With no LLM, the numbers lane works, the text lane returns the best passages with citations, and the agent is off | The lanes must work independently |
| 5 | Send simple questions straight to one lane, and keep the rule-based router as the default. A model-based router is a second version to compare | Faster, cheaper and easier to check |

**Models and technology**

| # | Decision | Reason |
|---|---|---|
| 6 | Run the embedder (text to vectors), the reranker and the LLM on the owner's GPU server and call them over HTTP. Locally they are reached through an SSH tunnel (an encrypted connection that makes a remote port appear on the laptop) as `localhost` addresses, set in `.env.dev` | The laptop has too little memory for three models, and this matches common practice |
| 7 | Gemma writes the answers; Gemini grades them | A model tends to be lenient with its own writing, so the judge should be a different one. Both come from Google, so the independence is only partial |
| 8 | Stay on PostgreSQL with pgvector as the only database, and avoid extra extensions | Facts, dates and vectors stay in one store, and the move to the cloud is simple |
| 9 | Write it in plain Python, with our own small JSON format for agent actions | Every line can be explained, and it works with any LLM that can write JSON |

**Trust and measurement**

| # | Decision | Reason |
|---|---|---|
| 10 | Check every number and citation in a written answer. If the check fails, retry once, then abstain (decline to answer, with the reason) | Closes the known gap: today, code checks numbers only in the numbers lane |
| 11 | Store several chunk sets side by side (standard, small, parent-child). Answer keys name the filing, section and a quote, never a chunk ID | One key can score every way of cutting the text fairly |
| 12 | Record every question as one line of JSON, called a trace | A failure can be explained from its record, without guessing |

**Scope and order**

| # | Decision | Reason |
|---|---|---|
| 13 | Bring back the web API (`POST /query`, `GET /health`) | The cloud step and other programs need it |
| 14 | Replace the step order of ADR-0024 and drop monitoring (L5). The order is now: design, build, cloud step, with evaluation runs continuing afterwards | Everything is built first; evaluation takes monitoring's place |
| 15 | Describe engineering topics such as caching, queues, logins and live monitoring as a next phase (HLD §21), and do not build them now | Keeps the focus on RAG |

**How the work is done.** Agents build R1 on the branch `r1/target-design`, starting
2026-12-24. On that day the owner also said that the agents may make local commits without
waiting for approval. That covers local commits only. Changes still reach `main` by pull
request with the CI checks green (ADR-0021).

### Earlier records this changes

| Record | What it said | What changes |
|---|---|---|
| ADR-0024 | M0 sign-off and B1 (the answer-path fixes), then L1 to L5 in order, then the showcases, E2 and E3 | **Order superseded.** B1's fixes and the content of L1 to L4 are built together as R1. L5 is dropped. The pull-request workflow it kept still stands |
| ADR-0015 | Cut the web API and the multi-hop agent; chose a monitoring proof of concept | **Amended.** The API and an agent are brought back; monitoring is dropped. Its other cuts stand: embedder fine-tuning, news and conversation, real-time market data, full hardening |
| ADR-0016 | L2: a quote-level answer key and a chunk-size experiment | **Amended.** Both are kept, inside R1. The roadmap's four variants become three chunk sets; "larger" and "no overlap" are dropped |
| ADR-0017 | Added the LLM judge; considered an agent proof of concept and did not add it | **Amended.** The agent is added. The judge and its rules are kept, including calibration on about 20 hand-graded answers before any score is quoted |
| ADR-0008 | Every model call defaults to Gemini's free tier | **Amended.** Gemini becomes the judge and Gemma writes. Press-release extraction still uses Gemini. The zero-cost aim stands |
| ADR-0006 | A plain-language explanation before each step is built, and a walkthrough after | **Amended for R1, timing only.** The learning documents are written after the build, one per part (HLD §20.2) |

ADR-0014 (the rule-based router) is not replaced: the rules stay the default, and the
model-based router uses the interface that record left open for it.

### What stays the same

- **The hard rules.** Fiscal periods are looked up, never calculated (U8). Facts are
  append-only (U11). No LLM does arithmetic. The SEC rate limiter and identifying header
  stay. CI (the automatic checks on GitHub) uses only saved test files.
- **The existing gates.** They must stay as green as they are now. Gates 2 and 3 are red
  only because of checks that are the owner's to do.
- **The M0 sign-off.** The owner's 159-item check of the answer key is still open, at 0 of
  159. Until it is done, numbers-lane scores stay provisional and must not be quoted.

## Consequences

- R1 gets one new gate, which runs the whole pipeline on stand-in models and small saved
  data. It needs its own command and its own line in CI, because the script that runs all
  gates stops at the first failure, and gate 2 is red (HLD §20.2).
- A version becomes the default only when its measured result justifies it. Until then the
  default keeps today's search choices. The check stage is always on.
- Until evaluation runs are complete, stages will exist without a measured benefit. An
  empty results table counts as a failure of R1, even if the software runs (HLD §4.4).
- Text questions now depend on the GPU server and the tunnel. If they are down, the
  numbers lane still works and text questions get a clear error.
- The API has no login, so it must stay on the laptop until access control exists.
- The scope is large for the time available. If time runs short, parts are cut in this
  order (HLD §20.4):
  1. the GraphRAG example (answering from a small map of relationships);
  2. the MCP server (an open standard for offering our tools to other LLM applications);
  3. proposed next: HyDE (searching with an imagined answer) and the optional LLM-based
     check that each claim is supported;
  4. proposed next: the model-based router.
- **Never cut:** the as-of filter (nothing published after the question's date is used),
  the number and citation checks, tracing, the no-LLM mode, and the baseline row of the
  results table. Without these, the rest cannot be trusted or measured.
- The cloud step needs its own ADR. It must also revisit ADR-0021, which put hosting,
  Kubernetes and infrastructure-as-code out of scope.

### Open questions

From HLD §22.2, these are the owner's to answer:

1. Which Gemma version and size? This also sets how much text the LLM can be given.
2. Should fiscal 2023 calendar rows be added, so that growth over more years works? This
   touches ingestion, which R1 otherwise leaves unchanged.
3. Who writes the route labels (the correct lane for each test question), and how are they
   checked?

Where the models run in the cloud, and on which platform (ECS or Kubernetes), is left to
the cloud step. The remaining questions in §22.2 are settled in the low-level design (LLD,
the detailed design of each part).

This change also leaves two things without a place, and the HLD does not give them one:

- **Showcases 1 and 2, E2 and E3** (the README, the demo, evaluation gates in CI, and
  releases) were scheduled "after L5", which no longer exists. The owner has not set a new
  position for them.
- **Financial-statement notes** were to be reconsidered in L2 (ADR-0023). They stay
  unextracted, and R1 does not plan that review.
