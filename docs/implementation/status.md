# Status: where the project is right now

State only; never an authority on design or plan. Updated at every step change and whenever a
blocker changes (ADR-0007; an ADR is a short numbered record of one decision). Last updated:
**2026-12-24**.

## Now, in short

- **R1 is built and is being checked.** R1 is the step that rebuilt the text lane (the path that
  answers from the filings' text) as six switchable stages and added an agent lane, where an LLM
  (large language model) plans and calls the other lanes as tools. The system as built is
  described in [`docs/production/02_hld.md`](../production/02_hld.md).
- **It runs without any LLM.** Exact numbers work, and a text question returns the best passages
  with their sources. No LLM has been chosen yet, so written answers and the agent have only been
  tested with stand-in models (small fakes that return prepared replies).
- **Five search configurations are measured**, on 26 questions with draft answer keys. No
  difference between them passes the significance test. Every score is provisional.
- **Nothing is pushed.** All R1 commits are local, on the branch `r1/target-design`.
- **Next:** more evaluation rows, your items below, then the cloud step, planned from the night
  of 26 December 2026.

## What is built, and what shows that it works

"Tests" are automatic checks of small pieces. A **gate** is a script that proves a build step
still keeps its promises. Counts come from the commit messages on the branch.

| Part | State | Shown by |
|---|---|---|
| Entry function, settings, configurations, traces | Built | Gate R1; tests |
| Text lane: all versions of all six stages | Built | Gate R1 runs every version on a small corpus with stand-in models |
| Number and citation check on written answers | Built | Gate R1; on real text, 0 of 5,025 sentences copied from their own chunk were rejected (engineer's measurement, commit `1e3cd41`) |
| Numbers lane fixes: margins, several periods and metrics, no relabelled year-to-date value | Built | 208 tests in the router and numbers files (commit `33296d6`) |
| Agent lane | Built; never run with a real LLM | Gate R1; tests with a stand-in LLM |
| Models in this process: embedder and reranker | Built; run for real | Vectors from `cpu` and `mps` have cosine 1.0 (commit `37875b6`) |
| Models over HTTP (embedder, reranker, LLM) | Built; **have not met a real server** | Tests against a fake server |
| Gemini client | Built; run for real | One call (commit `03a28eb`) and 11 graph-extraction calls (commit `1ace9f0`) |
| Chunk sets (ways of cutting the filings) | Code built. Only `standard` is complete | Database table `chunk_sets` |
| API and container | Built | 70 tests with the MCP server; image built, 247 MB (commit `21e747e`) |
| MCP server (offers our tools to other LLM applications) | Built | Same tests; gate R1 |
| Evaluation runner, scoring, report | Built; run for real | Five rows in [`report.md`](../../evaluation_results/report.md) |
| Judge and question generator | Built; **have only met a stand-in LLM** | 62 tests in the evaluation files (commit `8174d5e`) |
| Graph example | Built and filled | 139 links between 117 companies, from 7 filings |

**Last full checks**

| Check | Result | When |
|---|---|---|
| Whole test suite | 1,504 tests pass | At commit `8736831` (engineer's run) |
| Gate R1 | 20 of 20 without loaded data | At commit `8736831`. The checks on loaded data last ran at `f8f98fd`, all green |
| Gates 0 and 1 | Green | At commit `f8f98fd` (engineer's run) |
| Gate 3 | 4 of 5; the red check is yours (no frozen baseline) | At commit `33296d6`; **not re-run since** |
| Gate 4 | 6 of 6 | Same |
| Gate 5 | 7 of 7; router 60 of 60 | Same |
| Gate 2 | 6 of 10; the red checks are yours | Before R1; R1 did not change ingestion |

**Since then, in the working tree but in no commit when this was written:** the fixes under "Being
fixed" below. The suite and gate R1 have to be run again with them.

## In progress on 24 December 2026

- **Evaluation rows.** Twelve of the seventeen configurations have no row yet:
  `keyword_learned_sparse`, `with_rerank`, `with_multi_query`, `with_hyde`, `small_chunks`,
  `child_chunks`, `parent_child`, `passages_only`, `with_groundedness`, `with_model_router`,
  `with_agent`, `with_graph`. `with_rerank` needs only the reranker. Four need vectors that are
  not stored yet. The others need a working LLM, a full run, or both.
- **Chunk set `small`.** Started for Apple only: 499 chunks, status `building`. `parent_child` is
  not started. `standard` has no sparse vectors yet (learned word weights, needed by
  `keyword_learned_sparse`).
- **Review.** Two reviewers read the code and the documents. Their findings are under "Being fixed".
  They found no way to see data newer than the question's date.

## The steps

| # | Step | What it is | Status |
|---|---|---|---|
| | **M0** (phases 0 to 5) | The first working version: data, search, numbers, answering | Built |
| | **E1** | Branches, pull requests and four automatic checks (CI) | Merged (PR #1, #2) |
| | **I1** | Better section boundaries in the filings | Merged (PR #3) |
| 1 | **R1** | Staged text lane, agent lane, API, traces, evaluation | **Built; checks and evaluation continue** |
| 2 | **Cloud step** | Move the system to the cloud gradually | From 26 December 2026; needs its own ADR |
| 3 | **Evaluation runs** | One results row per configuration | 5 of 17 measured, search only |
| | **M0 sign-off** (yours) | Check the answer key against the filings | 0 of 159 items ticked |
| | Showcase 1 and 2, E2, E3 | README, demo, evaluation gates in CI, releases | No position in the order yet; yours to decide |
| | L5 | Monitoring proof of concept | Dropped (ADR-0025) |

Specifications: [roadmap.md](roadmap.md).

## What is loaded

Read from the database on 24 December 2026.

| Data | Amount |
|---|---|
| Filings | 389 registered; 350 of them downloaded and used, 39 kept as dates only |
| Facts (tagged numbers) | 41,175 |
| Chunks (pieces of filing text) in the set `standard` | 7,037, all with a meaning vector |
| Metric registry rows | 22 |
| Graph | 117 companies, 139 links (125 competitor, 14 supplier) |
| Market prices | None (no Tiingo key) |
| Press-release figures | 63 staged, 0 loaded (they wait for your check) |

## Scores (provisional: the answer keys are drafts, do not quote)

Search only, 26 text questions, code `1e3cd41`, from
[`evaluation_results/report.md`](../../evaluation_results/report.md). **Recall@10** is the share
of the right filing sections among the ten best sections found. **Answer in top 10** is stricter:
is the sentence that answers the question inside one of the first ten chunks?

| Configuration | Recall@10 | Answer in top 10 | Compared with `today` on Recall@10 |
|---|---|---|---|
| `today` (baseline) | 0.67 | 0.37 | |
| `meaning_only` | 0.63 | 0.37 | 1 question lost: within noise |
| `keyword_any_words` | 0.67 | 0.46 | No difference; answer in top 10: 5 won, 2 lost, within noise |
| `with_decompose` | 0.67 | 0.38 | No difference |
| `with_dedup` | 0.67 | 0.37 | No difference |

Nothing newer than the question's date was found in any run (0 look-ahead leaks). Exact numbers:
17 of 18 at commit `33296d6`. Written answers are not measured yet.

## Being fixed on 24 December 2026

Found by the reviewers. "In the code" means that the change was seen in the working tree when this
was written; it was not yet committed, and its tests were not run by the author of this page.

| Defect | State |
|---|---|
| **Numbers lane.** A date range that ends in the middle of a year ("the 13 weeks ended June 28, 2025") gets the full fiscal year | **Open** |
| "And the prior year" answers one year only | **Open** |
| A company we do not cover is dropped from a comparison without a word | **Open** |
| "Net sales" gets total revenue where the two differ (Walmart, Deere) | **Open** |
| Change words outside the list ("climb", "surge") get the level instead of the change | **Open** |
| A qualifier after the metric ("excluding iPhone", "on a non-GAAP basis", "guidance") is ignored | **Open** |
| **Agent's final check.** Accepts loose rounding ("about $1 trillion" for $619 billion) and a number that matches another result than the one cited | **Open** |
| A question back to the user can repeat an unsupported figure from the user's own question | **Open** |
| Odd model replies (a NUL character, deeply nested JSON) stop the question with an error | **Open** |
| **Plumbing.** `standard` could not be built for a second embedder | In the code |
| Strict mode let two rewrite fallbacks through | In the code |
| `.env.dev.example` set providers that overrode a filled-in URL | In the code: a contradiction now stops the start |
| `standard` has no real token counts | Command in the code (`make token-counts`); not run yet |
| `make gates` left out gate R1 | In the code |
| MCP calls left no trace | In the code |

## Open defects and limits

| Item | Effect today |
|---|---|
| Quarterly cash-flow figures are filed as year-to-date totals | The lane declines, because subtracting one total from the next is not built |
| Many chunks do not contain their table's "(in millions)" note | A true "$416,161 million" can be rejected: 27.8% of true scale statements in the engineer's measurement. The bare figure still passes. Possible improvement, not built: carry the note into the chunk |
| The number check does not see the sign or direction of a figure, numbers written as words, or what a figure refers to | "Rose 5%" passes where the filing says "fell 5%" |
| `all_words` keyword search needs every word of the question in one chunk | It returns rows for 4 of the 26 text questions; `any_words` for all 26 |
| `cash_and_equivalents` is in the registry, but no question or agent action can reach it | "Cash and equivalents" is answered as not available |
| Graph names are not merged | Google and Alphabet are two companies; a few parent companies are listed as competitors |
| The old entry point `answer()` still sends text to Gemini without checking the numbers in the reply | Only for callers that choose it; `ask()` and the API do not use it |
| The container cannot answer text questions yet | It gets 503 `not_ready` until a chunk set is built through the HTTP embedder, which needs a model server |
| Database passwords are defaults written in the repository | Acceptable on this laptop only. Commit `741899d` publishes the port on 127.0.0.1 only, **but the running container is older and is still open to the network** (seen on 24 December). `make down` and `make up` apply it; the data is kept. See [the runbook](../production/04_runbook.md#8-before-this-leaves-the-laptop) |
| Product growth cannot be calculated | The agent may repeat a growth rate that a filing states, but not work one out |

## Waiting for the owner

1. **Which Gemma model and size to host.** Without an LLM, no written-answer or agent row can be
   measured beyond a few Gemini calls.
2. **Whether to load fiscal 2023.** Without it, growth over several years cannot be answered.
3. **Review the draft answer keys:** quotes for the 26 text questions, 74 route labels (the right
   lane for each question), 14 multi-step questions. Four existing keys look wrong to the
   engineer: F07, F08, F09 and F18. Question Q19's key is a rounded press-release figure
   ($16,200 million; the lane computes $16,215 million).
4. **Grade about 20 written answers by hand**, to calibrate the judge (the LLM that grades
   answers), once written answers exist. Also spot-check the generated questions once they exist.
5. **Check the four metric-registry rows added in R1:** cost of revenue and net income for
   Caterpillar, cost of revenue for Walmart and for NVIDIA. They are marked `r1-auto` in
   `fixtures/metric_mappings.yaml`. The other 18 rows still wait for your first review too.
   Fifteen company and metric pairs have no annual figure under the registry's tag, so the lane
   declines them; [numbers_engine.md](../production/lld/numbers_engine.md#2-the-metric-registry)
   lists them. Some may need a row of their own (for example Caterpillar's equity).
6. **Whether to build the year-to-date subtraction**, so that quarterly cash-flow items can be
   answered.
7. **What to do with graph questions F29 to F32.** The filings do not name those suppliers and
   customers, so they cannot be answered from our data. With the graph on, the system abstains
   (`no_links`), while the question bank expects a refusal.
8. **The older gate items**, all in [m0_signoff_checklist.md](m0_signoff_checklist.md):
   - gate 2: 20 spot checks, the Tiingo key, the staged press-release rows, and your
     countersignature on the Johnson & Johnson restatement;
   - gate 3: freeze the search baselines.
9. **Push the branch and open a pull request.** None of the R1 commits is on `main`. The branch
   also carries two older commits, `68cc0ea` and `03558ef`.
10. **`CLAUDE.md` and the learning documents** still describe the older plan, L1 to L5.

Also yours, from before R1: the `protect-main` rule on GitHub, and a position for the showcases,
E2 and E3. The cloud plan (`cloud_migration/`) calls itself ADR-0024, a number already taken; it
needs the next free one.

## Recent changes

- **2026-12-24**: R1 built by agents on `r1/target-design`; first five results rows; production
  documents rewritten to match.
- **2026-12-23**: new approach decided (ADR-0025): design, build, then the cloud step. Monitoring
  dropped.
- **2026-10-24**: order changed (ADR-0024, since superseded). A frontend learning site, Project
  Explorer, was committed unfinished on its own branch `px1/sources-preview` and parked.
- **2026-10-23**: I1 finished. Financial-statement notes measured (about 2,500 more chunks) and
  left out (ADR-0023).
- **2026-09-26 to 28**: code moved under `backend/` (ADR-0022), documents into three sections
  (ADR-0019), UI proposals written in `frontend/docs/`.
- **2026-08-16**: M0 gate green, 7 of 7.

Older history: `git log`.
