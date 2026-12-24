# 03 · Evaluation and testing

There are two different questions, and they need different tools. **Testing** asks: does the code do
what it promises? The answer is yes or no. **Evaluation** asks: how good are the answers? The answer
is a score, and a score needs care before it means anything.

```text
 tests        small pieces, seconds           "does each piece behave?"          yes / no
 gates        one script per build step       "is each promise still kept?"      yes / no
 evaluation   questions with known answers    "how good is it, and is A          scores
                                               better than B?"
```

A **gate** is a script that proves a build step still works. All scores in this document are
**provisional**: the answer keys are drafts that the owner has not confirmed.

---

## 1. Tests

`make test` runs all of them: 2,373 tests, all passing (24 December 2026).

| Command | Runs | Needs |
|---|---|---|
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

**Never met for real**

- The HTTP clients for embedder and reranker have talked to our own model server over a real local
  connection, but with stand-in models behind it. The HTTP client for the LLM has only met a fake server.
- Nothing has run on a machine with a graphics processor.
- The judge and the question generator have only met stand-in models.
- The agent has met a real LLM (Gemini) in a few trials and answered one question. No real model has met
  version 6 of its prompt, nor the rule that a figure must be about the company, period and metric its sentence
  names.

## 2. Gates

| Gate | Proves | Result |
|---|---|---|
| 0 | The project is set up: files, database, ten companies | 5 of 5 |
| 1 | The data rules: facts are append-only, fiscal periods are looked up, all tests pass | 8 of 8 |
| 2 | Ingestion: filings, calendars, section boundaries, fair access to the SEC | 6 of 10; the four red checks wait for the owner |
| 3 | Search: question bank in order, no look-ahead, combined search not worse than its parts | 4 of 5; the red check waits for a frozen baseline |
| 4 | The numbers engine: 25 exact lookups, fourth quarter, bank rules | 6 of 6 |
| 5 | The first working version: exact numbers, sources, refusals, right lane | 7 of 7 |
| R1 | Every lane, every version and every safety rule of R1 | 47 of 47 |

**When they were run.** All on 24 December 2026; the whole suite, gate 5 and gate R1 again after the last change
of the code that day. Gates 0 to 5 give the same results as before
R1. In gate 5 the router chose the expected lane for 60 of 60 questions.

`make gate PHASE=4` runs one gate, and `make gate PHASE=r1` the last. On a fresh copy of the code, run
`make sync` first. `make gates` runs 0 to 5 and then R1, and **stops at the first red
one**, which is gate 2 today, so run the later ones by themselves.

**Gate R1** (`make gate-r1`) has two groups:

| Group | Checks | Data |
|---|---|---|
| Without loaded data | 38 | Builds its own small database and drops it. Runs in CI |
| With loaded data | 9 | Reads the real database, changes nothing |

It covers: each lane answers; without an LLM (large language model) there are passages and no
guesses; a future filing stays hidden and then appears once public; an invented number or citation
is stopped; the agent cannot give a company total as a product's figure; an agent that never
finishes is stopped; every planned fallback works; every version of every stage runs; the API and
the MCP server respond. If someone adds a version without a check, the gate fails. No check in it
loads a real model.

**Added after the reviews.** Each new check repeats a case that once went wrong:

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

Gates 2 to 5 need the loaded filings, so they run on the laptop only. **The R1 branch has not been
pushed yet, so CI has not run on it.**

---

## 4. Question sets

| Set | Questions | Asks about | Answer key |
|---|---|---|---|
| `golden_text` | 40, of which 26 can be scored for search | What filings say | Sections and quotes |
| `golden_numbers` | 20 | Exact figures | Values |
| `multi_step` | 14 | Growth, margins, reasons | Values and quotes |
| `relationships` | 4 | Suppliers and competitors that the stored graph links can show | Names of companies |
| `generated` | None yet | Written by an LLM from a passage | Quotes |

There is also `execution_v0.yaml`: 25 direct lookups for the numbers engine, used by gate 4.

**An answer key for a text question is a quote, never a chunk number.** (A chunk is a piece of a filing, the unit that
search returns.) The key names the filing, the section and the sentence that answers the question.
Chunk numbers change whenever the text is cut differently; the sentence does not. All 38 quotes for
the 26 questions were found word for word in the stored text (commit `8174d5e`).

**Every key is a draft** until the owner changes `status: draft` to `status: confirmed`. Each run
records whether all its keys were confirmed; if not, its row says "provisional".

**Generated questions** share words with the passage they came from, which makes them easier to find.
They are therefore never mixed with the hand-written ones, and serve only to compare
configurations. Code filters them: the quote must exist, the question must not contain it, and near
duplicates are dropped.

## 5. The scores

**Search** (computed by code)

