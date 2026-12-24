# Status: where the project is right now

State only; never an authority on design or plan. Updated at every step change and whenever a
blocker changes (ADR-0007; an ADR is a short numbered record of one decision). Last updated:
**2026-12-24**.

## Now, in short

- **R1 is built and checked.** R1 is the step that rebuilt the text lane (the path that answers from the
  filings' text) as six switchable stages, and added an agent lane, where an LLM (large language model)
  plans several steps. The system as built is described in the
  [high-level design](../production/02_hld.md) and, part by part, in the
  [low-level design](../production/lld/README.md).
- **It runs without any LLM.** Exact numbers work, and a text question returns the best passages with their
  sources. The LLM that will do the writing has not been chosen yet.
- **Eleven of the seventeen configurations have a result.** All scores are provisional, because nobody has
  confirmed the answer keys.
- **The agent has answered one question with a real LLM,** in a trial. It has no results row. Nobody should
  rely on it yet.
- **Nothing has run on a machine with a graphics processor (GPU),** and nothing is hosted.
- **Nothing is pushed.** All R1 work is local, on the branch `r1/target-design`.
- **Two plans were approved on 24 December 2026, and nothing of either is built:**
  - **EV1** (evaluation, step 1): [every evaluation experiment](current/EV1_evaluation_experiments.md), step by
    step, each ending in a chart ([ADR-0028](../production/adr/ADR-0028-evaluation-experiments.md));
  - **UI1** (user interface, step 1): [a showcase website](../../frontend/docs/showcase_site_plan.md) with animated
    flows and the results as a dashboard ([ADR-0029](../production/adr/ADR-0029-showcase-site.md)).
- **Next, in this order:**
  1. Start our model server on the GPU machine and connect to it
     ([commands](../production/04_runbook.md#with-a-gpu-machine)). EV1 starts then; its question sets and new
     scores can be prepared before.
  2. Build `standard` for that embedder, with word weights, and measure `today` again before comparing
     anything with it.
  3. Host the LLM, then measure the six configurations that have no row, and write the larger question set.

  Your items below come alongside. The cloud step is planned from the night of 26 December 2026. The first three
  phases of UI1 can run before or beside it.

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
| Evaluation runner, scoring, report | Built; run for real | [`report.md`](../../evaluation_results/report.md) |
| Judge and question generator | Built; **have met only a stand-in** | Tests |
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

| # | Step | What it is | State |
|---|---|---|---|
| | **M0** | The first working version: data, search, numbers, answering | Built |
| | **E1** | Branches, pull requests and four automatic checks (CI) | Merged (PR #1, #2) |
| | **I1** | Better section boundaries in the filings | Merged (PR #3) |
| 1 | **R1** | Staged text lane, agent lane, API, traces, evaluation | **Built; not pushed** |
| 2 | **Cloud step** | Move the system to the cloud gradually | From 26 December 2026; needs its own ADR |
| 3 | **EV1** | The evaluation experiments, one after the other, each with a chart. Continues through and after the cloud step | Plan approved; not started. 11 of 17 configurations have a row from before |
| | **UI1** | The showcase website. Phases 1 to 3 before or beside the cloud step | Plan approved; not started |
| | **M0 sign-off** (yours) | Check the answer key against the filings | 0 of 159 items ticked |

Specifications, and the steps without a place in the order: [roadmap.md](roadmap.md).

## What is loaded

Read from the database on 24 December 2026.

| Data | Amount |
|---|---|
| Filings | 389 registered: 350 downloaded and used, 39 kept as dates only |
| Facts (tagged numbers) | 41,175 |
| Chunks (pieces of filing text) in `standard` | 7,037, all with a vector and an exact token count. 303 also have word weights |
| Chunks in `small` | 11,932 |
| Chunks in `parent_child` | 24,674 small ones inside 4,226 larger passages |
| Metric registry rows (which tag means which metric) | 29 |
| Graph | 106 companies, 129 links (115 competitors, 14 suppliers), from 7 filings |
| Market prices | None (no Tiingo key) |
| Press-release figures | 63 staged, 0 loaded (they wait for your check) |

## Scores (provisional: do not quote)

From [`report.md`](../../evaluation_results/report.md). What the scores mean, and what may be concluded from
them: [Evaluation and testing](../production/03_evaluation_and_testing.md#9-first-results).

| Search, 26 text questions | Recall@10 | MRR | Answer in top 10 | Compared with its parent |
|---|---|---|---|---|
| `today` (baseline) | 0.67 | 0.40 | 0.37 | |
| `meaning_only` | 0.63 | 0.32 | 0.37 | Within noise |
| `keyword_any_words` | 0.67 | 0.45 | 0.46 | Within noise |
| `with_decompose` | 0.67 | 0.47 | 0.38 | Within noise |
| `with_dedup` | 0.67 | 0.40 | 0.37 | No difference |
| `small_chunks` | 0.69 | **0.49** | 0.40 | **MRR passes the test:** 11 won, 2 lost. The rest within noise |
| `child_chunks` | 0.62 | 0.38 | 0.27 | Within noise |
| `parent_child` | 0.62 | 0.38 | 0.27 | Same search as its parent, `child_chunks` |
| `with_rerank` | 0.73 | 0.39 | 0.40 | Within noise. To be measured again |

| Whole answers | Configuration | Result |
|---|---|---|
| 20 on exact numbers | `today`, `passages_only` | 19 of 20 as expected, no model used. The miss is Q19, whose key is a rounded figure |
| 40 of the text set | `passages_only` | 40 of 40 gave the expected **kind** of reply |
| 4 on relationships | `with_graph` | Named all expected companies, 4 of 4 as expected; the same after the graph was cleaned up |
| 4 on relationships | `today`, Gemini writing | Named half of them |

Nothing newer than a question's date was found in any run.

**Not measured**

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
| A single quarter of cash flow was declined | Calculated from two filed totals, shown as calculated, both cited ([ADR-0026](../production/adr/ADR-0026-quarterly-cash-flow-by-subtraction.md)) |
| The old `answer()` function let an LLM's figures through unchecked | The same check as in the text lane |
| A true "$X million" was often refused, because the note "(in millions)" stood above the passage | The check reads the text above, in the same section: 2.8% refused instead of 27.8%. The agent's check does the same |
| The agent could give a figure of the wrong company or year | The figure must be about the company, period and metric its sentence names |
| The agent's correct answer was refused in its first trial | A cited calculation stands for the figures behind it; the same question was then answered |
| Comparing one figure between two periods or companies went to the text lane | To the agent; with the agent off, both figures with their sources |
| Google and Alphabet were two companies in the graph; owners were listed as competitors | 5 names merged, 10 links removed |
| Word weights could not come from a server | Our own model server sends them |
| Two evaluation runs in the same second could share an ID | IDs are unique |

Older corrections of that day are in `git log`.

## Open defects and limits

| Item | Effect today |
|---|---|
| **No real model has met version 6 of the agent's prompt,** nor the rule on company, period and metric | The rule may refuse correct answers of a real model, as an earlier one did |
| **The text lane's check proves that a number stands in a cited passage, not what it means** | "Net income was 416,161 million" (that is revenue) is accepted. A second check by an LLM, `with_groundedness`, is built and not measured. [Full list](../production/lld/answering.md#4-checking-stagescheckpy) |
| A percentage in a table of money can pass as an amount | "$40 million" for a cell of 40 percent |
| The agent's check has known gaps | For example two figures swapped in a "respectively" list, or a year named only in the sentence before. [Full list](../production/lld/agent_lane.md#still-not-caught) |
| Gemini's free quota is about 20 calls a day | An inference from where it stopped on 24 December, not a documented figure. Too few for a results row with an LLM |
| Net sales of Costco, Deere and Caterpillar are not held as facts | Declined; total revenue is not offered in their place |
| The default keyword search needs every word of the question in one chunk | It finds something for 4 of the 26 text questions |
| `cash_and_equivalents` is in the registry, but no question can reach it | Answered as not available |
| The container cannot answer text questions yet | It needs a chunk set built through the HTTP embedder |
| Product growth cannot be calculated | The agent may repeat a rate that a filing states |
| Database passwords are defaults written in the repository | Acceptable on this laptop only ([runbook](../production/04_runbook.md#8-before-this-leaves-the-laptop)) |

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
   [Which figures are missing](../production/lld/numbers_engine.md#2-the-metric-registry).
4. **Decide whether to load fiscal 2023,** so that growth over several years can be answered, and net sales for
   Costco, Deere and Caterpillar.
5. **Approve new text for `CLAUDE.md` and `START_HERE.md`.** Both still describe the old plan. The text is
   drafted. Four learning documents also describe the old plan in places.
6. **Give the cloud plan a new number.** `cloud_migration/` calls itself ADR-0024, which is taken. The next free
   number is 0030.
7. **Push the branch and open a pull request.** CI has not run on R1, and UI1 cannot be published before.
8. **Decide whether "Walmart's Sam's Club"** stays a competitor of Costco of its own, or counts as Walmart.
9. **The older gate items,** all in [m0_signoff_checklist.md](m0_signoff_checklist.md): 20 spot checks, the Tiingo
   key, the staged press-release rows, the countersignature on the Johnson & Johnson restatement (a main example of UI1, so it is needed first), and the
   frozen search baseline.
10. **Grade about 20 written answers** once they exist, so that the judge (the LLM that grades answers) can be
    trusted. Before that, **decide who supplies the judge's calls:** a paid Gemini key, which would change
    [ADR-0008](../production/adr/ADR-0008-gemini-free-tier.md) ("model calls must cost nothing"), or a second model on
    your server.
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
    [section 8 of its plan](../../frontend/docs/showcase_site_plan.md#8-decisions-for-the-owner). The main ones:
    - where it is hosted: GitHub Pages if the repository is public, otherwise Cloudflare Pages;
    - may provisional scores be shown in public, with a clear label? This page says "do not quote";
    - which contact links appear;
    - about 5 to 10 free Gemini calls for missing recordings;
    - no public box for live questions; the refused draft is shown; the theme follows the visitor's system.

Also yours: the `protect-main` rule on GitHub, and a place in the order for E3.

## Recent changes

- **2026-12-24**: the plans EV1 and UI1 approved and written down (ADR-0028, ADR-0029). The older proposal for a
  Streamlit page was removed.
- **2026-12-24**: R1 built on `r1/target-design`; first results for eleven configurations; reviews and
  corrections; the agent's first trials with a real LLM. Documents of the old plan removed (ADR-0027), the design
  documents rewritten.
- **2026-12-23**: new approach decided (ADR-0025): design, build, then the cloud step.
- **2026-10-23**: I1 finished (ADR-0023).
- **2026-09-26 to 28**: code moved under `backend/` (ADR-0022), documents into three sections (ADR-0019).
- **2026-08-16**: M0 gate green, 7 of 7.

Older history: `git log`.
