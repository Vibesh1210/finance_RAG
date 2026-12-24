# LLD · Testing and evaluation

There are two different questions, and they need different tools. **Testing** asks: does the code do what it
promises? The answer is yes or no. **Evaluation** asks: how good are the answers? The answer is a score, and a
score needs care before it means anything.

```text
 tests        small pieces, seconds           "does each piece behave?"          yes / no
 gates        one script per build step       "is each promise still kept?"      yes / no
 evaluation   questions with known answers    "how good is it, and is A          scores
                                               better than B?"
```

Results are not on this page. The summary is in [section 12.5 of the HLD](../hld.md#125-results-so-far), the
high-level design; the full table is the generated [`report.md`](../../evaluation_results/report.md). The results
of the gates, and what has never met a real model, are on the [status page](../status.md).

Code: `backend/tests/`, `backend/gates/`, `backend/src/us_rag/eval/`.

| File in `eval/` | Does |
|---|---|
| `question_sets.py` | Loads the sets; checks every expected quote against the database |
| `runner.py` | Runs, saves, continues |
| `scoring.py` | Scores and the comparison |
| `results.py` | `results.jsonl` and `report.md` |
| `judge.py` | The judge: tasks for the grader, its grades, the calibration |
| `generate_questions.py` | A larger question set: tasks for the writer, the filters, the freezing |
| `handover.py` | Hands both kinds of work to a Claude Code agent, and reads its replies |
| `golden.py`, `harness.py`, `metrics.py`, `lookahead.py` | The older evaluation, still used by gate 5 |

## 1. Tests

| Command | Runs | Needs |
|---|---|---|
| `make test` | All tests | `make up` |
| `make test-unit` | Tests without a database | Nothing |
| `make test-integration` | Tests with a database | `make up` |
| `make check` | Code style (lint) and unit tests | Nothing |

- **A database of its own.** The test database is dropped and rebuilt from the migrations at the
  start of every session, so the migrations are tested too. Your data is never touched.
- **No real model.** Models are replaced by **stand-ins**: small fakes that return prepared
  replies or simple vectors (`models/stand_in.py`). They prove that the machinery works. They say
  nothing about quality.
- **A small corpus** (`backend/tests/small_corpus.py`) holds a few invented filings, including one
  from the future that must never appear in an answer.

## 2. Gates

A **gate** is a script that proves a build step still works.

| Gate | Proves |
|---|---|
| 0 | The project is set up: files, database, ten companies |
| 1 | The data rules: facts are append-only, fiscal periods are looked up, all tests pass |
| 2 | Ingestion: filings, calendars, section boundaries, fair access to the SEC |
| 3 | Search: question bank in order, no look-ahead, combined search not worse than its parts |
| 4 | The numbers engine: 25 exact lookups, fourth quarter, bank rules |
| 5 | The first working version: exact numbers, sources, refusals, right lane |
| R1 | Every lane, every version and every safety rule of R1, the step that rebuilt the answering side |

`make gate PHASE=4` runs one gate, and `make gate PHASE=r1` the last. On a fresh copy of the code, run
`make sync` first. `make gates` runs 0 to 5 and then R1, and **stops at the first red one**. That is gate 2 for as
long as its red checks wait for the owner, so run the later ones by themselves.

**Gate R1** (`make gate-r1`) has two groups:

| Group | Checks | Data |
|---|---|---|
| Without loaded data | 38 | Builds its own small database and drops it. Runs in CI |
| With loaded data | 9 | Reads the real database, changes nothing |

It covers: each lane answers; without an LLM there are passages and no
guesses; a future filing stays hidden and then appears once public; an invented number or citation
is stopped; the agent cannot give a company total as a product's figure; an agent that never
finishes is stopped; every planned fallback works; every version of every stage runs; the API and
the MCP server respond. If someone adds a version without a check, the gate fails. No check in it
loads a real model.

**Added after the reviews.** Each of these checks repeats a case that once went wrong:

| Group | The check |
|---|---|
| Without loaded data | A server URL that its provider ignores stops the start |
| | The agent's figure must be the value of the result it cites |
| | An invented number in words is stopped in both lanes |
| | A clarifying question never repeats a figure |
| | A NUL character (an invisible control sign) in an agent's argument costs a step |
| | The agent cannot use revenue for net sales |
| | A filing from the future is not fetched even by its ID |
| | Strict mode stops at a rewrite reply without a use |
| | The API's trace holds no rejected draft |
| | A cited calculation stands for its inputs, and one input for nothing else |
| | A quarter of cash flow is calculated from two filed totals, shown as calculated and never stored |
| | All 14 multi-step questions go to the agent; with the agent off, a comparison lists the cited figures |
| | The older `answer()` stops an invented number |
| | A note such as "(in millions)" above a passage counts only in the same section of the same filing |
| | The agent's figure must be of the company, year and metric that the sentence names |
| | An owner in brackets is not stored as the competitor |
| | Models over HTTP give the same results; no sparse index is built without sparse vectors |
| | Two evaluation runs that start at one moment get different IDs |
| With loaded data | Net sales and total revenue are not mixed up |
| | A period named by its last day is that period or none |
| | A company not covered is named, and no lone figure given |
| | A company total never answers for a part or a change |
| | The stored graph links follow today's rules for names |

## 3. CI

CI (continuous integration) means the checks that GitHub runs on every pull request. There are four
jobs (`.github/workflows/ci.yml`):

| Job | Runs |
|---|---|
| `lint` | Code style |
| `unit` | Unit tests |
| `integration` | Database tests, gates 0 and 1, and gate R1 with `--no-data` |
| `secrets` | A search for passwords and keys in new commits; weekly in the full history |

Gates 2 to 5 need the loaded filings, so they run on the laptop only.

## 4. Question sets (`question_sets.py`)

| Set | Questions | Asks about | Answer key |
|---|---|---|---|
| `golden_text` | 40, of which 26 are scored for search, against 38 quotes. The others expect a refusal or a question back | What filings say | Sections and quotes |
| `golden_numbers` | 20 | Exact figures | Values |
| `multi_step` | 14 | Growth, margins, reasons | Values and quotes |
| `relationships` | 4 | Suppliers and competitors that the stored graph links can show | Names of companies |
| `generated` | None yet | Search, on a larger scale; written by a Claude Code agent from passages | Quotes |

There is also `execution_v0.yaml`: 25 direct lookups for the numbers engine, used by gate 4.

**An answer key for a text question is a quote, never a chunk number.** (A chunk is a piece of a filing, the unit
that search returns.) Chunk numbers change whenever the text is cut differently; the sentence does not. Before a
run each quote is looked up in the filing it names; a missing quote stops the run. The filing must also have been
public on the question's date. A quote counts as found when one chunk holds it word for word; spacing, capital
letters and the shape of quotation marks do not matter.

The keys are YAML files in `golden/`. One entry, to show the shape:

```yaml
- id: S01
  question: "..."
  as_of: 2026-03-01
  expected: answer          # or abstain, clarify, typed_refusal
  route: agent
  numbers: [{value: "0.4691", unit: ratio}]
  quotes: [{accession: "0000320193-25-000079", section: "Item 1A", quote: "..."}]
  status: draft             # until the owner has confirmed it
```

**Every key is a draft** until the owner changes `status: draft` to `status: confirmed`. Each run
records whether all its keys were confirmed; if not, its row says "provisional".

## 5. The runner (`runner.py`)

The runner takes one configuration (a named choice of one version for each stage) over a fixed set of questions,
scores it, and compares it question by question with its **parent**, the configuration it is based on.

```text
 question set ──1─┬─► RUNNER ─2─► ask() or search_only() ─3─► SCORING ─4─► results.jsonl
 configuration ─1─┘                                               ▲              │ 5
                                            parent's run ───6─────┘              ▼
                                                                             report.md
```

Arrows: 1 what to ask and how; 2 one question at a time; 3 the answer with its trace; 4 one row; 5 the
readable table; 6 the parent's result for each question.

```python
run(conn, configurations, question_set, *, mode="search_only", settings, models,
    limit, resume, stages, golden) -> list[ResultRow]
```

| Rule | Why |
|---|---|
| Always strict: a missing model or a fallback is an error | A row must not show another configuration's results |
| Parents run first | A row needs something to be compared with |
| Each question is saved at once | A stopped run continues with `RESUME=<run id>` |
| Continue only with the same configuration, mode, questions and models | Otherwise two experiments would be mixed |
| A question with an error counts 0; the number of errors is shown | Leaving it out would raise the score |
| A usage limit, a lost model or a lost database stops the run | Those are not the configuration's fault |
| What cannot run gives a row "not run" with the reason | Nothing disappears in silence |
| `LIMIT=` adds no row | A part is not a result |

Each run has a folder in `evaluation_results/runs/`, which is not committed. Its name is the **run ID**:

```text
 20261224T124423.099401Z-4b82_with_graph_relationships
 └─ start, UTC, to the ──┘ └─┤ └───┬────┘ └────┬─────┘
    microsecond              │     │           └─ question set
                             │     └─ configuration
                             └─ four random hex digits
```

So two runs that start in the same moment cannot share a folder. Older IDs, which stop at the second and
have no digits, stay valid, also for `RESUME=`.

| File in the folder | Holds |
|---|---|
| `run.json` | What was asked for: configuration, models, code version |
| `questions.jsonl` | The result of each question |
| `traces.jsonl` | The full record of each question |
| `row.json` | The scores of the whole run |
| `judgements.jsonl` | The judge's grades, if any |

Three more kinds of folder stand beside the runs: `handover/` and `handover_keys/` (section 7), and
`generate_seed<seed>_per<n>/` with the sampled passages and the written questions (section 8).

Exit codes: 0 done, 2 wrong request or not ready, 3 stopped and can be continued. The commands are in the
[runbook](../runbook.md#6-evaluation).

## 6. Scores (`scoring.py`)

What each score means, with a worked example, is in [section 12.3 of the HLD](../hld.md#123-metrics). Here is how
each one is computed.

**Search,** computed by code on the ranked list

| Score | Function | Computed as |
|---|---|---|
| Recall@10 | `search_scores` | Right sections among the ten best sections found, divided by all right sections |
| MRR (mean reciprocal rank) | `search_scores` | 1 divided by the position of the first right section, averaged |
| nDCG@10 | `search_scores` | Points for each right section, fewer for lower positions, divided by the best possible total |
| Answer in top 5, top 10 | `answer_hit_at_k` | Share of the quotes that stand in one of the first 5 or 10 chunks |
| Answer in passages used | `answer_hit_at_k` | The same, for the passages handed on to the writer |
| Split answers | | Number of quotes that stand in no single chunk |
| Look-ahead leaks | | Count of chunks newer than the question's date. It must be 0 |

**Which score can see which change?** All scores except "answer in passages used" are computed on
the ranked list, before passages are chosen. `with_dedup` acts after ranking, so only "answer in
passages used" can ever show its effect.

**Answers** (mode `full`)

| Score | Function | Computed as |
|---|---|---|
| Exact number | `is_correct` | The status is as expected, and every expected value is among the results, exactly |
| Answered, refused, asked when it should | `status_matches` | Status compared with the expected one. `refused` and `abstained` count as the same. "Answered" does **not** mean "right" |
| Right lane | `route_matches` | Lane compared with the route label |
| Expected companies named | `entities_found` | For `relationships`: companies in the key that the answer names, divided by all in the key |
| Drafts rejected | | Share of checked answers with at least one failed check |
| Faithfulness | From the judge | Supported claims divided by all claims |
| Relevance | From the judge | Does it answer the question? Yes 1, partly 0.5, no 0 |

A question that ends in an error scores 0. Median and slow times (`percentile`: p50 and p95, by nearest rank) are
recorded per stage, and so are tokens. Costs are calculated from tokens and the two price settings. An own server
counts as 0; Gemini without a price is "not known".

**Is a difference real?** `compare(...) -> Comparison` gives won, lost, tied against the parent, and `p_value`.
`Comparison.verdict` uses the **sign test**: below 5% the difference counts as real, otherwise it is "within
noise". The idea and examples are in [section 12.2 of the HLD](../hld.md#122-comparing-question-by-question).

## 7. The judge (`judge.py`)

Code can check a number, but not whether a sentence is a fair summary. For that, a Claude Code agent reads each
written answer with its passages, lists the claims and marks those that a passage supports (faithfulness), and says
whether the question was answered (relevance). The writer is planned to be a different model (Gemma), because a model
tends to be lenient with its own work. The reasons and limits are in
[ADR-0031](../adr/ADR-0031-claude-code-as-judge-and-question-writer.md); the commands are in the
[runbook](../runbook.md#6-evaluation).

**The handover (`handover.py`).** An agent is not an address that a program can call, so the work goes out and comes
back by files:

```text
 saved answers ─1─► prepare_tasks ─2─► part_1.md, part_2.md ─3─► AGENT (one per file)
                         │ 4                                        │ 5
                         ▼                                          ▼
                     key file ───6───► take_judgements ◄───6── replies_1.jsonl, ...
                                             │ 7
                                             ▼
                         judgements.jsonl ─8─► judge_run, calibration
```

Arrows: 1 question, passages and answer; 2 the brief, the rubric and shuffled tasks; 3 a person hands a file to a
fresh agent; 4 what each task ID stands for; 5 one line of JSON for each task; 6 check and match; 7 good grades only;
8 the same code as for the grades of an LLM.

| File in `evaluation_results/runs/` | Holds |
|---|---|
| `handover/<id>/part_<n>.md` | A whole brief: how to work, the rubric, up to about 60,000 characters of tasks, the path for the replies |
| `handover/<id>/replies_<n>.jsonl` | Written by the agent |
| `handover_keys/<id>.json` | Task ID, answer, "is it a repeat?". Outside the agent's folder on purpose |

| Rule | Why |
|---|---|
| **Blind grading:** random task IDs, shuffled order, no run, configuration, question ID or model in the file | The grader cannot favour a version |
| One task in ten comes twice (`REPEAT=0.1`), under two IDs and never in the same part | Gives the **self-agreement**: how often the grader gives the same answer the same grade. Compared are "every claim supported?" and the relevance |
| The first copy counts for the score, the second only for the self-agreement | A repeated answer must not weigh double |
| A reply passes `parse_judgement`, the same function as for an LLM | One set of rules |
| A bad, missing, unknown or contradictory reply is listed and not taken in (exit code 3) | Correct it and take in again; only what is new is added |
| `SavedGrades` stands in the place of the LLM. An answer without a grade stops the row | A row from a part of the answers would mislead |
| Refused: tasks written with another version of the rubric or brief, a changed answer, one handover under two model names | Grades must belong to what they claim to grade |

Each line of `judgements.jsonl` records the grader (`claude-code:<model id>`, as typed by the person), the date it was
taken in, and the versions of the rubric (`prompts/judge.txt`) and of the brief (`prompts/judge_agent.txt`). A new version of
either means grading again.

**A judge must be tested first.** A person grades about 20 answers without seeing the judge's grades;
then the judge grades the same ones and the agreement is recorded. `cohens_kappa` adds **Cohen's kappa** on "is every
claim supported?": the agreement after taking away what chance alone would give (1 is perfect, 0 is no better than
chance; a worked example is in [the EV1 plan, step 3.1](../plans/EV1_evaluation_experiments.md#31-test-the-judge-first)).
It is not defined if all grades are the same. With fewer than 10 graded answers the judge's
scores are kept apart, as `uncalibrated_scores`, shown as `UNCALIBRATED`, and must not be quoted. The hand grades
go into `golden/graded_answers_v0.yaml`, which is empty today. Agreement, kappa and self-agreement stand in the note
of the run's row. The calibration belongs to one grader: another model ID needs its own.

**The second way.** `JUDGE=gemini` sends the answers through the [model gateway](model_gateway.md). `CappedLLM` then stops at
`MAX_CALLS` (20 by default), so a mistake cannot use up a quota.

## 8. Generated questions (`generate_questions.py`)

A Claude Code agent writes one question about each sampled passage, through the same handover as in section 7.
`prepare_questions` writes the tasks: the passage, company, form, section, period and the date it became public.
`take_questions` checks the replies and saves them. The brief is `prompts/write_question_agent.txt`, around the rules in
`prompts/write_question.txt`. The agent also names the kind of each question: `reason`, `risk`, `segment`, `event` or
`figure`. A reply of the wrong shape, or with the filing of another task, is listed and can be corrected.

Every other question is saved, and code filters it. Taking in shows the result at once. Freezing runs the filters
again with the database, which adds other filings that hold the same sentence:

- the answer quote must stand word for word in the passage and have at least five words;
- the question must not contain its own answer, nor repeat another question;
- at most 12 per company, so that one long filing does not dominate.

Refused questions stay in the frozen file, each with its reason. Three per company are marked for a person to look
at. Every question is a draft until a person confirms it. A frozen file is never overwritten, and all its
questions must come from one writer and one version of the brief. The second way is `LLM=1`, which asks the
working LLM. A known bias:
the questions come from single chunks and use their words, so they are easier than real ones and favour
keyword search. They are never mixed with the hand-written ones. Compare configurations with them; do not quote
the score alone.

## 9. Tests that pin this

`test_question_sets.py`, `test_handover.py`, `test_eval_runner.py`, `test_eval_scoring.py`, `test_eval.py`,
`test_lookahead.py`, and gate R1. `test_handover.py` needs no database, and its agent is a function that writes replies.
They use stand-in models and the small corpus.

## 10. Results and the report (`results.py`)

`results.jsonl` holds one `ResultRow` per run and is only ever added to. `report.md` is written from it,
shows the newest row for each configuration, set and mode, and explains its own columns. Never edit it.

| `ResultRow` field | Holds |
|---|---|
| `run_id`, `configuration`, `compared_with`, `compared_run_id` | What ran, and its parent |
| `question_set`, `question_set_sha256`, `mode`, `answer_keys` | On which questions; a fingerprint of the file; draft or confirmed keys |
| `code_version`, `models`, `embedder_identity` | With what |
| `scores`, `by_group` | Each score with the number of questions behind it; the same by kind of question |
| `versus_parent`, `comparisons` | Won, lost, tied, question by question |
| `latency_ms`, `tokens`, `cost_usd_estimate` | Time per stage, use, cost |
| `judge_agreement`, `uncalibrated_scores` | How far the judge can be trusted |
| `questions`, `errors`, `status`, `reason`, `finished_at` | How it ended |

**Reading the report,** in this order:

1. **Which table?** One per question set and mode. Never compare numbers from two tables.
2. **Is it provisional?** Today, always.
3. **Look-ahead leaks:** anything but 0 makes the row worthless.
4. **"Compared with its parent".** "Within noise" and "no difference" mean: do not claim anything.
5. **The details below the table** name the questions won and lost. Reading three of them teaches
   more than the average does.
6. **"Not run"** with a reason is honest: the row needed something that was missing.

## 11. Known weaknesses of the evaluation

How these will be worked on is planned, and not yet built, in step EV1:
[the evaluation experiments](../plans/EV1_evaluation_experiments.md). The general limits of the evidence (few
questions, draft keys, nothing graded) are in [section 22.3 of the HLD](../hld.md#223-limits-of-the-evidence).

- The judge is an agent. It cannot be pinned like a call to a model, its rules are requests, and its name is what a person
  typed. The limits are listed in [ADR-0031](../adr/ADR-0031-claude-code-as-judge-and-question-writer.md#consequences).
- The number keys come from the same database that is being tested. They find mistakes in the
  machinery, not wrong source data.
- Route labels in gate 5 come from the gate itself, not from a person.
- Several narrative questions are open. Other sentences could answer them as well, but only the
  quoted one counts.
- `with_agent` can only show an effect on questions that reach the agent. All 14 multi-step questions do.
- `with_model_router` runs with the agent off, so a reply of "agent" from the model is treated as
  "unclear" and goes to the text lane.
