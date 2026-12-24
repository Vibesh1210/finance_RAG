# Roadmap

*This file says WHICH work is decided, in WHAT order, and what each step must deliver.
**The current step is R1: built, with a few items open** (decided 2026-12-23,
[ADR-0025](../production/adr/ADR-0025-staged-text-lane-and-agent-lane.md)). An ADR
(architecture decision record) is a short numbered note holding one decision and its
reasons. How the system is built today: [`docs/production/`](../production/README.md).
Ideas that are not decided: [future_scope.md](future_scope.md).*

## At a glance

| Order | Step | Build | Done when |
|---|---|---|---|
| ✅ | **M0** (first working version), **E1** (branches and automatic checks), **I1** (ingestion quality) | Built | See [status.md](status.md) |
| **Now** | **R1** — staged text lane and agent lane | The text lane as six switchable stages, an agent lane, a web API, traces, and the known numbers-lane fixes | The [R1 definition of done](#definition-of-done-for-r1) is met. Built on 2026-12-24; all its boxes are ticked, and six configurations are still to be measured. Not pushed yet |
| Next, from 26 December 2026 | **Cloud step** | Move the system to the cloud, a little at a time | Set in its own plan and ADR |
| Continuing | **Evaluation runs** | Fill the results table, one row per configuration | Every planned row is measured |
| Yours, any time | **M0 sign-off** | Check the answer key against the filings ([checklist](m0_signoff_checklist.md), 159 items) | Every item is ticked. Until then, scores stay provisional |

## R1 — staged text lane and agent lane *(current step)*

The short specification. The detail is in these documents:

| Document | What it holds |
|---|---|
| [production/02_hld.md](../production/02_hld.md) | The system as it was built: the parts and how they work together |
| [production/lld/](../production/lld/README.md) | The detail: one page for each component |
| [R1_build_plan.md](completed/R1_build_plan.md) | Who built what, and how it was checked |
| [R1_lld.md](completed/R1_lld.md) | The contracts agreed before building; kept because comments in the code cite it |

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
  embedder and the reranker from our own model server (`make serve-models`), and Gemma as the LLM.
  *The clients and the server are built; none has run on a GPU, and no LLM is hosted.* Local settings
  live in `.env.dev`.
- **Three chunk sets:** standard, small, and parent-child.
- **Web API** (`POST /query`, `GET /health`), and **a trace** (one JSON line) per question.
- **Numbers-lane fixes:** the confirmed defects that were step B1, each starting from a
  failing test.
- **Evaluation runner and results table**, with Gemini as the judge of written answers.
- **Two small extras:** a GraphRAG example and an MCP server
  (a standard way to offer our tools to other LLM applications).

**Not in R1:** live monitoring, caching, queues, logins and streaming answers. They are
described in [future_scope.md](future_scope.md).

**Always on:** the as-of filter, the number and citation checks, tracing, the no-LLM mode,
and the baseline row of the results table.

### Definition of done for R1

What should exist on 26 December 2026. State on 24 December; details in
[status.md](status.md):

- [x] All lanes and stages, the API, tracing and configurations are built and pass the R1
      gate. *Nothing was cut. The agent
      has answered one question with a real LLM, in a trial; no results row.*
- [x] The confirmed numbers-lane defects are fixed. *Later reviews found further
      phrasings; they are fixed too. Quarterly cash flow was added (ADR-0026). status.md lists what is open.*
- [x] The chunk sets are built, if embedding time on the GPU server allows. *`standard`, `small`
      and `parent_child` are complete, built on the laptop. No set has sparse vectors yet.*
- [x] The results table has its layout ready. Rows are filled as runs complete. *11 of 17
      configurations have a row on at least one question set.*

Two things are expected to be open on that date, and do not hold R1 back:

- **Judge scores** come later, after the owner has graded about 20 answers by hand.
- **The owner's 159-item check** is still open, so numbers-lane scores stay provisional.

The general [definition of done](#definition-of-done--every-step) at the end of this file
also applies, with three differences for R1:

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
in a vault. It was written before R1, so parts of it need updating first: the application
container no longer holds a model, so the model servers need a home; the cost estimate and the
expected bottleneck change with them; the default database passwords must be replaced; and it uses
an ADR number that is taken. Still open:

- where the embedder, the reranker and the LLM run in the cloud;
- the platform, ECS or Kubernetes;
- the cost estimate, which does not include GPU hosting.

The no-LLM mode gives this step a working system even before model hosting is settled. The
step needs its own ADR, because ADR-0021 put hosting out of scope.

## Steps without a place in the order

These were planned before R1. The owner has not placed them yet.

| Step | What it is | Done when |
|---|---|---|
| **Demo page and video** (was "Showcase 2") | One local page over the system: a question box, the answer, its sources and the trace, plus a video of about two minutes. Not hosted. Design: [interview_ui_v1.md](../../frontend/docs/interview_ui_v1.md) | The page runs on the real data, and the README links the video |
| **E2** | Evaluation gates in CI, see [below](#e-track--engineering-foundation-adr-0021) | A change that lowers search quality or shows future data cannot merge |
| **E3** | Releases, see [below](#e-track--engineering-foundation-adr-0021) | A version tag produces a container image |

The earlier learning steps L1 to L4 (tracing and grading, chunk sizes, reranking, graph) and the
answer-path fixes B1 were built inside R1. L5, monitoring, was dropped.

## E-track — engineering foundation (ADR-0021)

Enough that every change is checked automatically, and no more.

- **E1, branches and CI: done.** Work happens on short-lived branches (`<step>/<topic>`) and reaches
  `main` by pull request. CI (the automatic checks on GitHub) runs four jobs: `lint`, `unit`,
  `integration` and `secrets`. Still the owner's: switch on the rule that protects `main`.
- **E2, evaluation gates in CI.** A frozen copy of the database and vectors computed beforehand for the
  test questions, so that gates 3 to 5 (search quality, no look-ahead, exact numbers) run on every pull
  request. Until then gates 2 to 5 run on the laptop before each merge.
- **E3, releases.** A container image, built and published for each version tag.

Hosting, Kubernetes and infrastructure as code are out of scope here. The cloud step revisits that in
its own ADR.

## Definition of done — every step

A step is done when all of these are true (R1's differences are listed in
[its own section](#definition-of-done-for-r1)):

1. **Gate:** its own `backend/gates/<step>.py` passes, wired into `make gate`, and every earlier
   gate still passes.
2. **Plan:** `docs/implementation/current/<step>.md` held the plan while building. On
   completion it moves to `docs/implementation/completed/` if it is worth keeping, and is removed if
   not.
3. **Production docs:** the LLD for every component it touched is updated (new component →
   new LLD), and the high-level design if a part or a flow changes.
4. **Decisions:** any deviation or choice is an ADR.
5. **Learning:** the matching `docs/learning_docs/` section is written (brief before
   building, finished after) with its check-yourself questions.
6. **Status:** `docs/implementation/status.md` updated, and the results in the root `README.md` if
   they changed.