| Score | Question it answers | Computed as |
|---|---|---|
| Recall@10 | Did we find the right sections? | Right sections among the ten best sections found, divided by all right sections |
| MRR (mean reciprocal rank) | How far down is the first right one? | 1 divided by its position, averaged |
| nDCG@10 | Are the right ones near the top? | Points for each right section, fewer for lower positions, divided by the best possible total |
| Answer in top 5, top 10 | Did we find the sentence itself? | Share of the quotes that stand in one of the first 5 or 10 chunks |
| Answer in passages used | Did the sentence reach the writer? | The same, for the passages handed on |
| Split answers | Did cutting break a sentence? | Number of quotes that stand in no single chunk |
| Look-ahead leaks | Did anything newer than the date get in? | A count. It must be 0 |

*Example.* A question has one right section, and it is third in the list. Recall@10 is 1.0, because
it was found. MRR is 1/3 = 0.33. If the first ten chunks come from that section but miss the
sentence, "answer in top 10" is 0. This is why recall alone flatters a system.

**Which score can see which change?** All scores except "answer in passages used" are computed on
the ranked list, before passages are chosen. `with_dedup` acts after ranking, so only "answer in
passages used" can ever show its effect.

**Answers** (mode `full`)

| Score | Computed as |
|---|---|
| Exact number | The status is as expected, and every expected value is among the results, exactly |
| Answered, refused, asked when it should | Status compared with the expected one. "Answered" does **not** mean "right" |
| Right lane | Lane compared with the route label |
| Expected companies named | For `relationships`: companies in the key that the answer names, divided by all in the key |
| Drafts rejected | Share of checked answers with at least one failed check |
| Faithfulness | From the judge: supported claims divided by all claims |
| Relevance | From the judge: does it answer the question? Yes 1, partly 0.5, no 0 |

A question that ends in an error scores 0, and the report shows how many did. Median and slow times
(p50, p95) are recorded per stage, and so are tokens. A cost appears if you set the two price
settings.

## 6. Is a difference real?

With 26 questions, one question moves an average by about 0.04. So a small gain may be luck. Each row
is compared with its parent, question by question, and only the questions that changed count.

**The sign test** asks: if both versions were equally good, how often would chance alone split the
changed questions this unevenly? Below 5% we call the difference real.

| Won | Lost | Chance | Verdict |
|---|---|---|---|
| 6 | 0 | 3% | Real |
| 5 | 0 | 6% | Within noise |
| 5 | 2 | 45% | Within noise |

If you compare many rows, about one in twenty passes by luck. A winner should therefore be checked
on a second question set before it becomes the default.

## 7. The judge

Code can check a number, but not whether a sentence is a fair summary. For that, a second LLM
(Gemini) reads the question, the passages and the answer, and marks each claim. The writer is planned
to be a different model (Gemma), because a model tends to be lenient with its own work.

A judge can be wrong too. So the owner first grades about 20 answers by hand, without seeing the
judge's grades. The report then shows how often both agree. **With fewer than 10 hand grades, every
judge score is stored and shown as `UNCALIBRATED`** and must not be quoted.

State: built, tested with a stand-in LLM. Nothing has been graded yet, and
`golden/graded_answers_v0.yaml` is empty.

---

## 8. Reading `evaluation_results/report.md`

```bash
make eval SET=golden_text CONFIG="today keyword_any_words"     # run; the report is rewritten
make eval-report                                               # only rewrite and show it
```

Read it in this order:

1. **Which table?** One per question set and mode. Never compare numbers from two tables.
2. **Is it provisional?** Today, always.
3. **Look-ahead leaks:** anything but 0 makes the row worthless.
4. **"Compared with its parent".** "Within noise" and "no difference" mean: do not claim anything.
5. **The details below the table** name the questions won and lost. Reading three of them teaches
   more than the average does.
6. **"Not run"** with a reason is honest: the row needed something that was missing.

Every run also leaves traces and per-question scores in `evaluation_results/runs/<run id>/`, which
is not committed. The table itself, `results.jsonl`, is.

## 9. First results

**Provisional: draft answer keys.** A configuration is a named choice of one version per step; `today`
searches as the system did before R1.

### Search, 26 text questions

Run on 23 December 2026 at 22:27 UTC with code `99c7335`; `child_chunks` and `parent_child` at 23:22 UTC with
code `fd67708`; `with_rerank` at 21:33 UTC with code `881dbad`.

| Configuration | Recall@10 | MRR | nDCG@10 | Answer in top 5 | Answer in top 10 | Answer in passages |
|---|---|---|---|---|---|---|
| `today` (baseline) | 0.67 | 0.40 | 0.46 | 0.31 | 0.37 | 0.37 |
| `meaning_only` | 0.63 | 0.32 | 0.39 | 0.25 | 0.37 | 0.35 |
| `keyword_any_words` | 0.67 | 0.45 | 0.48 | 0.38 | 0.46 | 0.46 |
| `with_decompose` | 0.67 | 0.47 | 0.49 | 0.33 | 0.38 | 0.38 |
| `with_dedup` | 0.67 | 0.40 | 0.46 | 0.31 | 0.37 | 0.37 |
| `small_chunks` | 0.69 | 0.49 | 0.53 | 0.33 | 0.40 | 0.40 |
| `child_chunks` | 0.62 | 0.38 | 0.42 | 0.23 | 0.27 | 0.27 |
| `parent_child` | 0.62 | 0.38 | 0.42 | 0.23 | 0.27 | 0.40 |
| `with_rerank` (to be measured again) | 0.73 | 0.39 | 0.46 | 0.31 | 0.40 | 0.33 |

