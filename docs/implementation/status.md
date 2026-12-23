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
- **Six search configurations are measured**, on 26 questions with draft answer keys. No
  difference between them passes the significance test. Every score is provisional, and the six
  rows will be measured again (see "Scores").
- **Two reviews of the finished code led to three sets of fixes**, all committed on 24 December.
  A few last points are still being closed.
- **Nothing is pushed.** All R1 commits are local, on the branch `r1/target-design`.
- **Next:** the last fixes, more evaluation rows, your items below, then the cloud step, planned from the night
  of 26 December 2026.

## What is built, and what shows that it works

"Tests" are automatic checks of small pieces. A **gate** is a script that proves a build step
still keeps its promises. Counts come from the commit messages on the branch.

| Part | State | Shown by |
|---|---|---|
| Entry function, settings, configurations, traces | Built | Gate R1; tests |
| Text lane: all versions of all six stages | Built | Gate R1 runs every version on a small corpus with stand-in models |
| Number and citation check on written answers | Built | Gate R1; on real text, 3 of 24,093 sentences with digits were rejected against their own chunk (engineer's measurement, commit `c8ed0ef`) |
| Numbers lane: answers only when it can account for every word of the question | Built | 197 adversarial questions, written before the code was tried on them: 47 answered, each answer read, no wrong or partial figure found (engineer's measurement, commit `f74139f`) |
| Agent lane | Built; never run with a real LLM | Gate R1; tests with a stand-in LLM |
| Models in this process: embedder and reranker | Built; run for real | Vectors from `cpu` and `mps` have cosine 1.0 (commit `37875b6`) |
| Models over HTTP (embedder, reranker, LLM) | Built; **have not met a real server** | Tests against a fake server |
| Gemini client | Built; run for real | One call (commit `03a28eb`) and 11 graph-extraction calls (commit `1ace9f0`) |
| Chunk sets (ways of cutting the filings) | Code built. Only `standard` is complete | Database table `chunk_sets` |
| API and container | Built | 70 tests with the MCP server; image built, 247 MB (commit `21e747e`) |
| MCP server (offers our tools to other LLM applications) | Built | Same tests; gate R1 |
| Evaluation runner, scoring, report | Built; run for real | Six rows in [`report.md`](../../evaluation_results/report.md) |
| Judge and question generator | Built; **have only met a stand-in LLM** | 62 tests in the evaluation files (commit `8174d5e`) |
| Graph example | Built and filled | 139 links between 117 companies, from 7 filings |

**Last full checks**

| Check | Result | When |
|---|---|---|
| Whole test suite, and lint | 1,922 tests pass; lint clean | 24 December, with all three sets of fixes (orchestrator's run; the orchestrator is the agent that coordinates the others) |
| Gate 0 | 5 of 5 | 24 December, **before** the fixes (orchestrator's run) |
| Gate 1 | 8 of 8 | Same |
| Gate R1 | 24 of 24 | 24 December, with the numbers-lane fix (engineer's run) |
| Gate 5 | 7 of 7; router 60 of 60 | Same |
| Gates 2, 3 and 4 | **To be re-run** | Not run since the fixes. Before them: gate 2 was 6 of 10 and gate 3 was 4 of 5, where the red checks are yours; gate 4 was 6 of 6 |

## In progress on 24 December 2026

- **Evaluation rows.** Eleven of the seventeen configurations have no row yet:
  `keyword_learned_sparse`, `with_multi_query`, `with_hyde`, `small_chunks`, `child_chunks`,
  `parent_child`, `passages_only`, `with_groundedness`, `with_model_router`, `with_agent`,
  `with_graph`. Four need vectors that are not stored yet. The others need a working LLM, a full
  run, or both.
- **Chunk sets.** `small` is being built now. `parent_child` follows, and then the sparse vectors
  for `standard` (learned word weights, needed by `keyword_learned_sparse`). No outcome yet.
- **Last fixes.** An engineer is working on the points marked "in progress" under "Fixed on
  24 December 2026, and what remains".

## The steps

| # | Step | What it is | Status |
|---|---|---|---|
| | **M0** (phases 0 to 5) | The first working version: data, search, numbers, answering | Built |
| | **E1** | Branches, pull requests and four automatic checks (CI) | Merged (PR #1, #2) |
| | **I1** | Better section boundaries in the filings | Merged (PR #3) |
| 1 | **R1** | Staged text lane, agent lane, API, traces, evaluation | **Built; checks and evaluation continue** |
| 2 | **Cloud step** | Move the system to the cloud gradually | From 26 December 2026; needs its own ADR |
| 3 | **Evaluation runs** | One results row per configuration | 6 of 17 measured, search only |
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
| Chunks (pieces of filing text) in the set `standard` | 7,037, all with a meaning vector and an exact token count (smallest 19, average 710.5, largest 1,632; a token is a piece of a word) |
| Metric registry rows (which tag means which metric) | 29 |
| Graph | 117 companies, 139 links (125 competitor, 14 supplier) |
| Market prices | None (no Tiingo key) |
| Press-release figures | 63 staged, 0 loaded (they wait for your check) |

## Scores (provisional: the answer keys are drafts, do not quote)

Search only, 26 text questions, from
[`evaluation_results/report.md`](../../evaluation_results/report.md); code `1e3cd41`, and `881dbad`
for `with_rerank`. **Recall@10** is the share
of the right filing sections among the ten best sections found. **Answer in top 10** is stricter:
is the sentence that answers the question inside one of the first ten chunks?

| Configuration | Recall@10 | Answer in top 10 | Compared with `today` on Recall@10 |
|---|---|---|---|
| `today` (baseline) | 0.67 | 0.37 | |
| `meaning_only` | 0.63 | 0.37 | 1 question lost: within noise |
| `keyword_any_words` | 0.67 | 0.46 | No difference; answer in top 10: 5 won, 2 lost, within noise |
| `with_decompose` | 0.67 | 0.38 | No difference |
| `with_dedup` | 0.67 | 0.37 | No difference |
| `with_rerank` | 0.73 | 0.40 | 2 won, 0 lost: within noise. About 97 seconds per question on this Mac, with both models in one process |

**These six rows will be measured again.** They were made before the exact token counts were stored.
Until then a high estimate was used, and only 1 of the 26 questions handed 8 passages to the writer
(the step that writes the answer). With the real counts 17 do. The six rows can be compared with each
other. On the column "Answer in passages used" they cannot be compared with rows measured later.

Nothing newer than the question's date was found in any run (0 look-ahead leaks). Exact numbers:
17 of 18 at commit `33296d6`. Written answers are not measured yet.

## Fixed on 24 December 2026, and what remains

Two reviewers read the code and the documents. They found no way to see data newer than the
question's date. What they did find is fixed in three commits: `f74139f` (numbers lane), `c8ed0ef`
(answer checks) and `c878239` (plumbing).

| What was wrong | What happens now |
|---|---|
| **Numbers lane.** "The 13 weeks ended June 28, 2025" got the full year | The last day is looked up in the calendar: Q3, $94,036 million. A day that ends no period of the company is declined, and the nearest period ends are named |
| "And the prior year" answered one year only | Both years are answered |
| A company we do not cover was dropped from a comparison without a word | The system says which company is not covered |
| "Net sales" got total revenue where the two differ | Net sales is a metric of its own. Walmart: net sales $674,538 million, total revenue $680,985 million |
| "Surge", "climb" got the level instead of the change | Sent on as a calculation; without the agent it is declined |
| "Excluding iPhone", "guidance" and similar words were ignored | Any word that changes what is measured sends the question to the filing text |
| **Agent's final check.** Coarse rounding passed; a number could match a result that was not cited | A figure must match a source cited in the same sentence, and round exactly at two or more significant digits |
| A question back to the user could repeat an unsupported figure | It may hold only years and period labels; otherwise a fixed question is asked |
| Numbers written as words were not seen | Quantities in words ("five billion") are converted and checked |
| Odd model replies stopped the question with an error | They count as unusable replies |
| The API's trace showed unchecked model text | Left out there; the file on disk keeps everything |
| **Plumbing.** `standard` could not be built for a second embedder; strict mode let two fallbacks through; a URL beside a provider that ignores it was accepted; no exact token counts; `make gates` left out gate R1; MCP calls left no trace | All fixed |
| The database port was open to the network | The container was recreated. The port is published on 127.0.0.1 only, and the data is unchanged |

**In progress:**

| Point | Today |
|---|---|
| Net sales in the agent's metric tools | Seen in the working tree, not committed yet. A look-up of revenue for a net-sales question is refused, unless both are one line in the filing. Before it, growth of net sales could be calculated from total revenue |
| The reason `groundedness_not_checked` (the LLM check was asked for but could not run) | Added by the API only, not by `ask()` |
| A reason of its own for `passages_only` | It gives `no_llm`, even if an LLM exists |
| More checks in gate R1 | 24 today; the number will rise |
| The as-of condition in `eval/harness.py` (the scorer used by the older gates) | Being added |

## Open defects and limits

| Item | Effect today |
|---|---|
| Quarterly cash-flow figures are filed as year-to-date totals | The lane declines, because subtracting one total from the next is not built |
| Many chunks do not contain their table's "(in millions)" note | A true "$416,161 million" can be rejected: 27.8% of true scale statements in the engineer's measurement. The bare figure still passes. Possible improvement, not built: carry the note into the chunk |
| The number check does not know what a figure refers to. In the text lane it does not see direction either | "Rose 5%" passes where the filing says "fell 5%". The full list is in [answering.md](../production/lld/answering.md#4-checking-stagescheckpy) |
| The agent's rounding rule may be too strict | "Grew 6%" for 6.43% fails, and so does "$6 billion" for 6.03 billion. Each costs the one retry. Watch this once a real LLM is connected |
| Net sales of Costco, Deere and Caterpillar are not held as facts | The lane declines and does not offer total revenue in their place |
| `all_words` keyword search needs every word of the question in one chunk | It returns rows for 4 of the 26 text questions; `any_words` for all 26 |
| `cash_and_equivalents` is in the registry, but no question or agent action can reach it | "Cash and equivalents" is answered as not available |
| Graph names are not merged | Google and Alphabet are two companies; a few parent companies are listed as competitors |
| The old entry point `answer()` still sends text to Gemini without checking the numbers in the reply | Only for callers that choose it; `ask()` and the API do not use it |
| The container cannot answer text questions yet | It gets 503 `not_ready` until a chunk set is built through the HTTP embedder, which needs a model server |
| Database passwords are defaults written in the repository | Acceptable on this laptop only, where the port is reachable from this machine alone. See [the runbook](../production/04_runbook.md#8-before-this-leaves-the-laptop) |
| Product growth cannot be calculated | The agent may repeat a growth rate that a filing states, but not work one out |

## Waiting for the owner

1. **Which Gemma model and size to host.** Without an LLM, no written-answer or agent row can be
   measured beyond a few Gemini calls.
2. **Whether to load fiscal 2023.** Without it, growth over several years cannot be answered.
3. **Review the draft answer keys:** quotes for the 26 text questions, 74 route labels (the right
   lane for each question), 14 multi-step questions, and the new set `relationships`: 4 questions
   that the stored graph links can answer, scored by the share of expected companies named. Four
   existing keys look wrong to the engineer: F07, F08, F09 and F18. Question Q19's key is a rounded press-release figure
   ($16,200 million; the lane computes $16,215 million).
4. **Grade about 20 written answers by hand**, to calibrate the judge (the LLM that grades
   answers), once written answers exist. Also spot-check the generated questions once they exist.
5. **Check the eleven metric-registry rows added in R1.** They are marked `r1-auto` in
   `fixtures/metric_mappings.yaml`:
   - four from earlier in R1: cost of revenue and net income for Caterpillar, cost of revenue for
     Walmart and for NVIDIA;
   - seven for the metrics `net_sales` and `sales`: a default for each that declines, Apple and
     Walmart for both, and Johnson & Johnson for `sales`.

   The other 18 rows still wait for your first review too.
   Fifteen company and metric pairs have no annual figure under the registry's tag, so the lane
   declines them; [numbers_engine.md](../production/lld/numbers_engine.md#2-the-metric-registry)
   lists them. Some may need a row of their own (for example Caterpillar's equity).
6. **Whether to load net-sales facts for Costco, Deere and Caterpillar.** The figure stands only in
   their filing text, so the numbers lane declines it.
7. **Whether to build the year-to-date subtraction**, so that quarterly cash-flow items can be
   answered.
8. **What to do with graph questions F29 to F32.** The filings do not name those suppliers and
   customers, so they cannot be answered from our data. With the graph on, the system abstains
   (`no_links`), while the question bank expects a refusal.
9. **The older gate items**, all in [m0_signoff_checklist.md](m0_signoff_checklist.md):
   - gate 2: 20 spot checks, the Tiingo key, the staged press-release rows, and your
     countersignature on the Johnson & Johnson restatement;
   - gate 3: freeze the search baselines.
10. **Push the branch and open a pull request.** None of the R1 commits is on `main`. The branch
   also carries two older commits, `68cc0ea` and `03558ef`.
11. **`CLAUDE.md` and the learning documents** still describe the older plan, L1 to L5.

Also yours, from before R1: the `protect-main` rule on GitHub, and a position for the showcases,
E2 and E3. The cloud plan (`cloud_migration/`) calls itself ADR-0024, a number already taken; it
needs the next free one.

## Recent changes

- **2026-12-24**: R1 built by agents on `r1/target-design`; first six results rows; production
  documents rewritten to match. Two reviews, and three sets of fixes after them.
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
