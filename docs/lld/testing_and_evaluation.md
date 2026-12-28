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
| `halves.py` | Splits a set once into a tuning half and a final half: `golden/halves.yaml` |
| `runner.py` | Runs, saves, continues |
| `scoring.py` | Scores and the comparison |
| `results.py` | `results.jsonl` and `report.md` |
| `key_state.py` | How far the keys of each set have been checked: reads and writes `golden/set_states.yaml` |
| `check_keys.py` | Checks 1 and 2 of the answer keys: by code, and by a second agent |
| `spot_check.py` | Check 3: the owner's random sample, as a sheet, and its result |
| `check_records.py` | The same check by a second agent for figures that a gate waits for |
| `second_agent.py`, `filing_text.py` | Shared by the checks: tasks and verdicts; the right passage of a filing |
| `judge.py` | The judge: tasks for the grader, and its grades |
| `planted.py`, `judge_state.py` | The test of the judge with planted mistakes, and whether a judge has passed it |
| `generate_questions.py` | A larger question set: tasks for the writer, the filters, the freezing |
| `handover.py` | Hands all this work to a Claude Code agent by files, and reads its replies |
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
long as some of its figures have not been checked by a second agent and the key for share prices is missing, so run
the later ones by themselves.

Gate 2 reads the verdicts of the second agent in `golden/record_checks.yaml`; gate 3 freezes its search baseline only when
`golden_text` is confirmed (section 4).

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

The website has checks of its own (`.github/workflows/site.yml`). They run when something in `frontend/` changes:

| Job | Runs |
|---|---|
| `build` | Types and data shapes, the build, and the comparison of every number with the data |
| `browser` | The 228 browser tests, shared between six machines. On one machine they took more than 30 minutes |
| `publish` | Only on `main`: puts the files that were tested online |

> **Good practice.** *A test must bring everything it needs.* Four database tests passed on the laptop and failed on GitHub. They took the address of the read-only user from the default setting, which is the
> project's own database, and on the laptop that database was running too. Now the address is made from the test database itself (`db_url_ro` in `conftest.py`).
>
> In an interview: "Works on my machine usually means that the test uses something it does not mention. I ran the tests in an empty environment and found it."

## 4. Question sets (`question_sets.py`)

| Set | Questions | Asks about | Answer key |
|---|---|---|---|
| `golden_text` | 40, of which 26 are scored for search, against 38 quotes. The others expect a refusal or a question back | What filings say | Sections and quotes |
| `golden_numbers` | 20 | Exact figures | Values |
| `multi_step` | 14 | Growth, margins, reasons | Values and quotes |
| `relationships` | 4 | Suppliers and competitors that the stored graph links can show | Names of companies |
| `generated` | 120, split into `generated_tuning` and `generated_final` with 60 each | Search, on a larger scale; written by a Claude Code agent from passages | Quotes |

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
```

Older entries also have a line `status: draft`. It has no meaning any more.

**Three checks make a set confirmed** ([ADR-0032](../adr/ADR-0032-three-checks-no-manual-verification.md)). The state belongs to the whole set, not to one key:

```text
 draft ──1 code──► source_checked ──2 second agent──► agent_checked ──3 owner, about 25──► confirmed
   ▲                                                                                          │
   └────────────── a key is wrong, or a file of the set has changed ◄──────────────────────────┘