No look-ahead leaks and no split answers (0 of 38) in any row.

**What this does and does not say**

- **One difference passes the sign test: the MRR of `small_chunks`,** 0.49 against 0.40, with 11 questions
  won and 2 lost. With chunks of 400 tokens instead of about 800, the first right section stands higher in
  the list. **Be careful with it.** With many rows, about one in twenty passes by luck, so it needs
  confirming on another question set.
- **The same row shows no real gain elsewhere.** Recall@10: 3 won, 2 lost. Answer in top 10: 3 won, 2 lost.
  Both are within noise.
- **Very small chunks alone score lower.** `child_chunks` (200 tokens) is below `today` on every score:
  Recall@10 2 won, 4 lost; answer in top 10 2 won, 5 lost. Each is within noise.
- **`parent_child` brings the context back.** It searches the same small chunks and hands their larger
  passages to the writer, so it is compared with `child_chunks`. Search scores are the same, as they must be.
  Answer in passages: 0.40 against 0.27, 4 won, 0 lost, within noise at this size.
- **The three together:** medium chunks rank best here, very small ones lose the answer sentence, and larger
  passages around them recover it. On 26 questions with draft keys that is a direction to confirm, not a
  conclusion.
- **Everything else is within noise.** On "answer in top 10", `keyword_any_words` won 5 and lost 2.
- **The reranker** (a second model that reorders the search results) found a right section for two more
  questions, F19 and F28, and lost none. Two against none is within noise. MRR: 7 won, 9 lost.
- **The reranker's time says little.** The row took about 97 seconds per question (median), with both models
  in one process. Search alone took 49 of them, against 0.13 for `today`, which suggests that the laptop was
  short of memory.
- **The baseline reproduces** the 0.67 measured before R1, so rebuilding the lane did not change search.
- **Finding the section is easier than finding the sentence:** 0.67 against 0.37.
- **It depends on the kind of question.** Recall@10 for `today`: questions about a date 0.88, narrative 0.67,
  segments 0.62, comparisons between companies 0.38. These groups hold only 4 to 8 questions each.

**Why `with_rerank` must be measured again.** The number of passages is limited by the token budget (6,000) as well
as by the maximum of 8. When that row was made, the chunks had no exact token count, and a deliberately high
estimate was used. The other rows use exact counts. So its "answer in passages" cannot be compared with them.
Its other scores do not depend on the budget.

### Whole answers

| Questions | Configuration | Result |
|---|---|---|
| 20 on exact numbers | `today`, `passages_only` | 19 of 20 as expected, without a model. The miss is Q19: its key is a rounded press-release figure ($16,200 million; the lane computes $16,215 million) |
| 40 of the text set | `passages_only` | 40 of 40 as expected |
| 4 on relationships | `with_graph` | Right lane 4 of 4, expected companies named 1.00, no model call, 0.03 s (median). Measured again on 24 December after the graph's names were cleaned up; same result as before |
| 4 on relationships | `today` | Right lane 0 of 4, expected companies named 0.50. The text lane wrote four answers with Gemini; all passed the check |

- **40 of 40 does not mean 40 right answers.** It means that the right kind of reply came: passages where an
  answer is due, a refusal or a question back where one is due. Whether the passages hold the answer is what
  the search rows measure.
- **The four relationship questions** were chosen because the stored links can answer them, and four questions
  cannot show a significant difference.

**No row yet:** six configurations; the other 11 have one.

| Configuration | Why not |
|---|---|
| `keyword_learned_sparse` | Its word weights could not be built on this laptop: about 0.37 chunks per second, stopped twice for low memory, 303 of 7,037 done |
| `with_multi_query`, `with_hyde`, `with_groundedness`, `with_model_router`, `with_agent` | They need a working LLM; Gemini's free quota for the day was used up |

The quality of written answers has not been judged. The agent's trials with a real LLM are
described in [Agent lane, "The first run with a real LLM"](lld/agent_lane.md#the-first-run-with-a-real-llm).

## 10. Known weaknesses of the evaluation

How these will be worked on is planned, and not yet built, in step EV1:
[the evaluation experiments](../implementation/current/EV1_evaluation_experiments.md).

- The keys are drafts, written by an AI. Four look wrong to the engineer who collected the quotes:
  F07, F08, F09 and F18.
- The number keys come from the same database that is being tested. They find mistakes in the
  machinery, not wrong source data.
- Route labels in gate 5 come from the gate itself, not from a person.
- Several narrative questions are open. Other sentences could answer them as well, but only the
  quoted one counts.
- 26 questions are few. Only large differences can be proven with them.
- `with_agent` can only show an effect on questions that reach the agent. All 14 multi-step questions do.
- `with_model_router` runs with the agent off, so a reply of "agent" from the model is treated as
  "unclear" and goes to the text lane.
