# LLD · Evaluation harness

The harness runs one configuration (a named choice of stage versions) over a fixed set of questions,
scores it, and compares it question by question with its parent. It exists so that a technique is judged
by a number and not by an impression. This low-level design (LLD) covers the code. How to read the
scores is in [Evaluation and testing](../03_evaluation_and_testing.md).

Code: `backend/src/us_rag/eval/`.

| File | Does |
|---|---|
| `question_sets.py` | Loads the sets; checks every expected quote against the database |
| `runner.py` | Runs, saves, continues |
| `scoring.py` | Scores and the comparison |
| `results.py` | `results.jsonl` and `report.md` |
| `judge.py` | Grades written answers with an LLM (large language model) |
| `generate_questions.py` | Writes a larger question set |
| `golden.py`, `harness.py`, `metrics.py`, `lookahead.py` | The older evaluation, still used by gate 5 |

```text
 question set ──1─┬─► RUNNER ─2─► ask() or search_only() ─3─► SCORING ─4─► results.jsonl
 configuration ─1─┘                                               ▲              │ 5
                                            parent's run ───6─────┘              ▼
                                                                             report.md
```

Arrows: 1 what to ask and how; 2 one question at a time; 3 the answer with its trace; 4 one row; 5 the
readable table; 6 the parent's result for each question.

## 1. Question sets (`question_sets.py`)

| Set | Questions | Tests |
|---|---|---|
| `golden_text` | 40 | Search: 26 of them are scored, against 38 expected quotes. The others expect a refusal or a question back |
| `golden_numbers` | 20 | Exact numbers |
| `multi_step` | 14 | Questions with a calculation |
| `relationships` | 4 | The graph lane, on questions its stored links can answer |
| `generated` | None yet | Search, on a larger scale |

Expected answers are **quotes, not chunk numbers**. Chunk numbers change with each chunk set; a quote
stays true. Before a run each quote is looked up in the filing it names; a missing quote stops the run.

The filing must also have been public on the question's date.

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

A quote counts as found when one chunk holds it word for word; spacing, capital letters and the shape of
quotation marks do not matter.

All answer keys are drafts until the owner confirms them, and every score says `provisional`.

## 2. The runner (`runner.py`)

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

Each run has a folder in `evaluation_results/runs/`. Its name is the **run ID**:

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

Exit codes: 0 done, 2 wrong request or not ready, 3 stopped and can be continued.

## 3. Scores (`scoring.py`)

| Function | Gives |
|---|---|
| `search_scores` | Recall@10, MRR, nDCG@10 on filing sections |
| `answer_hit_at_k` | Is the expected quote in one of the first k chunks? |
| `status_matches`, `is_correct`, `route_matches` | Outcome, exact number, lane |
| `entities_found` | Share of the expected companies that the answer names |
| `percentile` | p50, p95 times, by nearest rank |
| `compare(...) -> Comparison` | Won, lost, tied against the parent, and `p_value` |

`Comparison.verdict` uses the sign test: if both configurations were equally good, how often would the
changed questions split this unevenly? Below 5% counts as a real difference, otherwise "within noise".
Six won and none lost gives 3.1%; five and none gives 6.25%.

`refused` and `abstained` count as the same outcome. When a question expects no answer, both are right.

Costs are calculated from tokens and the two price settings. An own server counts as 0; Gemini without a
price is "not known".

## 4. Results (`results.py`)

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

## 5. The judge (`judge.py`)

An LLM (Gemini) reads each written answer with its passages and counts the claims that are supported
(faithfulness) and says whether the question was answered (relevance).

**A judge must be tested first.** A person grades about 20 answers without seeing the judge's grades;
then the judge grades the same ones and the agreement is recorded. Without at least 10 graded answers its
scores are kept apart, as `uncalibrated_scores`. No calibration exists yet, and no answers have been
judged.

`CappedLLM` stops at `MAX_CALLS` (20 by default), so a mistake cannot use up a quota.

## 6. Generated questions (`generate_questions.py`)

An LLM writes questions about chosen passages; code filters them:

- the answer quote must stand in the passage and have at least five words;
- the question must not contain its own answer, nor repeat another question;
- at most 12 per company, so that one long filing does not dominate.

Three per company are marked for a person to look at. A frozen file is never overwritten. A known bias:
the questions come from single chunks and use their words, so they are easier than real ones and favour
keyword search. Compare configurations with them; do not quote the score alone.

## 7. Tests that pin this

`test_question_sets.py`, `test_eval_runner.py`, `test_eval_scoring.py`, `test_eval.py`,
`test_lookahead.py`, and gate R1, the script that proves the
promises of the answering side. They use stand-in models and a small test corpus.

## 8. Known limits

- 26 scored questions are few. Two questions won and none lost is still within noise.
- The answer keys are drafts, so every score is provisional.
- No written answers have been graded, and no larger set has been generated.
- `keyword_learned_sparse` and the five configurations that need an LLM (`with_multi_query`, `with_hyde`,
  `with_groundedness`, `with_model_router`, `with_agent`) have no row.

How these limits will be worked on is planned, and not yet built, in step EV1:
[the evaluation experiments](../../implementation/current/EV1_evaluation_experiments.md).
