# Status: where the project is right now

This page says where the project stands, the order of the steps, and what waits for whom. It never decides a
design. It is updated at every step change and whenever a blocker changes (ADR-0007; an ADR is a short numbered
record of one decision). Last updated: **2026-12-28**.

## Now, in short

- **R1 is built and checked.** R1 is the step that rebuilt the text lane (the path that answers from the
  filings' text) as six switchable stages, and added an agent lane, where an LLM (large language model)
  plans several steps. The system as built is described in the
  [high-level design](hld.md) and, part by part, in the
  [low-level design](lld/README.md).
- **It runs without any LLM.** Exact numbers work, and a text question returns the best passages with their
  sources. An LLM of our own, Gemma 3 12B, is connected since 28 December 2026; it has not answered a question yet.
- **Seventeen of the twenty configurations have a result.** All scores are provisional, because the owner's samples of the answer keys are
  still open. The best search so far lets the reranker read 50 pieces ([Card 2](experiments.md#card-2-a-larger-pool-for-the-reranker)).
- **No step waits for a manual check by the owner any more** ([ADR-0032](adr/ADR-0032-three-checks-no-manual-verification.md), 25 December 2026). Answer keys are checked by
  code, by a second agent, and by the owner on a random sample of about 25. The judge, the agent that grades written answers, is
  tested with planted mistakes. Two sets, `generated` (120 questions) and `golden_text` (40), have passed the checks by code and by a
  second agent; the owner's samples are open.
- **The agent has answered one question with a real LLM,** in a trial. It has no results row. Nobody should
  rely on it yet.
- **The three models answer from the GPU server** since 28 December 2026: the embedder, the reranker and
  `gemma-3-12b-it`. All 14 checks of `make models-check` pass through the tunnel, and the laptop's `.env.dev` points
  there. All three chunk sets are indexed with them, word weights included, and all experiments since then were run with
  them. The server's own report is not here yet.
- **The work is on the branch `ui1/showcase-site`,** which contains R1. It is on GitHub since 24 December 2026, and the owner
  pushes later commits from time to time. The automatic checks (CI) run on pull requests.
- **Two plans were approved on 24 December 2026:**
  - **EV1** (evaluation, step 1): [every evaluation experiment](plans/EV1_evaluation_experiments.md), step by
    step, each ending in a chart ([ADR-0028](adr/ADR-0028-evaluation-experiments.md)). It is running: the cards are in [The experiments](experiments.md);
  - **UI1** (user interface, step 1): [a showcase website](../frontend/docs/showcase_site_plan.md) with animated
    flows and the results as a dashboard ([ADR-0029](adr/ADR-0029-showcase-site.md)). **It is built** on the branch and
    passes its own checks. It is not published yet: that needs the merge into `main` and one setting on GitHub.
- **Next in EV1:**
  1. Tune how the two result lists are combined; Card 1 shows why.
  2. Give the writer 16 pieces of 400 tokens instead of 8 of 800, the same amount of text; Card 4 shows why.
  3. Put the imagined answer (HyDE) in front of the reranker that reads 50 pieces.
  4. Test the judge with planted mistakes, then grade written answers.

  The checks that agents do next, and the few items that are yours, are listed below. The order of all steps is in [The steps](#the-steps).

## What is built, and what shows that it works

"Tests" are automatic checks of small pieces. A **gate** is a script that proves a build step still keeps its
promises. A **stand-in** is a small fake model with prepared replies.

| Part | State | Shown by |
|---|---|---|
| Entry function, settings, configurations, traces | Built | Gate R1; tests |
| Numbers lane, quarterly cash flow included | Built | Gates 4, 5 and R1. 197 adversarial questions: 47 answered, no wrong or partial figure found (engineer's measurement, commit `f74139f`) |
| Text lane: all versions of all six stages | Built | Gate R1 runs every version with stand-ins; every search configuration measured with the real models |
| Number and citation check | Built | Gate R1; 3 of 24,093 true sentences rejected (`c8ed0ef`); 2.8% of true "$X million" statements rejected (`ddcb33d`) |
| Agent lane | Built; **one question answered by a real LLM, in a trial** | Gate R1; 204 correct sentences pass its check and 176 wrong ones fail |
| Models in this process: embedder, reranker | Built; run for real | Results rows |
| Models over HTTP, and our own model server | Built; answers from the GPU server; the index of `standard` and the experiments of 28 December are made with it | `make models-check`, 28 December 2026: 14 of 14 through the tunnel; tests and gate R1 with stand-ins |
| Gemini client | Built; run for real | Graph extraction, four written answers, the agent's trials |
| Client for an LLM of our own | Built; has met Gemma 3 12B in the checks, **not in a real question** | `make models-check`; tests |
| Chunk sets (ways of cutting the filings) | `standard`, `small`, `parent_child` complete, each for the laptop's and for the server's embedder; the server's with word weights | Table `chunk_sets` |
| API, container, MCP server (tools for other LLM applications) | Built | Tests; gate R1; image built, 247 MB |
| Evaluation runner, scoring, report | Built; run for real | [`report.md`](../evaluation_results/report.md) |
| Judge and question generator | Built, as a handover by files to Claude Code agents ([ADR-0031](adr/ADR-0031-claude-code-as-judge-and-question-writer.md)); agents wrote the 120 questions of `generated`; **no agent has graded an answer yet** | Tests, without a database; the frozen set |
| Checks of answer keys and of staged figures; test of the judge with planted mistakes | Built ([ADR-0032](adr/ADR-0032-three-checks-no-manual-verification.md)); the checks were used on `generated`, the test of the judge not yet | Tests; `golden/set_states.yaml` |
| Graph example | Built and filled | 129 links, 106 companies; its four questions measured |

**Last full checks,** all run on 24 December 2026 by the orchestrator, the agent that coordinates the others:

| Check | Result |
|---|---|
| Whole test suite, and code style | 2,373 tests pass; clean |
| Gate R1 | 47 of 47: 38 checks without loaded data, 9 with it |
| Gate 0 | 5 of 5 |
| Gate 1 | 8 of 8 |
| Gate 2 | 6 of 10. Three red checks wait for a second agent: 20 stored facts, press-release rows, the Johnson & Johnson restatement. One waits for the Tiingo key |
| Gate 3 | 4 of 5. The red check is the frozen baseline. It waits until `golden_text` is confirmed |
| Gate 4 | 6 of 6 |
| Gate 5 | 7 of 7; the router chose the expected lane for 60 of 60 questions |

The whole suite, gate R1 and gate 5 were run again after the day's last code change; the other gates on the
commit before it. **On 25 December 2026** the test suite was run again after the change to the checks: 2,605 tests pass,
on a temporary, empty database. The gates were not run, because the project's database was off.

**On 28 December 2026,** after experiment cards 3 and 4: 2,737 tests pass (2,035 without a database, 702 with one), gate R1 passes 47 of 47,
and all 228 browser tests of the website have passed, in Chrome only. The other gates were not run again.

## The steps

This table is the order of the work. What a step must deliver stands in its plan.

| # | Step | What it is | State | Waits for |
|---|---|---|---|---|
| | **M0** | The first working version: data, search, numbers, answering | Built | |
| | **E1** | Branches, pull requests and four automatic checks (CI) | Merged (PR #1, #2) | |
| | **I1** | Better section boundaries in the filings | Merged (PR #3) | |
| 1 | **R1** | Staged text lane, agent lane, API, traces, evaluation | **Built** | A pull request into `main`, together with UI1 |
| 2 | **UI1**, phases 1 to 3 | The [showcase website](../frontend/docs/showcase_site_plan.md): data export, skeleton and map, home and one flow. Before or beside the cloud step | **Built** on `ui1/showcase-site` | Nothing. The points of section 8 of its plan are settled |
| 3 | **Cloud step** | Move the system to the cloud gradually | From the night of 26 December 2026 | Its own ADR, and the [open points](#open-points-of-the-cloud-step) below |
| 4 | **EV1** | The [evaluation experiments](plans/EV1_evaluation_experiments.md), one after the other, each with a chart. Continues through and after the cloud step | Started: the checks of the keys and the test of the judge are built. Search is measured for every technique on `standard` chunks | The model server on the GPU machine; for answers, the LLM. Question sets and new scores can be prepared before |
| 5 | **UI1**, phases 4 to 8 | The other flows, results, recorded answers, future and practice, publishing | **Built** on the same branch. Its data is exported once more when the question sets are checked | For publishing: the merge into `main`, and the setting on GitHub |
| | **E3** | A version tag produces a container image ([ADR-0021](adr/ADR-0021-engineering-track-and-ci.md)) | After EV1, unless the owner says otherwise | |

### Open points of the cloud step

The draft is [`RAG_AWS_Deployment_Plan.md`](../cloud_migration/RAG_AWS_Deployment_Plan.md): a container service behind
a load balancer, a managed PostgreSQL database, and secrets kept in a vault. It was written before R1.

**To be corrected in the draft:**

- the application container no longer holds a model, so the model servers need a home;
- the cost estimate and the expected bottleneck change with them;
- the default database passwords must be replaced ([runbook](runbook.md#8-before-this-leaves-the-laptop));
- it calls itself ADR-0024, a number that is taken. The next free number is 0034.

**To be decided:**

- where the embedder, the reranker and the LLM run in the cloud;
- the platform, ECS or Kubernetes;
- the cost estimate, which does not include GPU hosting.

The mode without an LLM gives this step a working system even before model hosting is settled. The step needs its
own ADR, because ADR-0021 put hosting out of scope.

## What is loaded

The amounts are in [section 3.2 of the HLD](hld.md#32-what-is-loaded), the high-level design. Two things are missing:
market prices (no Tiingo key), and 63 press-release figures that are staged and wait for the check by a second agent.

## Scores (provisional: do not quote)

The results and what may be concluded from them are in [section 12.5 of the HLD](hld.md#125-results-so-far); the full
record is [`report.md`](../evaluation_results/report.md).

### Not measured

| Configuration | What it needs |
|---|---|
| `with_groundedness`, `with_model_router`, `with_agent` | A run with whole answers, and a judge that has passed the test with planted mistakes |
| The quality of written answers | A judge that has passed the test with planted mistakes |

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
| The router knows questions about customers only by certain phrases, such as "concentration among" | "Which cloud companies are NVIDIA's largest customers, and what share of its revenue does each of them bring?" is asked back for a period, although no filing names them |
| The container cannot answer text questions yet | It needs a chunk set built through the HTTP embedder |

## Checks that agents do next

These once waited for the owner. An agent starts them; the commands are in the [runbook](runbook.md#check-the-answer-keys-of-a-set).
All but the press-release check need the database.

| Check | What is known already |
|---|---|
| Three checks for `golden_numbers`, `multi_step`, `relationships` | All three are drafts. Q19 has a rounded key, and check 1 cannot verify the exact figure yet: it is the year less three quarters |
| The gate's figures: 20 stored facts, the Johnson & Johnson restatement, the press-release rows | Of 38 press-release figures code refuses 3 (earnings per share, two of Apple and one of Costco), because the quote is not in the release word for word. They must be repaired or removed |
| Test of the judge with planted mistakes | Can start: the keys of `golden_text` have passed checks 1 and 2 |
| The 29 rows of the metric registry, marked "[HUMAN] pending" | *Proposal, not built:* a further kind of `make records-tasks`. Code finds the fact behind each row in a filing; a second agent reads whether the printed line is the metric. Whether Microsoft's sales and revenue are one line is part of it |
| `execution_v0`, 25 lookups of gate 4 | *Proposal, not built:* the same way as the 20 facts |

## Choices with a default

Nothing waits for these. The default holds until the owner says otherwise.

| Choice | Default |
|---|---|
| Load fiscal 2023, for growth over several years, and net sales for Costco, Deere and Caterpillar | No |
| "Walmart's Sam's Club" as a competitor of Costco of its own | Yes, as today |
| Graph questions F29 to F32: the system abstains, the question bank expects a refusal | Both count as the same outcome, as today |
| Should a changed LLM request stop strict mode? If a server refuses a separate system message or JSON mode, our client changes the request and sends it again | No; the trace records it |
| A plain-RAG baseline where an LLM does arithmetic, for measurement only | No. The rule "no model does arithmetic" stands, and only the owner can lift it |
| A second embedding model; a public question set (FinanceBench) | Not now |
| Should "What was Apple's Q3 2024 revenue?" be asked back? The second agent said no, twice: Apple itself calls the quarter to June 2024 its third quarter of 2024, so answer and name the dates. Today the router asks back for "Q3 2024" and answers for "the third quarter of 2024" | As today. The question left the test set (F39), because its key was disputed |
| A place in the order for E3 | After EV1 |

## Waiting for the owner

Only what an agent cannot do:

1. **The tunnel, and the server's report.** Docker and the tunnel have to stay open while experiments run. The report that the session on the GPU machine wrote
   ([step 9](GPU/README.md#9-write-the-report)) says which card, precision and software stand behind the scores.
2. **Keys and accounts:** a Tiingo key for share prices. Gemini's free quota is used up quickly; a larger one needs your account.
3. **Push the newest commits and open the pull request.** CI has not run on R1, and UI1 cannot be published before. The push of 28 December, `41214a7`, still says that
   smaller chunks beat the default; the commits after it withdraw that.
4. **Settings on GitHub:** GitHub Pages for the website, and the `protect-main` rule.
5. **Two spot checks,** 25 keys each, 10 to 15 minutes each. The sheets are ready in `evaluation_results/spot_checks/`:
   `generated_5d35eca4.pdf` and `golden_text_e6e61345.pdf`. Until then all scores are provisional.

## Recent changes

- **2026-12-28**: the claim that smaller chunks rank better is withdrawn: 11 won and 2 lost on 26 questions became 23 won and 20 lost on 60 new ones
  ([Card 4](experiments.md#card-4-how-large-should-a-piece-of-text-be)). A check by code repairs most of the harm that invented years did, and rewording still does not
  pay ([Card 3](experiments.md#card-3-throwing-away-invented-years)). Gemma at temperature 0 does not repeat itself, so recorded replies are played back to compare fairly.
- **2026-12-28**: the first three [experiment cards](experiments.md). The new machine gives the same scores. Our "hybrid" search was plain search by
  meaning for 59 of 60 questions. The LLM adds wrong years when it rewords a question. The reranker helps once it reads 50 pieces instead of 20.
- **2026-12-28**: the second agent refused 9 of the 40 hand-written text keys. Four quotes and one question are repaired. For the other four the agent had
  not been shown our definitions or the nearest passages; now it is. One more question was disputed and is replaced. All 40 pass now.
- **2026-12-28**: the larger question set exists: 120 questions written by agents, 12 for each company. The second agent refused 16
  keys; 15 had one cause, which is repaired, and all 120 pass now. The set is split into a tuning half and a final half
  ([ADR-0033](adr/ADR-0033-tuning-and-final-half.md)). Each experiment gets a card in [The experiments](experiments.md).
- **2026-12-28**: the GPU server is connected. The embedder, the reranker and Gemma 3 12B pass all 14 checks through the
  tunnel. The first tunnel opened without an error and still reached nothing, because it named the server where
  `localhost` was needed; the [GPU page](GPU/README.md#13-when-something-is-wrong) now lists this case.
- **2026-12-28**: the website is redesigned to be understood with little reading. The home page is one living picture; every other
  page starts with its picture. Explanations stand in notes on the boxes, which open when pointed at or pressed, and a switch
  shows all of them. A test holds a limit of visible words for each page, for example 150 on the home page and 180 on a flow. How
  it is built: [design notes](../frontend/docs/design_notes.md). Checked in Chrome only.
- **2026-12-28**: a learning note on [how the three models are chosen](learning/how_the_models_of_a_rag_system_are_chosen.md): the
  families of embedders, rerankers and LLMs, and 25 interview questions with answers. HLD 11.2 to 11.4 are fuller. The steps for the
  GPU machine now use Gemma 4, which needs no account or login. The data of the website has to be exported again (`make site-data`,
  needs the database), because the HLD changed.
- **2026-12-27**: the README is now the front page for visitors: a recorded answer, the design, examples and the
  measurements as pictures drawn from the data (`make readme-pictures`). A test holds its figures and links to the data.
- **2026-12-27**: the steps for the GPU machine are written ([docs/GPU](GPU/README.md)), with a check of the model
  servers that uses our own clients (`make models-check`). Neither has run on a GPU yet.
- **2026-12-25**: the showcase website is built: home, map, ten flows, results, recorded answers, decisions, glossary,
  future scope and a practice page. It is not published yet.
- **2026-12-25**: no step waits for a manual check by the owner ([ADR-0032](adr/ADR-0032-three-checks-no-manual-verification.md)). Answer keys pass three checks, the judge is
  tested with planted mistakes, and a second agent checks the figures that gate 2 left to a person. The checklist of 159 items is
  removed.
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
