# Learning roadmap — beyond M0

*This file says WHICH work is committed, in WHAT order, and what each step must deliver.
**The current step is R1: built, with a few items open** (decided 2026-12-23,
[ADR-0025](../production/adr/ADR-0025-staged-text-lane-and-agent-lane.md)). An ADR
(architecture decision record) is a short numbered note holding one decision and its
reasons.*

*History: learning roadmap decided 2026-08-13 (ADR-0015, replacing the "stop at M0"
commitment of ADR-0009); chunking evaluation added as L2 on 2026-09-17 (ADR-0016); answer
grading, README and demo page added 2026-09-17 (ADR-0017); order changed 2026-10-24
(ADR-0024) and again on 2026-12-23 (ADR-0025). The earlier order is kept below, marked as
superseded. How the system is built today: `docs/production/`. Original design intent (the
`§` numbers in older steps): `docs/implementation/archive/design_us.md`.*

## At a glance

| Order | Step | Build | Done when |
|---|---|---|---|
| ✅ | **M0** (first working version), **E1** (branches and automatic checks), **I1** (ingestion quality) | Built | See [status.md](status.md) |
| **Now** | **R1** — staged text lane and agent lane | The text lane as six switchable stages, an agent lane, a web API, traces, and the known numbers-lane fixes | The [R1 definition of done](#definition-of-done-for-r1) is met. Built on 2026-12-24; all its boxes are ticked, and six configurations are still to be measured |
| Next, from 26 December 2026 | **Cloud step** | Move the system to the cloud, a little at a time | Set in its own plan and ADR |
| Continuing | **Evaluation runs** | Fill the results table, one row per configuration | Every planned row is measured |
| Yours, any time | **M0 sign-off** | Check the answer key against the filings ([checklist](m0_signoff_checklist.md), 159 items) | Every item is ticked. Until then, scores stay provisional |

## R1 — staged text lane and agent lane *(current step)*

The short specification. The design is the authority on detail:

| Document | What it holds |
|---|---|
| [R1_target_hld.md](current/R1_target_hld.md) | The approved high-level design (HLD): the parts and how they work together |
| [R1_lld.md](current/R1_lld.md) | The low-level design (LLD): tables, function signatures and edge cases |
| [R1_build_plan.md](current/R1_build_plan.md) | The build plan: who built what, and how it was checked |
| [production/02_hld.md](../production/02_hld.md) | The system as it was built |

**Goal.** Cover the main RAG concepts used in industry, each one built, measured and
explainable by the owner, without weakening the finance guarantees. RAG
(retrieval-augmented generation) means finding the relevant source text first, then
writing an answer from it.

**The picture.** A lane is one complete path from question to answer.

```
                    ┌─► numbers lane   exact database lookup, no model
question ─► router ─┼─► text lane      rewrite → search → rerank → context → generate → check
                    └─► agent lane     an LLM plans, and calls the other two lanes as tools
```

**Build**

- **Keep** ingestion, the database, the numbers lane and the existing gates (a gate is a
  script that proves a build step still works).
- **Text lane:** six stages, each with several versions. A named configuration picks one
  version per stage.
- **Agent lane:** at most 6 steps by default. Code sets the as-of date and does all the
  arithmetic.
- **Optional LLM:** with no LLM (large language model), the numbers lane works, the text
  lane returns passages with citations, and the agent is off.
- **Models over HTTP** from the owner's GPU server, reached through an SSH tunnel: the
  embedder, the reranker, and Gemma as the LLM. Local settings live in `.env.dev`.
- **Three chunk sets:** standard, small, and parent-child.
- **Web API** (`POST /query`, `GET /health`), and **a trace** (one JSON line) per question.
- **Numbers-lane fixes:** the confirmed defects that were step B1, each starting from a
  failing test.
- **Evaluation runner and results table**, with Gemini as the judge of written answers.
- **Two small extras, cut first if time is short:** a GraphRAG example and an MCP server
  (a standard way to offer our tools to other LLM applications).

**Not in R1:** live monitoring, caching, queues, logins and streaming answers. They are
described as a next phase in HLD §21.

**Cut order if time runs short** (HLD §20.4)

1. GraphRAG example.
2. MCP server.
3. Proposed next: draft-answer search (HyDE) and the optional LLM-based support check.
4. Proposed next: the model-based router.

**Never cut:** the as-of filter, the number and citation checks, tracing, the no-LLM mode,
and the baseline row of the results table.

### Definition of done for R1

What should exist on 26 December 2026 (HLD §20.3). State on 24 December; details in
[status.md](status.md):

- [x] All lanes and stages, the API, tracing and configurations are built and pass the R1
      gate. Anything cut follows the order above and is recorded. *Nothing was cut. The agent
      has run with a real LLM in one trial of two questions only; no results row.*
- [x] The confirmed numbers-lane defects are fixed. *A later review found further
      phrasings; they are fixed too (commit `f74139f`). status.md lists what is open.*
- [x] The chunk sets are built, if embedding time on the GPU server allows. *`standard`, `small`
      and `parent_child` are complete, built on the laptop. No set has sparse vectors yet.*
- [x] The results table has its layout ready. Rows are filled as runs complete. *11 of 17
      configurations have a row on at least one question set.*

Two things are expected to be open on that date, and do not hold R1 back:

- **Judge scores** come later, after the owner has graded about 20 answers by hand.
- **The owner's 159-item check** is still open, so numbers-lane scores stay provisional.

The general [definition of done](#definition-of-done--every-step) at the end of this file
also applies, with three differences for R1 (HLD §20.2):

- Its gate has its own command and its own line in CI, because the script that runs all
  gates stops at gate 2, which is red on the owner's open items.
- For the same reason, the earlier gates must stay as green as they were when R1 started.
  Gates 2 and 3 cannot be fully green until the owner's items are closed.
- Its learning documents are written after the build, one per part, with no brief
  beforehand.

## Cloud step *(after R1, from 26 December 2026)*

The owner's plan is to move the system to the cloud gradually, starting on the night of 26
December. The draft is
[`RAG_AWS_Deployment_Plan.md`](../../cloud_migration/RAG_AWS_Deployment_Plan.md): a
container service behind a load balancer, a managed PostgreSQL database, and secrets kept
in a vault. It was written before R1, so parts of it need updating first; HLD §15.2 lists
them. Still open:

- where the embedder, the reranker and the LLM run in the cloud;
- the platform, ECS or Kubernetes;
- the cost estimate, which does not include GPU hosting.

The no-LLM mode gives this step a working system even before model hosting is settled. The
step needs its own ADR, because ADR-0021 put hosting out of scope.

## Where the earlier steps went

| Earlier step | Now |
|---|---|
| M0 sign-off | Still open, and still the owner's. It no longer comes before the build |
| B1 — answer-path fixes | Inside R1 |
| L1 — tracing, cost, answer grading | Inside R1. Judge scores wait for the hand grades |
| L2 — chunking evaluation | Inside R1, with three chunk sets instead of four variants |
| L3 — reranker | Inside R1, as stage 3 of the text lane |
| L4 — GraphRAG example | Inside R1, small, and first to be cut |
| L5 — monitoring | **Dropped.** Evaluation takes its place |
| Showcase 1 and 2, E2, E3 | **No position set.** They were due "after L5"; the owner has not yet placed them in the new order |

---

# Earlier plan (superseded by ADR-0025)

*Kept as history. The order below no longer applies. The step descriptions still explain
the ideas behind L1 to L4, but where they differ from the R1 design, the R1 design wins.
The [E-track](#e-track--engineering-foundation-adr-0021) workflow and the
[definition of done](#definition-of-done--every-step) at the end still apply.*

## The earlier order at a glance

| Step | Build | Done when |
|---|---|---|
| **M0 sign-off** | Verification checklist (`docs/implementation/m0_signoff_checklist.md`) + Tiingo key | Golden bank frozen, baselines recorded, `v0.1.0` tagged |
| **E1** Branches + CI ✅ | Pull-request workflow; four-job CI (lint, unit, integration, secrets); `main` protected | A pull request shows four green checks; a red one blocks merging |
| **I1** Ingestion quality ✅ | Fix the caption-fallback section boundaries (JPM, DE, XOM); audit every filing; rebuild only the affected filings (ADR-0023) | Gate 2 check 4b passes on every 10-K/10-Q |
| **B1** Answer-path fixes (finishes M0, with the sign-off) | Fix the defects in `docs/production/lld/answering.md` §6 (margin as "$0 million", "growth" answered as revenue, year-to-date under a quarter label, …) | Each defect has a failing test first, now green |
| **L1** Observability + cost + answer grading | A trace per question; a quality-and-cost report; an LLM judge for text answers, checked against hand-graded answers | Report shows quality (incl. answer faithfulness) *and* time/tokens/cost per stage |
| **L2** Chunking eval | A quote-level answer key + a side-by-side chunk-size experiment | Comparison table + written keep/change decision |
| **L3** Reranker | Cross-encoder over fused top-20 → top-8, on/off flag | On/off comparison (both answer-key levels) + go/no-go |
| **L4** GraphRAG POC | Small company-relationship graph, source quote on every edge | One relationship question answered with edge citations |
| **L5** Monitoring POC | Watchlist + alerts from the daily 8-K feed | Alerts deduplicated, cited, scored for precision/recall |
| **Showcase 1** README | Rewrite `README.md`: the problem, a diagram, results from M0 and L1–L5, key design choices, how to run | A stranger understands the project in ~2 minutes without running it |
| **Showcase 2** Demo page + video | Local demo page over `answer()` (answer, sources, trace) + a ~2-minute video in the README | A reviewer sees it working without installing anything |
| **E2** Eval gates in CI | Frozen DB snapshot (DVC) + pre-computed question embeddings; gates 3–5 run on every pull request | A change that lowers recall or leaks future data cannot merge |
| **E3** Releases | Docker image built and published per tagged release | `v0.x` tags produce an image |

**Standing rule:** every L's exit records its results (the numbers and the run that produced
them) in its completed plan; Showcase 1 gathers them into the README after L5 (ADR-0024).

## Why this exists

The project has two equal goals: a working system **and** the human learning the domain
(ADR-0006). After M0, the choice of what to build next is now driven by **learning
value**, not product completeness. The target skill narrative:

> *"I built a RAG from data ingestion → **chunking** → hybrid retrieval → **reranking** →
> **GraphRAG**, instrumented it for **observability**, and can **evaluate any RAG pipeline
> on performance — including whether its answers stick to the sources — and cost."*

A secondary goal (ADR-0017): the project must be **legible as a portfolio piece**
— a reviewer who won't install anything should still see what it does and how well. That
is what the two Showcase steps are for.

*Changed by ADR-0025: the web API is no longer cut; R1 builds it. The fine-tuning cut
stands.*

Every L item below is RAG-specific and advanced. The two biggest post-M0 phases are
**deliberately cut** because they teach little that transfers to RAG skills:

- **A web API (phase 6's API half)** — that's web engineering, not RAG. Observability is
  learned by instrumenting the pipeline directly (no server needed). *The Showcase 2 demo
  page is not this:* a single local page calling `answer()` directly — no endpoints, cache,
  auth or hosting.
- **Embedder fine-tuning (phase 9)** — a specialized ML loop, and design-optional
  (decision-gated). Skipping it costs nothing on the RAG-skills axis.

Also deferred (not learning-dense enough right now, or cost/infra traps): news +
conversation + conflict-surfacing (phase 7 / part of 8), real-time market data, and the
full production hardening (phase 13).

## Mapping to the existing plan

| Item | Existing phase (subset used) | What we take |
|---|---|---|
| Showcase 1 · README | *New* — not in the original plan | portfolio-grade README with measured results |
| L1 · Observability + cost + answer grading | Phase 6 (minus the API) + *new* answer grading (design §10.1 has no answer-text eval) | per-query tracing, cost/latency accounting, LLM-as-judge faithfulness |
| Showcase 2 · Demo page + video | *New* — not in the original plan; phase 6's API stays cut | local demo page + recorded walkthrough |
| L2 · Chunking eval | *New* — extends Phase 3's eval harness; tests design §4.5's chunk parameters | quote-level answer key + chunk-size experiment |
| L3 · Reranker | Phase 8 (reranker only) | cross-encoder second pass + measured lift |
| L4 · GraphRAG POC | Phase 10 (POC scope) | a small entity/edge graph + one relational answer |
| L5 · Monitoring POC | Phase 12 (POC scope) | daily-filings watchlist alerts, dedup, precision/recall |

## The ordered plan *(order superseded by ADR-0025)*

### Prerequisite — sign off M0 (days)
Run the verification pass (`docs/implementation/m0_signoff_checklist.md`) + add the Tiingo key. This makes
the golden bank **frozen and trustworthy**, which is what lets every "did it improve?"
number below actually mean something. Tag `v0.1.0`.

### L1 — Observability, cost and answer grading *(build this first)*
- **Goal:** see inside your own pipeline, and learn to evaluate a RAG on cost and on the
  quality of its written answers, not just on retrieval.
- **Build — tracing + cost:** instrument `answer()` to emit a trace per query — route +
  confidence, retrieval scores, SQL template + params, verifier verdict, **tokens, latency
  per stage, and a cost estimate**. A small CLI to run the golden bank and roll up
  per-stage cost + quality. No web API.
  - *Trace contract (from original phase 6):* one JSON line per question — question,
    as_of, router decision + confidence + reason, retrieval sets with dense/sparse/RRF
    scores, SQL template + bound parameters, executor results + citations, verifier
    verdicts, model + tokens in/out, latency per stage, cost. **Any eval failure must be
    reproducible from its trace alone.**
  - *Not taken from phase 6:* the API, the answer cache, and the budget alarm (cost is
    ~0 here; the report shows cost instead).
- **Build — answer grading (LLM-as-judge):** today numbers are checked strictly by the
  verifier, but nothing grades the *text* of narrative answers — the M0 gate runs
  model-free. Add a judge that, for each narrative-route golden question:
  1. **Faithfulness:** splits the generated answer into claims and marks each as supported
     or not by the retrieved chunks → a per-answer faithfulness score.
  2. **Relevance:** does the answer address the question that was asked?
  Rules: the judge never grades numbers (the verifier owns those); ideally a **different
  model** from the one that wrote the answer (a model grading its own output is lenient) —
  record which model judged; verdicts and judge token cost go into the trace and L1's
  cost report. The judge makes live model calls, so it runs in the report CLI, **not** in
  the gates (CI stays fixtures-only).
- **Calibrate the judge:** **[HUMAN]** grades ~20 generated answers by hand (supported /
  not supported, answers the question / doesn't) in `golden/judge_calibration_v0.yaml`
  (~1 hr). Report the judge's agreement with the human labels. The judge's scores are
  quoted only once that agreement is recorded; if it's poor, fix the judge prompt first.
- **Learning payoff:** the transferable skill — "evaluate any RAG on performance *and*
  cost," including the standard interview question *"how do you measure hallucination?"*
  — and the habit of testing the grader before trusting it.
- **Honest note:** in this project the dollar cost is ~0 (free-tier Gemini + local models),
  so the interesting axis is **latency / compute budget** and the **methodology**. The
  method is identical when the costs are real. Free-tier rate limits may make a full
  golden-bank judge run slow; that's a cost finding too.
- **Exit:** a trace file per query; a report showing retrieval quality, answer faithfulness
  + relevance, and cost/latency per stage over the golden bank; judge–human agreement
  recorded; results recorded for the README.

### L2 — Chunking evaluation
- **Goal:** learn how chunking choices change what search can find, and measure it at the
  level of the actual answer text — not just "right section."
- **Why it's needed:** today's retrieval eval grades at **(filing, section)** level — the
  harness collapses every returned chunk to its `(accession, section)` key before scoring.
  Any chunk from the right section counts as a hit, even one that doesn't contain the
  answer. So it can't show whether the answer text was retrieved, can't see answers split
  across two chunks, and can compare chunking strategies only coarsely. The current
  parameters (~800 tokens, ~100 overlap — design §4.5) were set in the design and never
  measured; real chunks run up to 1,634 tokens because the chunker's token count is an
  estimate (ADR-0011).
- **Build:**
  1. **Quote-level answer key** — `golden/snippets_v0.yaml`: for each of the 26
     retrieval-scored questions in `factual_v0`, one or more short exact quotes (about a
     sentence) from the gold section that answer it. Drafted by the agent, **[HUMAN]
     confirms each quote** (~1 hr). Additive: the frozen section-level bank is untouched.
     Frozen before any chunking variant is scored.
  2. **Chunk-level metrics** in `eval/`: **answer-hit@k** (share of gold quotes found
     inside at least one top-k chunk, whitespace/case-normalized) and **split answers**
     (gold quotes that no single chunk contains in full).
  3. **Measure first:** re-count the current chunks with the real bge-m3 tokenizer.
  4. **Variants, side by side** (the live `chunks` index and frozen baselines are not
     touched): current ~800/100 · smaller ~400/50 · larger ~1,200/150 · no overlap ~800/0.
     Each is chunked, embedded and searched separately.
- **Learning payoff:** the core chunking trade-off — small chunks match precisely but lose
  context and split answers; large chunks keep context but blur the match and send more
  tokens to the model; overlap reduces split answers at the cost of more chunks.
- **Exit:** one table — variant × section recall@10 · answer-hit@10 · split answers ·
  chunk count · avg tokens sent to generation · embedding time (L1's tooling) — and a
  written keep/change decision as a new ADR. If the chunking changes: re-embed the live
  index, then re-record baselines on it before L3. A change that lowers any frozen
  baseline needs its own ADR (baselines otherwise only ratchet up). Results
  recorded for the README.

### L3 — Reranker (advanced retrieval)
- **Goal:** learn the "slow-but-smart second pass" and how to justify it with numbers.
- **Build:** a cross-encoder reranker (`BAAI/bge-reranker-v2-m3`) over the fused top-20 →
  top-8, behind the existing retrieval interface (a config flag, so it's A/B-able).
  Measured on the chunking L2 settles on.
- **Learning payoff:** measure its **lift** on the frozen golden bank at **both** levels —
  nDCG@8 / recall (section) and answer-hit@8 (quote; catches a better chunk moved up
  *within* a section, which section-level scores can't see) — plus answer faithfulness
  (L1's judge) — **and its cost** (+ latency per query, via L1's tooling) — then decide if
  it's worth it. That decision *is* the skill.
- **Exit:** reranker on/off comparison on the golden bank: quality delta (both levels +
  faithfulness) and latency delta, with a written go/no-go. Results recorded for the README.
- *From original phase 8:* the gate records the nDCG lift as a threshold that then only
  ratchets up. Conversation memory and conflict surfacing (the rest of phase 8) stay cut.

### L4 — GraphRAG POC
- **Goal:** answer a **relational** question that hybrid + SQL structurally cannot.
- **Build (POC scope, not production):** a small entity/edge graph — a handful of real,
  provenance-carrying relationships (e.g. WMT–COST peers, CAT–DE peers, NVDA→hyperscaler
  exposure), seeded/extracted from the filings with the source snippet on each edge. A
  simple traversal that returns the subgraph + evidence.
- **Learning payoff:** *why and when* a graph earns its place; the meta-skill of proving a
  technique is (or isn't) needed on your data.
- **Exit:** one golden "exposure/peer" question answered with edge provenance in the
  citation — something M0 correctly refuses today. Results recorded for the README.
- *From original phase 10:* **decision gate first** — run the 4 graph golden questions
  (F29–F32) through the system; build only for the ones hybrid + SQL genuinely can't
  answer, and write a no-build ADR if none. Rules: the graph stores **no numbers** (any
  metric leg goes through the numbers engine); non-graph golden questions must not regress.
  Neo4j is optional at POC scale — Postgres tables are acceptable.

### L5 — Monitoring POC *(dropped by ADR-0025)*
- **Goal:** the proactive mode + event-driven design + alert quality.
- **Build (POC scope):** a watchlist + a monitor over the **daily filings feed we already
  have** (material 8-Ks by item code), with dedup and cited alerts. **Real-time market data
  is deferred** (licensed/expensive — the cost trap; EOD/filings only).
- **Learning payoff:** event-driven systems, deduplication, and alert **precision/recall**
  (a monitor that cries wolf is worse than none).
- **Exit:** a watchlist produces material, non-duplicate, cited alerts from fixture events,
  scored for precision/recall. Results recorded for the README.
- *From original phase 12:* events come from 8-K **item codes** (2.02 results, 5.02
  officer changes, 1.01 material agreements, 8.01 other); alerts are **exactly-once per
  accession**; alert text passes the verifier (cited, no invented numbers); tested on a
  synthetic 8-K fixture stream (gates stay offline). News monitors stay cut.

### Showcase 1 — README (~1 day)
- **Goal:** the repo explains itself to someone who will only read the front page.
- **Why after L5 (ADR-0024):** written once, with the final numbers from the frozen golden
  bank and every L step. The current README is 18 lines, uses internal codes (U8, U11) and
  still describes the 14-phase plan.
- **Build:** rewrite `README.md` in plain language —
  1. **The problem:** why a naive RAG is dangerous on financial filings (look-ahead,
     restatements, fiscal calendars, LLM arithmetic, meaningless metrics).
  2. **Architecture diagram:** the two lanes (numbers → SQL; text → chunks → hybrid
     search) → router → generation → fact-checker.
  3. **Results table** from the frozen golden bank: fused vs dense vs sparse recall@10,
     quant exact-match, typed-abstention rate, look-ahead leaks, router accuracy, and each
     L step's result (faithfulness, chunking, reranker lift, graph, alert precision/recall).
  4. **Key design choices** and the reason for each, linking into the ADRs (`docs/production/adr/`).
  5. **How to run** (compose, keys, backfill, gates) + what's next (this roadmap).
  Internal codes stay in the deeper docs, glossed if they appear at all.
- **Exit:** README reviewed by the user; every number in it traceable to a gate or eval
  run on the frozen bank.

### Showcase 2 — Demo page + video (~3 days)
- **Goal:** a reviewer sees the system working without installing Postgres, downloading
  SEC filings or embedding 7,033 chunks.
- **Why after L5 (ADR-0024):** recorded once, over the finished system. L1's trace is the
  most distinctive thing to show — it makes the "how" visible, not just the answer.
- **Build:** a single local page (e.g. Streamlit) that calls `answer()` directly: a
  question box + optional as-of date → the answer, its citations (linked to the SEC
  filing), and an expandable trace (route, retrieved chunks with scores, SQL template,
  verifier verdict, time per stage). Include preset example questions that show each
  behaviour: a number with its source, a text answer, a point-in-time question, a JPM
  abstention, a clarifying question, an out-of-scope refusal. **Not hosted** — hosting
  the database and models is the cost trap; the video is what reviewers watch.
- **Video:** a ~2-minute screen recording walking through the preset questions, embedded
  or linked at the top of the README, plus 2–3 screenshots.
- **Exit:** page runs locally against the real corpus; video + screenshots in the README.

## Effort & the honest caveats

- **Rough total: ~8–10 weeks** at a learning pace (vs. ~4–5 months for the full product) —
  because the calendar-burning parts (real-time data, fine-tuning, full hardening) are cut.
  L2 adds roughly a week (re-embedding 7,033 chunks per variant is its slow step); the
  answer grading, README and demo page add roughly another week between them.
- **In hours of the human's time** (Claude builds; the human verifies, grades, decides, and
  does the exercises): roughly **55–70 h** for all eight steps — sign-off 8–12, README 1–2,
  L1 6–8, demo 3–4, L2 6–8, L3 4–6, L4 6–8, L5 5–7, plus 20–30% for things breaking. The
  sign-off is the honest test of this estimate: after the first 20 checklist items,
  multiply the per-item rate by 8.
- **If time is short (~30–40 h):** do sign-off + B1 → L1 → **L3 (reranker)**, then README + demo,
  with chunking left as-is; L2, L4 and L5 become later work (~15–20 h more). Trade-off: if
  chunking is changed afterwards, the reranker numbers must be re-measured.
- **Eval integrity is the one hard dependency:** freeze/verify the golden bank (the M0
  verification) before quoting any chunking/reranker/graph "lift" as a result — in the
  README or anywhere else.
- **Cross-cutting learning goal — "evaluate any RAG":** retrieval and number eval already
  exist (recall@10, MRR, nDCG, exact-match, look-ahead, Phase 3); L1 adds the
  **cost/latency** half and **answer faithfulness**; L2 adds the **quote-level** half; L3
  is the case study that joins them.

## Relationship to the committed record

- **Superseded by ADR-0025 (2026-12-23):** the order above is replaced by R1. The API and an
  agent lane, listed below as not built, are now part of R1; monitoring is dropped.
- Supersedes ADR-0009 (which committed to stopping at M0); amended by ADR-0016 (adds L2,
  renumbers reranker/graph/monitoring to L3–L5) and ADR-0017 (adds answer grading to L1, and the
  Showcase 1 README and Showcase 2 demo page).
- Uses subsets of phases 6, 8, 10, 12, plus the new L2 and the Showcase steps; **does not**
  build the API (phase 6 remainder), sources v2 / conversation / conflicts (phase 7 / part
  of 8), fine-tune (phase 9), multi-hop agentic (phase 11), or full hardening (phase 13).
- The archived design (`archive/design_us.md`) keeps the original intent for each subset;
  `docs/production/` describes what is actually built.

## E-track — engineering foundation (ADR-0021)

*Still in force: the branch and pull-request workflow and the CI checks. Changed by
ADR-0025: B1 is now part of R1, and E2 and E3 have no set position. The cloud step will
revisit the "out of scope" list below in its own ADR.*

Thin on purpose: enough that every change is checked automatically, not a DevOps platform.
Plans live in `docs/implementation/current/` while being built.

- **E1 — branches and CI (before L1).** Trunk-based branches (`<step>/<topic>`), pull
  requests with a definition-of-done template, and one workflow with four jobs: `lint`,
  `unit`, `integration` (Postgres service, database tests, gates 0–1), `secrets`. Tests
  split automatically by the `db_url` fixture. `main` protected by a ruleset.
- **B1 — answer-path fixes (finishes M0, before L1).** The known defects in
  `docs/production/lld/answering.md` §6 — L1 should not measure a system with known
  answer bugs. Each fix starts with a failing test.
- **E2 — evaluation gates in CI (after L5 — ADR-0024).** A frozen database snapshot
  versioned with DVC, plus pre-computed embeddings for the golden questions, so gates 3–5
  (recall ratchet, zero look-ahead, exact numbers) run on every pull request. Until then
  gates 2–5 run locally before each merge.
- **E3 — releases (after L5, with Showcase 2).** A Docker image built and published for each tagged
  release. No hosting.

Out of scope: staging/production environments, Kubernetes, infrastructure-as-code,
monitoring stacks, hosting.

## Definition of done — every step

A step is done when all of these are true (R1's differences are listed in
[its own section](#definition-of-done-for-r1)):

1. **Gate:** its own `backend/gates/<step>.py` passes, wired into `make gate`, and every earlier
   gate still passes.
2. **Plan:** `docs/implementation/current/<step>.md` held the plan while building; on
   completion it moves to `docs/implementation/completed/`.
3. **Production docs:** the LLD for every component it touched is updated (new component →
   new LLD); HLD §8 updated if it changes a design difference.
4. **Decisions:** any deviation or choice is an ADR.
5. **Learning:** the matching `docs/learning_docs/` section is written (brief before
   building, finished after) with its check-yourself questions.
6. **Status:** `docs/implementation/status.md` updated; results recorded for the README
   (Showcase 1 writes them in; its date is open since ADR-0025).
