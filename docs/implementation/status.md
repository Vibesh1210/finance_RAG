# Status: where the project is right now

State only; never an authority on design or plan. Updated at every step change and whenever a
blocker changes (ADR-0007; an ADR is a short numbered record of one decision). Last updated:
**2026-12-24**.

## Now, in short

- **R1 is built and checked; six configurations are still to be measured.** R1 is the step that rebuilt the text lane (the path that
  answers from the filings' text) as six switchable stages and added an agent lane, where an LLM
  (large language model) plans and calls the other lanes as tools. The system as built is
  described in [`docs/production/02_hld.md`](../production/02_hld.md).
- **It runs without any LLM.** Exact numbers work, and a text question returns the best passages
  with their sources. The LLM that will do the writing has not been chosen yet.
- **The agent met a real LLM for the first time, and our own check refused its correct answer.** The
  check is corrected, but has not been tried live again, because Gemini's free quota for the day was
  used up. Nobody should rely on the agent lane before it has a real evaluation row.
- **Eleven of the seventeen configurations have a result** on at least one question set. All scores are
  provisional. One difference passes the significance test: smaller chunks (`small_chunks`) put the
  right section higher in the list. It needs confirming on a second question set.
- **Two reviews of the finished code led to four sets of fixes**, and the agent's first real run to one
  more. All are committed.
- **Nothing is pushed.** All R1 commits are local, on the branch `r1/target-design`.
- **Nothing is running.** What is not measured, and why, is under "In progress".
- **Next, in this order:**
  1. Bring up the model server (embedder, reranker, Gemma) and point `.env.dev` at it.
  2. Build `standard` for that embedder (`make index SET=standard`), and the sparse vectors. Sparse
     vectors cannot come over HTTP: for them, run this project on the server itself, or on this Mac
     in a long quiet run. Measure `today` again with the new embedder before comparing anything.
  3. Run the remaining rows and the generated question set. More questions are what lets a real
     difference pass the significance test.

  Your items below come alongside. The cloud step is planned from the night of 26 December 2026.

## What is built, and what shows that it works

"Tests" are automatic checks of small pieces. A **gate** is a script that proves a build step
still keeps its promises. Counts come from the commit messages on the branch.

| Part | State | Shown by |
|---|---|---|
| Entry function, settings, configurations, traces | Built | Gate R1; tests |
| Text lane: all versions of all six stages | Built | Gate R1 runs every version on a small corpus with stand-in models |
| Number and citation check on written answers | Built | Gate R1; on real text, 3 of 24,093 sentences with digits were rejected against their own chunk (engineer's measurement, commit `c8ed0ef`) |
| Numbers lane: answers only when it can account for every word of the question | Built | 197 adversarial questions, written before the code was tried on them: 47 answered, each answer read, no wrong or partial figure found (engineer's measurement, commit `f74139f`) |
| Agent lane | Built; **one trial of two questions with a real LLM**, no results row | Gate R1; tests with a stand-in LLM (a small fake that returns prepared replies), and tests that replay the two refused answers of the trial |
| Models in this process: embedder and reranker | Built; run for real | Vectors from `cpu` and `mps` have cosine 1.0 (commit `37875b6`) |
| Models over HTTP (embedder, reranker, LLM) | Built; **have not met a real server** | Tests against a fake server |
| Gemini client | Built; run for real | About 21 calls: 11 graph extraction (commit `1ace9f0`), 1 client check (`03a28eb`), 4 written answers (`efe8af4`), 5 in the agent trial |
| Chunk sets (ways of cutting the filings) | Built: `standard`, `small` and `parent_child` are complete. No set has sparse vectors | Database table `chunk_sets` |
| API and container | Built | 70 tests with the MCP server; image built, 247 MB (commit `21e747e`) |
| MCP server (offers our tools to other LLM applications) | Built | Same tests; gate R1 |
| Evaluation runner, scoring, report | Built; run for real | 14 rows in [`report.md`](../../evaluation_results/report.md) |
| Judge and question generator | Built; **have only met a stand-in LLM** | 62 tests in the evaluation files (commit `8174d5e`) |
| Graph example | Built and filled | 139 links between 117 companies, from 7 filings |

**Last full checks**

| Check | Result | When |
|---|---|---|
| Whole test suite, and lint | 2,038 tests pass; lint clean | 24 December, last commit (run by the orchestrator, the agent that coordinates the others) |
| Gate R1 | 38 of 38 | Same |
| Gate 0 | 5 of 5 | 24 December (orchestrator's run) |
| Gate 1 | 8 of 8 | Same |
| Gate 2 | 6 of 10; the four red checks are yours: spot checks, Tiingo key, press-release rows, Johnson & Johnson countersignature | Same |
| Gate 3 | 4 of 5; the red check is yours: no frozen baseline | Same |
| Gate 4 | 6 of 6 | Same |
| Gate 5 | 7 of 7; router 60 of 60 | Same |

Gates 0 to 5 give the same results as before R1.

## In progress on 24 December 2026

**Nothing is running.** Six of the seventeen configurations have no row, and one row is old:

| Not measured | Why | What it needs |
|---|---|---|
| `keyword_learned_sparse` | The sparse vectors (learned word weights) could not be built. On this 8 GB Mac, with little memory and 4.4 GB of disk left, the build made about 0.37 chunks per second: about five hours for the set. A background run was stopped twice for low memory. 303 of 7,037 chunks (Apple's) are done. The set is still registered as having none, so the configuration refuses to run | A stronger machine or a long quiet run. `make index SET=standard SPARSE=1` continues where it stopped; `TICKERS=MSFT` does one company |
| `with_multi_query`, `with_hyde`, `with_groundedness`, `with_model_router`, `with_agent` | Gemini's free quota for the day is used up | A working LLM |
| `with_rerank`, again | Its row comes from earlier code (`881dbad`) and estimated token counts. Its search scores stand; "answer in passages used" cannot be compared with the newer rows | A machine with room for two models |
| The generated question set, and the judge (the LLM that grades answers) | No working LLM | The LLM, and your checks |

## The steps

| # | Step | What it is | Status |
|---|---|---|---|
| | **M0** (phases 0 to 5) | The first working version: data, search, numbers, answering | Built |
| | **E1** | Branches, pull requests and four automatic checks (CI) | Merged (PR #1, #2) |
| | **I1** | Better section boundaries in the filings | Merged (PR #3) |
| 1 | **R1** | Staged text lane, agent lane, API, traces, evaluation | **Built; checks and evaluation continue** |
| 2 | **Cloud step** | Move the system to the cloud gradually | From 26 December 2026; needs its own ADR |
| 3 | **Evaluation runs** | One results row per configuration | 11 of 17 have a row on at least one question set |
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
| Chunks in the set `small` | 11,932, complete |
| Chunks in the set `parent_child` | 24,674 small ones (children) inside 4,226 larger passages (parents), complete |
| Metric registry rows (which tag means which metric) | 29 |
| Graph | 117 companies, 139 links (125 competitor, 14 supplier) |
| Market prices | None (no Tiingo key) |
| Press-release figures | 63 staged, 0 loaded (they wait for your check) |

## Scores (provisional: the answer keys are drafts, do not quote)

From [`evaluation_results/report.md`](../../evaluation_results/report.md).

**Text questions, search only** (26 questions, code `99c7335`; `child_chunks` and `parent_child`:
`fd67708`; `with_rerank`: `881dbad`).
**Recall@10** is the share of the right filing sections among the ten best sections found. **MRR** says
how high the first right section stands: 1 for first place, 0.5 for second. **Answer in top 10**
is stricter: is the sentence that answers the question inside one of the first ten chunks?

| Configuration | Recall@10 | MRR | Answer in top 10 | Compared with `today` |
|---|---|---|---|---|
| `today` (baseline) | 0.67 | 0.40 | 0.37 | |
| `meaning_only` | 0.63 | 0.32 | 0.37 | Within noise |
| `keyword_any_words` | 0.67 | 0.45 | 0.46 | Within noise; answer in top 10: 5 won, 2 lost |
| `with_decompose` | 0.67 | 0.47 | 0.38 | Within noise |
| `with_dedup` | 0.67 | 0.40 | 0.37 | No difference |
| `small_chunks` | 0.69 | **0.49** | 0.40 | Recall: 3 won, 2 lost, within noise. **MRR: 11 won, 2 lost, passes the test** |
| `child_chunks` | 0.62 | 0.38 | 0.27 | Within noise, but lower on every score. Recall: 2 won, 4 lost |
| `parent_child` | 0.62 | 0.38 | 0.27 | Its parent is `child_chunks`: same search. Answer in passages used 0.40 against 0.27: 4 won, 0 lost, within noise |
| `with_rerank` | 0.73 | 0.39 | 0.40 | Within noise: 2 won, 0 lost on recall. To be measured again |

**About `small_chunks`.** This is the first difference that passes the sign test (a check whether luck
alone could explain it). With many rows, about one in twenty passes by luck. It has to be confirmed on
another question set before it is a reason to change the default.

**The chunk sizes together.** Medium chunks (400 tokens) rank best here. Very small ones alone (200
tokens) find the answer sentence less often. Handing over the larger passage around each small one
(`parent_child`) brings the context back. With 26 questions and draft keys this is a direction to
confirm, not a conclusion.

**Whole answers**

| Questions | Configuration | Result |
|---|---|---|
| 20 on exact numbers | `today`, `passages_only` | 19 of 20 as expected, no model used. The miss is Q19, whose key is a rounded figure |
| 40 of the text set | `passages_only` | 40 of 40 as expected. This says that the right **kind** of reply was given, not that the passages hold the answer |
| 4 on relationships | `with_graph` | Right lane 4 of 4; named all expected companies; no model used |
| 4 on relationships | `today` | Text lane; Gemini wrote four answers, all passed the check; named half of the expected companies |

Four questions cannot show a significant difference. Nothing newer than the question's date was found in
any run (0 look-ahead leaks). The quality of written answers is not measured yet.

## Fixed on 24 December 2026, and what remains

Two reviewers read the code and the documents. They found no way to see data newer than the
question's date. What they did find is fixed in four commits: `f74139f` (numbers lane), `c8ed0ef`
(answer checks), `c878239` (plumbing) and `3768be7` (closing pass). `88b8a00` follows from the agent's
first real run.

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

| **Closing pass.** With the agent on, growth of net sales could be calculated from total revenue | The agent's tools know `net_sales` and `sales`. A look-up of revenue in their place is refused, unless both are one line in the filing |
| `groundedness_not_checked` (the LLM check was asked for but could not run) came from the API only | The text lane gives it, so `ask()`, the evaluation and the API all show it |
| `passages_only` gave `no_llm` even if an LLM existed | It has its own reason, `passages_only` |
| Gate R1 did not cover the reviewers' cases | 38 checks instead of 24 |
| The evaluation looked up answer keys without the question's date | It filters by the date. The other reads without a date (loading, index building, the look-ahead check itself, gates) do not feed an answer |
| **Agent's first real run.** A correct answer was refused twice | See below |

**The agent's first run with a real LLM.** This was a trial of two questions, not a results row.

- *"How fast did NVIDIA's revenue grow in fiscal 2025?"* Gemini looked up two years, had our code
  calculate the change, and wrote: 114.2%, from $60.92 billion to $130.50 billion. That is correct. It
  cited only the calculation, `[r3]`, and not the two revenues behind it. Our check refused it twice, and
  the system abstained. Now a cited calculation stands for the figures it was made from.
- *"How did Apple's gross margin in fiscal 2025 compare with fiscal 2024?"* went to the text lane and was
  answered with citations (46.9% against 46.2%). It counts as a miss only because the draft key expects
  another lane.
- **What it teaches:** checks that were tuned on prepared replies were too strict for a real model on its
  first try. The correction is proven by tests that replay the two refused answers and by gate R1, **not
  by a live run**.

## Open defects and limits

| Item | Effect today |
|---|---|
| Quarterly cash-flow figures are filed as year-to-date totals | The lane declines, because subtracting one total from the next is not built |
| Many chunks do not contain their table's "(in millions)" note | A true "$416,161 million" can be rejected: 27.8% of true scale statements in the engineer's measurement. The bare figure still passes. Possible improvement, not built: carry the note into the chunk |
| **The text lane's check proves that a number stands in a cited passage, not what it means** | "Net income was 416,161 million" (that is revenue) and "Revenue fell to 416,161 million" (it rose) are accepted. The planned answer is a second check by an LLM (`with_groundedness`). It needs a working LLM and is not measured. Full list: [answering.md](../production/lld/answering.md#4-checking-stagescheckpy) |
| The agent's check does not catch a figure for the wrong company or year, if the citations cover its result | A reader has to compare the sentence with its source |
| The agent's rounding rule is strict on purpose | "$6 billion" for 6.03 billion is refused. The LLM is told how to write it and has one more try. Watch this in the first real row |
| Gemini's free quota is small | On 24 December it was used up after about 21 calls (HTTP 429), so the agent could not be tried again that day |
| Net sales of Costco, Deere and Caterpillar are not held as facts | The lane declines and does not offer total revenue in their place |
| `all_words` keyword search needs every word of the question in one chunk | It returns rows for 4 of the 26 text questions; `any_words` for all 26 |
| `cash_and_equivalents` is in the registry, but no question or agent action can reach it | "Cash and equivalents" is answered as not available |
| Graph names are not merged | Google and Alphabet are two companies; a few parent companies are listed as competitors |
| The old entry point `answer()` still sends text to Gemini without checking the numbers in the reply | Only for callers that choose it; `ask()` and the API do not use it |
| The container cannot answer text questions yet | It gets 503 `not_ready` until a chunk set is built through the HTTP embedder, which needs a model server |
| Database passwords are defaults written in the repository | Acceptable on this laptop only, where the port is reachable from this machine alone. See [the runbook](../production/04_runbook.md#8-before-this-leaves-the-laptop) |
| Product growth cannot be calculated | The agent may repeat a growth rate that a filing states, but not work one out |

## Waiting for the owner

1. **Which Gemma model and size to host.** Without a real LLM, neither the agent lane nor the quality of
   written answers can be measured beyond a few Gemini calls.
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
11. **Whether a changed LLM request should stop strict mode.** Some model servers refuse a separate system
    message or JSON mode. Our client then changes the request and sends it again, at most twice, and the
    trace records it. Strict mode, used for evaluation, lets this pass today.
12. **`CLAUDE.md` and the learning documents** still describe the older plan, L1 to L5.

Also yours, from before R1: the `protect-main` rule on GitHub, and a position for the showcases,
E2 and E3. The cloud plan (`cloud_migration/`) calls itself ADR-0024, a number already taken; it
needs the next free one.

## Recent changes

- **2026-12-24**: documents tidied: those of the old plan removed, decision records rewritten (ADR-0027).
- **2026-12-24**: R1 built by agents on `r1/target-design`; first results for eleven
  configurations; production documents rewritten to match. Two reviews and the fixes after them; first
  trial of the agent with a real LLM.
- **2026-12-23**: new approach decided (ADR-0025): design, build, then the cloud step. Monitoring
  dropped.
- **2026-10-24**: order of the steps changed (replaced since by ADR-0025). A frontend learning site, Project
  Explorer, was committed unfinished on its own branch `px1/sources-preview` and parked.
- **2026-10-23**: I1 finished. Financial-statement notes measured (about 2,500 more chunks) and
  left out (ADR-0023).
- **2026-09-26 to 28**: code moved under `backend/` (ADR-0022), documents into three sections
  (ADR-0019), UI proposals written in `frontend/docs/`.
- **2026-08-16**: M0 gate green, 7 of 7.

Older history: `git log`.