```

`golden/set_states.yaml` keeps for each set a fingerprint (SHA-256) of its files and, for each check: the date, who did it,
how many keys were checked, which failed and why, and who wrote the keys. If the files no longer match the fingerprint,
the set is a `draft`, whatever the file says. The checks must be passed in this order. Only the commands write this file.

> **Good practice.** *Tie an approval to the content.* The record holds a fingerprint of exactly what was checked. Without it, someone
> corrects one key after the check, and the word "confirmed" quietly covers a key that nobody has seen.
>
> In an interview: "A check in my project belongs to a hash. If one letter of the question set changes, the set is a draft again."

**Check 1, by code** (`check_keys.py`). What code can decide depends on the kind of key:

| Kind of key | Code checks | Left for check 2 |
|---|---|---|
| Quote | It stands word for word in the named section of the named filing, which was public on the question's date | Does it answer the question? |
| Figure | It is a stored tagged fact of that company, tag and period, visible on that date | Is it the figure that the question asks for? |
| Calculated figure | The calculation, done again by code; every input is a visible fact | Is it the right formula? |
| Names of companies | A quote of the key names each company, or the quote comes from its own filing | Is the relationship the right one? |
| Outcome and lane | Only that the label exists and fits the rest of the key | Everything else. Whether a question *should* be refused is a matter of meaning |

**Check 2, by a second agent.** The tasks go out as files, as for the judge (section 7). Each holds the question, the date, the key, and the
passages around it. The brief is `prompts/check_key_agent.txt`. The agent replies `agrees`, `disagrees` or `cannot tell`, the
last two with a reason. All three are kept; only `agrees` passes.

A key that says "decline" or "ask back" has no quote to show. For these the agent gets the filings that were public on the date and the
three passages that share the most words with the question: if one of them answers it, the key is wrong. The brief also lists the
figures that the numbers lane knows, and says when our system asks back.

| Rule | Why |
|---|---|
| Writer and checker are recorded, and must not have the same name | Nobody checks their own work |
| The agent judges from the passage only, not from what it knows | A key can be true in the world and still not stand in the filing |
| A verdict belongs to a fingerprint of the task. Tasks go out only for keys without a verdict | After a repair only the repaired key is asked again. Nobody can ask until the answer pleases |
| `cannot tell` counts as failed | A doubt is a reason to repair the key or drop it |

**Check 3, by the owner** (`spot_check.py`). Code draws 25 keys at random; a set of 25 keys or fewer is read whole. The seed comes
from the fingerprint of the set, so nobody can choose the sample, and a repaired set gets a new one. The sheet goes to
`evaluation_results/spot_checks/` as Markdown and PDF. The result command says in words what the sample proves, using the
hypergeometric distribution (drawing without putting back). One wrong key sends the set back. What 25 keys can prove is explained in
[section 12.1 of the HLD](../hld.md#121-question-sets).

**Two halves** (`halves.py`, [ADR-0033](../adr/ADR-0033-tuning-and-final-half.md)). `make questions-split SET=generated` draws them once,
balanced by company and kind of question, and saves `golden/halves.yaml`; a second draw is refused. The loader accepts `<set>_tuning` and
`<set>_final` as names, so every command that takes a set also takes a half. Loading fails if the halves do not cover the set exactly. The
fingerprint and the state of the keys are those of the whole set, and the checks above refuse a half.

**In the results.** Every new row stores the state of its set (`key_state`). The report and the website look at today's state of the same
fingerprint, so a set confirmed later also frees the older rows that were measured with it.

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
                         judgements.jsonl ─8─► judge_run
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

**A judge must be tested first** (`planted.py`). Code takes good answers and plants one mistake in a copy of each. So the right
grade is known in advance:

| Kind | The mistake | Counts as caught when the judge says |
|---|---|---|
| `figure` | One digit changed; no passage holds the new figure | A claim is not supported |
| `claim` | A sentence is added that no passage states | A claim is not supported |
| `company_period` | Another company or year, everywhere in the answer | A claim is not supported |
| `citation` | A citation points to another passage of the task, which shares few words with the sentence | The citation is wrong, or the claim is not supported |
| `question` | The answer stands under another question | Relevance is "no" |

- There are 50 copies with a mistake and 20 good answers. Two copies of the same answer never stand in the same file, or the agent could compare them.
- The brief and rubric are those of real grading. The files do not say that it is a test. Which task holds which mistake stands in
  the key file, outside the agent's folder.
- The good answers come from the keys of a set (`SET=`; needs the database) or from a finished run (`RUN=`).
- The judge is `tested` when it reaches the limits in [ADR-0032](../adr/ADR-0032-three-checks-no-manual-verification.md#decision): 45 of 50 caught, 8 of 10 of each kind, at most
  2 of 20 good answers failed. `judge_state.py` holds these numbers.
- Every test adds a line to `evaluation_results/judge_tests.jsonl`, which is committed. The newest one for this judge and this version of
  the rubric and brief decides.
- `cohens_kappa` adds **Cohen's kappa** with the known grades: the agreement after taking away what chance alone would give. A worked
  example is in [the EV1 plan, step 3.1](../plans/EV1_evaluation_experiments.md#31-test-the-judge-first).

The scores of a judge that has not passed are kept apart, in `uncalibrated_scores`, shown as `UNTESTED JUDGE`, and must not be quoted.

> **Good practice.** *Fault injection.* To test a checker, give it faults that you made yourself. If you wait for natural ones, you get
> few and never learn which were missed. Count the good answers that it fails too.
>
> In an interview: "I know what my judge misses, because I planted the mistakes. I report caught by kind, and good answers failed."

**The second way.** `JUDGE=gemini` sends the answers through the [model gateway](model_gateway.md). `CappedLLM` then stops at
`MAX_CALLS` (20 by default), so a mistake cannot use up a quota. The test with planted mistakes works only for an agent, so a judge
reached this way stays untested.

## 8. Generated questions (`generate_questions.py`)

A Claude Code agent writes one question about each sampled passage, through the same handover as in section 7.
`prepare_questions` writes the tasks: the passage, company, form, section, period and the date it became public.
`take_questions` checks the replies and saves them. The brief is `prompts/write_question_agent.txt`, around the rules in
`prompts/write_question.txt`. The agent also names the kind of each question: `reason`, `risk`, `segment`, `event` or
`figure`. A reply of the wrong shape, or with the filing of another task, is listed and can be corrected.

Every other question is saved, and code filters it. Taking in shows the result at once. Freezing runs the filters
again with the database. That adds another filing with the same sentence if it became public at most 30 days before the
question's date (`SAME_REPORT`): a press release and its quarterly report count as one report, two quarters do not
([ADR-0033](../adr/ADR-0033-tuning-and-final-half.md)). With `DRY_RUN=1` freezing saves nothing. The filters:

- the answer quote must stand word for word in the passage and have at least five words;
- the question must not contain its own answer, nor repeat another question;
- at most 12 per company, so that one long filing does not dominate.

Refused questions stay in the frozen file, each with its reason. A frozen set is a draft and goes through the three checks of
section 4; the file records its writer, who may not check it. A frozen file is never overwritten, and all its
questions must come from one writer and one version of the brief. The second way is `LLM=1`, which asks the
working LLM. A known bias:
the questions come from single chunks and use their words, so they are easier than real ones and favour
keyword search. They are never mixed with the hand-written ones. Compare configurations with them; do not quote
the score alone.

## 9. Tests that pin this

`test_question_sets.py`, `test_halves.py`, `test_check_keys.py`, `test_spot_check.py`, `test_check_records.py`, `test_planted.py`, `test_handover.py`, `test_eval_runner.py`, `test_eval_scoring.py`, `test_eval.py`,
`test_lookahead.py`, and gate R1. `test_handover.py` needs no database, and its agent is a function that writes replies.
They use stand-in models and the small corpus.

## 10. Results and the report (`results.py`)

`results.jsonl` holds one `ResultRow` per run and is only ever added to. `report.md` is written from it,
shows the newest row for each configuration, set and mode, and explains its own columns. Never edit it.

| `ResultRow` field | Holds |
|---|---|
| `run_id`, `configuration`, `compared_with`, `compared_run_id` | What ran, and its parent |
| `question_set`, `question_set_sha256`, `mode`, `answer_keys`, `key_state` | On which questions; a fingerprint of the files; draft or confirmed keys; which of the three checks the set had passed |
| `code_version`, `models`, `embedder_identity` | With what |
| `scores`, `by_group` | Each score with the number of questions behind it; the same by kind of question |
| `versus_parent`, `comparisons` | Won, lost, tied, question by question |
| `latency_ms`, `tokens`, `cost_usd_estimate` | Time per stage, use, cost |
| `judge`, `judge_state`, `judge_agreement`, `uncalibrated_scores` | Who graded; `tested` or `untested`; right grades in the test with planted mistakes, such as "66 of 70" (made up); the scores of an untested judge |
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
questions, unchecked keys, nothing graded) are in [section 22.3 of the HLD](../hld.md#223-limits-of-the-evidence).

- The judge is an agent. It cannot be pinned like a call to a model, its rules are requests, and its name is what a person
  typed. The limits are listed in [ADR-0031](../adr/ADR-0031-claude-code-as-judge-and-question-writer.md#consequences).
- The number keys come from the same database that is being tested. They find mistakes in the
  machinery, not wrong source data.
- Route labels in gate 5 come from the gate itself. The labels of the question sets are judged by the second agent (check 2).
- Writer, checker and judge can be models of one family and share a blind spot. Only code and the owner's sample are independent
  of it.
- Good answers built from answer keys are quotes, so they are simpler than real answers. Repeat the test of the judge with a real
  run as soon as there is one.
- Several narrative questions are open. Other sentences could answer them as well, but only the
  quoted one counts.
- `with_agent` can only show an effect on questions that reach the agent. All 14 multi-step questions do.
- `with_model_router` runs with the agent off, so a reply of "agent" from the model is treated as
  "unclear" and goes to the text lane.
