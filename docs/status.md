# Status: where the project is right now

This page says where the project stands, the order of the steps, and what waits for whom. It never decides a
design. It is updated at every step change and whenever a blocker changes (ADR-0007; an ADR is a short numbered
record of one decision). Last updated: **2026-12-25**.

## Now, in short

- **R1 is built and checked.** R1 is the step that rebuilt the text lane (the path that answers from the
  filings' text) as six switchable stages, and added an agent lane, where an LLM (large language model)
  plans several steps. The system as built is described in the
  [high-level design](hld.md) and, part by part, in the
  [low-level design](lld/README.md).
- **It runs without any LLM.** Exact numbers work, and a text question returns the best passages with their
  sources. The LLM that will do the writing has not been chosen yet.
- **Eleven of the seventeen configurations have a result.** All scores are provisional, because nobody has
  confirmed the answer keys.
- **The agent has answered one question with a real LLM,** in a trial. It has no results row. Nobody should
  rely on it yet.
- **Nothing has run on a machine with a graphics processor (GPU),** and nothing is hosted.
- **Nothing is pushed.** All R1 work is local, on the branch `r1/target-design`.
- **Two plans were approved on 24 December 2026, and nothing of either is built:**
  - **EV1** (evaluation, step 1): [every evaluation experiment](plans/EV1_evaluation_experiments.md), step by
    step, each ending in a chart ([ADR-0028](adr/ADR-0028-evaluation-experiments.md));
  - **UI1** (user interface, step 1): [a showcase website](../frontend/docs/showcase_site_plan.md) with animated
    flows and the results as a dashboard ([ADR-0029](adr/ADR-0029-showcase-site.md)).
- **Next, to get EV1 going:**
  1. Start our model server on the GPU machine and connect to it
     ([commands](runbook.md#with-a-gpu-machine)). EV1 starts then; its question sets and new
     scores can be prepared before.
  2. Build `standard` for that embedder, with word weights, and measure `today` again before comparing
     anything with it.
  3. Host the LLM, then measure the six configurations that have no row.

  The larger question set does not wait for any of this: Claude Code agents write it
  ([how](runbook.md#write-a-question-set)).

  Your items below come alongside. The order of all steps is in [The steps](#the-steps).

## What is built, and what shows that it works

"Tests" are automatic checks of small pieces. A **gate** is a script that proves a build step still keeps its
promises. A **stand-in** is a small fake model with prepared replies.

| Part | State | Shown by |
|---|---|---|
| Entry function, settings, configurations, traces | Built | Gate R1; tests |
| Numbers lane, quarterly cash flow included | Built | Gates 4, 5 and R1. 197 adversarial questions: 47 answered, no wrong or partial figure found (engineer's measurement, commit `f74139f`) |
| Text lane: all versions of all six stages | Built | Gate R1 runs every version with stand-ins; nine configurations measured with the real embedder |
| Number and citation check | Built | Gate R1; 3 of 24,093 true sentences rejected (`c8ed0ef`); 2.8% of true "$X million" statements rejected (`ddcb33d`) |
| Agent lane | Built; **one question answered by a real LLM, in a trial** | Gate R1; 204 correct sentences pass its check and 176 wrong ones fail |
| Models in this process: embedder, reranker | Built; run for real | Results rows |
| Models over HTTP, and our own model server | Built; **never run with a real model or on a GPU** | Tests and gate R1: clients and server over a real local connection, with stand-ins |
| Gemini client | Built; run for real | Graph extraction, four written answers, the agent's trials |
| Client for an LLM of our own | Built; **has met only a fake server** | Tests |
| Chunk sets (ways of cutting the filings) | `standard`, `small`, `parent_child` complete; none has word weights | Table `chunk_sets` |
| API, container, MCP server (tools for other LLM applications) | Built | Tests; gate R1; image built, 247 MB |
| Evaluation runner, scoring, report | Built; run for real | [`report.md`](../evaluation_results/report.md) |
| Judge and question generator | Built, as a handover by files to Claude Code agents ([ADR-0031](adr/ADR-0031-claude-code-as-judge-and-question-writer.md)); **no agent has graded or written anything yet** | Tests, without a database |
| Graph example | Built and filled | 129 links, 106 companies; its four questions measured |

**Last full checks,** all run on 24 December 2026 by the orchestrator, the agent that coordinates the others:

| Check | Result |
|---|---|
| Whole test suite, and code style | 2,373 tests pass; clean |
| Gate R1 | 47 of 47: 38 checks without loaded data, 9 with it |
| Gate 0 | 5 of 5 |
| Gate 1 | 8 of 8 |
| Gate 2 | 6 of 10. The four red checks are yours: spot checks, Tiingo key, press-release rows, Johnson & Johnson countersignature |
| Gate 3 | 4 of 5. The red check is yours: the frozen baseline |
| Gate 4 | 6 of 6 |
| Gate 5 | 7 of 7; the router chose the expected lane for 60 of 60 questions |

The whole suite, gate R1 and gate 5 were run again after the day's last code change; the other gates on the
commit before it.

## The steps

This table is the order of the work. What a step must deliver stands in its plan.

| # | Step | What it is | State | Waits for |
|---|---|---|---|---|
| | **M0** | The first working version: data, search, numbers, answering | Built | |
| | **E1** | Branches, pull requests and four automatic checks (CI) | Merged (PR #1, #2) | |
| | **I1** | Better section boundaries in the filings | Merged (PR #3) | |
| 1 | **R1** | Staged text lane, agent lane, API, traces, evaluation | **Built; not pushed** | The owner's push (item 7 below) |
| 2 | **UI1**, phases 1 to 3 | The [showcase website](../frontend/docs/showcase_site_plan.md): data export, skeleton and map, home and one flow. Before or beside the cloud step | Plan approved; not started | The owner's answers to section 8 of its plan. After phase 3 it stops until the owner approves the look |
| 3 | **Cloud step** | Move the system to the cloud gradually | From the night of 26 December 2026 | Its own ADR, and the [open points](#open-points-of-the-cloud-step) below |
| 4 | **EV1** | The [evaluation experiments](plans/EV1_evaluation_experiments.md), one after the other, each with a chart. Continues through and after the cloud step | Plan approved; not started. 11 of 17 configurations have a row from before | The model server on the GPU machine; for answers, the LLM. Question sets and new scores can be prepared before |
| 5 | **UI1**, phases 4 to 8 | The other flows, results, recorded answers, future and practice, publishing | Not started | The approved look; for publishing, the pushed branch |
| | **M0 sign-off** (yours, any time) | Check the answer key against the filings ([checklist](plans/m0_signoff_checklist.md)). Until it is done, scores stay provisional | 0 of 159 items ticked | The owner |
| | **E3** | A version tag produces a container image ([ADR-0021](adr/ADR-0021-engineering-track-and-ci.md)) | No place in the order yet | The owner's decision |

### Open points of the cloud step

The draft is [`RAG_AWS_Deployment_Plan.md`](../cloud_migration/RAG_AWS_Deployment_Plan.md): a container service behind
a load balancer, a managed PostgreSQL database, and secrets kept in a vault. It was written before R1.

**To be corrected in the draft:**

- the application container no longer holds a model, so the model servers need a home;
- the cost estimate and the expected bottleneck change with them;
- the default database passwords must be replaced ([runbook](runbook.md#8-before-this-leaves-the-laptop));
- it uses an ADR number that is taken (item 6 below).

**To be decided:**

- where the embedder, the reranker and the LLM run in the cloud;
- the platform, ECS or Kubernetes;
- the cost estimate, which does not include GPU hosting.

The mode without an LLM gives this step a working system even before model hosting is settled. The step needs its
own ADR, because ADR-0021 put hosting out of scope.

## What is loaded

The amounts are in [section 3.2 of the HLD](hld.md#32-what-is-loaded), the high-level design. Two things are missing:
market prices (no Tiingo key), and 63 press-release figures that are staged and wait for your check.

## Scores (provisional: do not quote)

The results and what may be concluded from them are in [section 12.5 of the HLD](hld.md#125-results-so-far); the full
record is [`report.md`](../evaluation_results/report.md).

### Not measured

| Configuration | What it needs |
|---|---|
| `keyword_learned_sparse` | Word weights for a whole set. This 8 GB laptop made about 0.37 chunks per second and ran out of memory twice |
| `with_multi_query`, `with_hyde`, `with_groundedness`, `with_model_router`, `with_agent` | An LLM with enough calls |
| `with_rerank`, again | A machine with room for two models. Its row was made with estimated token counts |
| The quality of written answers | An LLM, and about 20 answers graded by you |

## Closed on 24 December 2026

Two reviews of the code and the agent's first trial led to several rounds of corrections. The last round
closed these:

| It was wrong or missing | Now |
|---|---|
| A single quarter of cash flow was declined | Calculated from two filed totals, shown as calculated, both cited ([ADR-0026](adr/ADR-0026-quarterly-cash-flow-by-subtraction.md)) |
| The old `answer()` function let an LLM's figures through unchecked | The same check as in the text lane |
| A true "$X million" was often refused, because the note "(in millions)" stood above the passage | The check reads the text above, in the same section: 2.8% refused instead of 27.8%. The agent's check does the same |
| The agent could give a figure of the wrong company or year | The figure must be about the company, period and metric its sentence names |
| The agent's correct answer was refused in its first trial | A cited calculation stands for the figures behind it; the same question was then answered |
| Comparing one figure between two periods or companies went to the text lane | To the agent; with the agent off, both figures with their sources |
| Google and Alphabet were two companies in the graph; owners were listed as competitors | 5 names merged, 10 links removed |
| Word weights could not come from a server | Our own model server sends them |
| Two evaluation runs in the same second could share an ID | IDs are unique |

Older corrections of that day are in `git log`.

## Open defects

Lasting limits of the design are in [section 22 of the HLD](hld.md#22-known-limits-risks-and-open-questions). This
table holds what somebody has to correct or try out.

| Item | Effect today |
|---|---|
| **No real model has met version 6 of the agent's prompt,** nor the rule on company, period and metric | The rule may refuse correct answers of a real model, as an earlier one did |
| Gemini's free quota is about 20 calls a day | An inference from where it stopped on 24 December, not a documented figure. Too few for a results row with an LLM |
| `cash_and_equivalents` is in the registry, but no question can reach it | Answered as not available |
| The container cannot answer text questions yet | It needs a chunk set built through the HTTP embedder |

## Waiting for the owner

1. **Choose the Gemma model and its size.** Without an LLM of our own, neither the agent nor written answers
   can be measured. It blocks step 3 of EV1.
2. **Review the draft answer keys:** quotes for the 26 text questions, 20 number keys, 74 route labels, 14
   multi-step and 4 relationship questions. F07, F08, F09 and F18 look wrong to the engineer, and Q19 has a rounded
   key. This is step 1.1 of EV1; the text and number keys take about 2 hours, a rough estimate.
3. **Review the 11 registry rows added in R1** (marked `r1-auto` in `fixtures/metric_mappings.yaml`):
   - cost of revenue and net income for Caterpillar, cost of revenue for Walmart and for NVIDIA;
   - `net_sales` and `sales`: a default for each that declines, Apple and Walmart for both, and Johnson &
     Johnson for `sales`.

   Also decide **whether Microsoft's sales and revenue are one line**; it has no row for them, so "sales" is
   declined. The other 18 rows wait for your first review too.
   [Which figures are missing](lld/numbers_engine.md#2-the-metric-registry).
4. **Decide whether to load fiscal 2023,** so that growth over several years can be answered, and net sales for
   Costco, Deere and Caterpillar.
5. **Approve the new text for `CLAUDE.md`,** the rules for AI agents. It still names the folders of the old layout
   ([ADR-0030](adr/ADR-0030-documents-layout.md)). The text is drafted.
6. **Give the cloud plan a new number.** `cloud_migration/` calls itself ADR-0024, which is taken. The next free
   number is 0032.
7. **Push the branch and open a pull request.** CI has not run on R1, and UI1 cannot be published before.
8. **Decide whether "Walmart's Sam's Club"** stays a competitor of Costco of its own, or counts as Walmart.
9. **The older gate items,** all in [m0_signoff_checklist.md](plans/m0_signoff_checklist.md): 20 spot checks, the Tiingo
   key, the staged press-release rows, the countersignature on the Johnson & Johnson restatement (a main example of UI1, so it is needed first), and the
   frozen search baseline.
10. **Grade about 20 written answers** once they exist, so that the judge (the model that grades answers) can be
    trusted. Who grades is decided: a Claude Code agent. You start it in a session
    ([how](runbook.md#grade-a-run)).
11. **Graph questions F29 to F32:** the filings do not name those suppliers and customers. With the graph on, the
    system abstains, while the question bank expects a refusal. Which is right?
12. **Should a changed LLM request stop strict mode?** If a server refuses a separate system message or JSON mode,
    our client changes the request and sends it again. The trace records it; an evaluation lets it pass.
13. **Three more decisions for EV1:**
    - May a plain-RAG baseline, where an LLM does arithmetic, be built for measurement only? Until you say yes, the
      rule "no model does arithmetic" stands and it is not built.
    - Try a second embedding model?
    - Attempt a public question set (FinanceBench)?
14. **Decisions for UI1,** each with a recommendation in
    [section 8 of its plan](../frontend/docs/showcase_site_plan.md#8-decisions-for-the-owner). The main ones:
    - **decided on 24 December 2026:** it is hosted on GitHub Pages (the repository is public), and the
      measurements are shown in public, each score with the label "provisional" and its number of questions
      until you have confirmed the answer keys;
    - which contact links appear;
    - about 5 to 10 free Gemini calls for missing recordings;
    - no public box for live questions; the refused draft is shown; the theme follows the visitor's system.

Also yours: the `protect-main` rule on GitHub, and a place in the order for E3.

## Recent changes

- **2026-12-25**: a Claude Code agent grades the written answers and writes the question sets, instead of Gemini and
  the working LLM ([ADR-0031](adr/ADR-0031-claude-code-as-judge-and-question-writer.md)). The commands are built and tested. Nothing is graded yet.
- **2026-12-24**: documents restructured: a smaller layout, one place for each fact, PDFs for people
  (ADR-0030, which replaces ADR-0019).
- **2026-12-24**: the plans EV1 and UI1 approved and written down (ADR-0028, ADR-0029). The older proposal for a
  Streamlit page was removed.
- **2026-12-24**: R1 built on `r1/target-design`; first results for eleven configurations; reviews and
  corrections; the agent's first trials with a real LLM. Documents of the old plan removed (ADR-0027), the design
  documents rewritten.
- **2026-12-23**: new approach decided (ADR-0025): design, build, then the cloud step.
- **2026-10-23**: I1 finished (ADR-0023).
- **2026-09-26 to 28**: code moved under `backend/` (ADR-0022), documents into three sections (ADR-0019, since replaced).
- **2026-08-16**: M0 gate green, 7 of 7.

Older history: `git log`.
