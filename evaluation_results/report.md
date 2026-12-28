# Evaluation results

Written on 28 December 2026, 12:34 UTC by `make eval-report`. Do not edit: it is replaced by every run.

## How to read this

- **(n=26)** after a score is the number of questions behind it. With 26 questions, one question
  moves a score by about 0.04.
- **Recall@10**: share of the right filing sections among the ten best sections found.
  **MRR**: 1 divided by the position of the first right section, averaged. **nDCG@10**: are the
  right sections near the top? **Answer in top 5 / top 10**: does one of the first 5 or 10 pieces
  of text contain the sentence that answers the question? This is stricter than recall.
  **Answer in passages used**: the same for the text handed on for writing the answer.
- **Split answers**: answer sentences that no single piece of text contains. **Look-ahead
  leaks**: pieces of text newer than the question's date. This must be 0.
- **Won / lost / tied** compares a row with the row it is based on, question by question. The
  difference counts as real only if an even split of the changed questions would look this uneven
  less than 5% of the time (a sign test; for example 6 won and 0 lost). Everything else
  is **within noise**. With many rows, about one in twenty can still pass by luck, so check
  a winner on another question set.
- **Answered when it should** says only that an answer was given, NOT that it is right. Exact
  numbers are checked by **Exact number**; written text only by the judge (faithfulness: the
  share of claims that a passage supports; relevance: yes 1, partly 0.5, no 0). **Outcome as
  expected**: answered, refused or asked back as it should, with the exact number if one is
  expected.
- A question that failed with an error counts as 0. The number of failures is shown.
- **PROVISIONAL**: the answer keys have not passed all three checks. An answer key is written by an
  AI agent. Code compares it with the filing, a second AI agent checks it, and a person spot-checks a
  random sample of about 25. The state of each set stands above its tables.
- **UNTESTED JUDGE**: an AI agent gave this grade, and it has not yet shown that it finds
  mistakes that were planted on purpose. Do not quote such a score.

## Hand-written questions about filing text (golden_text)

### Search only

**PROVISIONAL: the answer keys are a draft.**

| Configuration | Questions | Recall@10 | MRR | nDCG@10 | Answer in top 5 | Answer in top 10 | Answer in passages used | Split answers | Look-ahead leaks | Time per question | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today (provisional) | 26 | 0.67 (n=26) | 0.40 (n=26) | 0.46 (n=26) | 0.31 (n=26) | 0.37 (n=26) | 0.37 (n=26) | 0 of 38 | 0 (n=26) | 0.99 s (p50), 1.16 s (p95) | – (baseline) | 2026-12-28 12:34 | fa5d65e-dirty |
| meaning_only (provisional) | 26 | 0.63 (n=26) | 0.32 (n=26) | 0.39 (n=26) | 0.25 (n=26) | 0.37 (n=26) | 0.35 (n=26) | 0 of 38 | 0 (n=26) | 0.06 s (p50), 0.08 s (p95) | Recall@10: 0 won, 1 lost, 25 tied: within noise | 2026-12-23 22:27 | 99c7335 |
| keyword_any_words (provisional) | 26 | 0.67 (n=26) | 0.45 (n=26) | 0.48 (n=26) | 0.38 (n=26) | 0.46 (n=26) | 0.46 (n=26) | 0 of 38 | 0 (n=26) | 0.09 s (p50), 0.30 s (p95) | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-23 22:27 | 99c7335 |
| with_rerank (provisional) | 26 | 0.73 (n=26) | 0.39 (n=26) | 0.46 (n=26) | 0.31 (n=26) | 0.40 (n=26) | 0.33 (n=26) | 0 of 38 | 0 (n=26) | 96.61 s (p50), 192.54 s (p95) | Recall@10: 2 won, 0 lost, 24 tied: within noise | 2026-12-23 21:33 | 881dbad |
| with_decompose (provisional) | 26 | 0.67 (n=26) | 0.47 (n=26) | 0.49 (n=26) | 0.33 (n=26) | 0.38 (n=26) | 0.38 (n=26) | 0 of 38 | 0 (n=26) | 0.06 s (p50), 0.07 s (p95) | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-23 22:27 | 99c7335 |
| small_chunks (provisional) | 26 | 0.69 (n=26) | 0.49 (n=26) | 0.53 (n=26) | 0.33 (n=26) | 0.40 (n=26) | 0.40 (n=26) | 0 of 38 | 0 (n=26) | 0.17 s (p50), 1.22 s (p95) | Recall@10: 3 won, 2 lost, 21 tied: within noise | 2026-12-23 22:27 | 99c7335 |
| child_chunks (provisional) | 26 | 0.62 (n=26) | 0.38 (n=26) | 0.42 (n=26) | 0.23 (n=26) | 0.27 (n=26) | 0.27 (n=26) | 0 of 38 | 0 (n=26) | 0.38 s (p50), 2.04 s (p95) | Recall@10: 2 won, 4 lost, 20 tied: within noise | 2026-12-23 23:22 | fd67708 |
| parent_child (provisional) | 26 | 0.62 (n=26) | 0.38 (n=26) | 0.42 (n=26) | 0.23 (n=26) | 0.27 (n=26) | 0.40 (n=26) | 0 of 38 | 0 (n=26) | 0.14 s (p50), 0.76 s (p95) | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-23 23:22 | fd67708 |
| with_dedup (provisional) | 26 | 0.67 (n=26) | 0.40 (n=26) | 0.46 (n=26) | 0.31 (n=26) | 0.37 (n=26) | 0.37 (n=26) | 0 of 38 | 0 (n=26) | 0.07 s (p50), 0.11 s (p95) | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-23 22:27 | 99c7335 |

Not tried yet on this set: keyword_learned_sparse, with_multi_query, with_hyde, passages_only, with_groundedness, with_model_router, with_agent, with_graph.

**today** (run `20261228T123400.368937Z-b72d_today_golden_text`)

- Slowest stages: search 0.99 s (p50), 1.15 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 0.67 (n=6); point_in_time 0.88 (n=8); segment 0.62 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.08 (n=6); point_in_time 0.69 (n=8); segment 0.38 (n=8)

**meaning_only** (run `20261223T222647Z_meaning_only_golden_text`)

- Against `today` (run `20261223T222647Z_today_golden_text`):
  - Recall@10: 0 won, 1 lost, 25 tied: within noise (lost F09)
  - MRR: 0 won, 3 lost, 23 tied: within noise (lost F09, F11, F16)
  - Answer in top 10: 0 won, 0 lost, 26 tied: no difference
  - Answer in passages used: 0 won, 1 lost, 25 tied: within noise (lost F16)
- Slowest stages: search 0.05 s (p50), 0.07 s (p95); rewrite 0.00 s (p50), 0.00 s (p95); rerank 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 0.67 (n=6); point_in_time 0.88 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.08 (n=6); point_in_time 0.69 (n=8); segment 0.38 (n=8)

**keyword_any_words** (run `20261223T222647Z_keyword_any_words_golden_text`)

- Against `today` (run `20261223T222647Z_today_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 9 won, 5 lost, 12 tied: within noise (won F03, F08, F12, F13, F15, F17, F18, F24, F27; lost F06, F09, F19, F23, F28)
  - Answer in top 10: 5 won, 2 lost, 19 tied: within noise (won F07, F08, F17, F24, F26; lost F06, F19)
  - Answer in passages used: 5 won, 2 lost, 19 tied: within noise (won F07, F08, F17, F24, F26; lost F06, F19)
- Slowest stages: search 0.09 s (p50), 0.30 s (p95); rewrite 0.00 s (p50), 0.00 s (p95); rerank 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 0.67 (n=6); point_in_time 0.88 (n=8); segment 0.62 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.25 (n=6); point_in_time 0.88 (n=8); segment 0.38 (n=8)

**with_rerank** (run `20261223T204340Z_with_rerank_golden_text`)

- Against `today` (run `20261223T204212Z_today_golden_text`):
  - Recall@10: 2 won, 0 lost, 24 tied: within noise (won F19, F28)
  - MRR: 7 won, 9 lost, 10 tied: within noise (won F03, F06, F17, F18, F19, F24, F28; lost F08, F09, F10, F11, F15, F16, F23, F25, F26)
  - Answer in top 10: 2 won, 1 lost, 23 tied: within noise (won F17, F28; lost F26)
  - Answer in passages used: 0 won, 1 lost, 25 tied: within noise (lost F16)
- Slowest stages: search 48.84 s (p50), 59.11 s (p95); rerank 45.45 s (p50), 143.68 s (p95); context 0.00 s (p50), 0.01 s (p95)
- Recall@10 by kind of question: cross_company 0.50 (n=4); narrative 0.83 (n=6); point_in_time 0.88 (n=8); segment 0.62 (n=8)
- Answer in top 10 by kind of question: cross_company 0.25 (n=4); narrative 0.17 (n=6); point_in_time 0.69 (n=8); segment 0.38 (n=8)

**with_decompose** (run `20261223T222647Z_with_decompose_golden_text`)

- Against `today` (run `20261223T222647Z_today_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 4 won, 0 lost, 22 tied: within noise (won F17, F18, F19, F20)
  - Answer in top 10: 1 won, 0 lost, 25 tied: within noise (won F17)
  - Answer in passages used: 1 won, 0 lost, 25 tied: within noise (won F17)
- Slowest stages: search 0.06 s (p50), 0.07 s (p95); rewrite 0.00 s (p50), 0.00 s (p95); rerank 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 0.67 (n=6); point_in_time 0.88 (n=8); segment 0.62 (n=8)
- Answer in top 10 by kind of question: cross_company 0.25 (n=4); narrative 0.08 (n=6); point_in_time 0.69 (n=8); segment 0.38 (n=8)

**small_chunks** (run `20261223T222647Z_small_chunks_golden_text`)

- Against `today` (run `20261223T222647Z_today_golden_text`):
  - Recall@10: 3 won, 2 lost, 21 tied: within noise (won F13, F17, F28; lost F08, F26)
  - MRR: 11 won, 2 lost, 13 tied: better (won F03, F06, F09, F13, F15, F17, F18, F19, F24, F25, F28; lost F08, F26)
  - Answer in top 10: 3 won, 2 lost, 21 tied: within noise (won F07, F24, F28; lost F16, F26)
  - Answer in passages used: 3 won, 2 lost, 21 tied: within noise (won F07, F24, F28; lost F16, F26)
- Slowest stages: search 0.17 s (p50), 1.21 s (p95); rewrite 0.00 s (p50), 0.00 s (p95); rerank 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.50 (n=4); narrative 0.67 (n=6); point_in_time 0.75 (n=8); segment 0.75 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.25 (n=6); point_in_time 0.81 (n=8); segment 0.25 (n=8)

**child_chunks** (run `20261223T232151Z_child_chunks_golden_text`)

- Against `today` (run `20261223T222647Z_today_golden_text`):
  - Recall@10: 2 won, 4 lost, 20 tied: within noise (won F14, F28; lost F08, F19, F25, F26)
  - MRR: 8 won, 8 lost, 10 tied: within noise (won F03, F06, F09, F13, F14, F17, F18, F28; lost F08, F10, F15, F16, F19, F23, F25, F26)
  - Answer in top 10: 2 won, 5 lost, 19 tied: within noise (won F07, F17; lost F04, F11, F16, F19, F26)
  - Answer in passages used: 2 won, 5 lost, 19 tied: within noise (won F07, F17; lost F04, F11, F16, F19, F26)
- Slowest stages: search 0.37 s (p50), 2.03 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.25 (n=4); narrative 0.50 (n=6); point_in_time 0.75 (n=8); segment 0.75 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.00 (n=6); point_in_time 0.69 (n=8); segment 0.12 (n=8)

**parent_child** (run `20261223T232151Z_parent_child_golden_text`)

- Against `child_chunks` (run `20261223T232151Z_child_chunks_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 0 won, 0 lost, 26 tied: no difference
  - Answer in top 10: 0 won, 0 lost, 26 tied: no difference
  - Answer in passages used: 4 won, 0 lost, 22 tied: within noise (won F04, F16, F23, F28)
- Slowest stages: search 0.12 s (p50), 0.72 s (p95); context 0.01 s (p50), 0.13 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.25 (n=4); narrative 0.50 (n=6); point_in_time 0.75 (n=8); segment 0.75 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.00 (n=6); point_in_time 0.69 (n=8); segment 0.12 (n=8)

**with_dedup** (run `20261223T222647Z_with_dedup_golden_text`)

- Against `today` (run `20261223T222647Z_today_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 0 won, 0 lost, 26 tied: no difference
  - Answer in top 10: 0 won, 0 lost, 26 tied: no difference
  - Answer in passages used: 0 won, 0 lost, 26 tied: no difference
- Slowest stages: search 0.06 s (p50), 0.07 s (p95); context 0.00 s (p50), 0.03 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 0.67 (n=6); point_in_time 0.88 (n=8); segment 0.62 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.08 (n=6); point_in_time 0.69 (n=8); segment 0.38 (n=8)

### Whole answers

**PROVISIONAL: the answer keys are a draft.**

| Configuration | Questions | Answered when it should | Refused when it should | Asked when it should | Right lane | Look-ahead leaks | Time per question | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|
| passages_only (provisional) | 40 | 1.00 (n=26) | 1.00 (n=10) | 1.00 (n=4) | 1.00 (n=40) | 0 (n=40) | 0.07 s (p50), 0.17 s (p95) | not compared | 2026-12-23 22:30 | ceed0b7 |

Not tried yet on this set: today, meaning_only, keyword_any_words, keyword_learned_sparse, with_rerank, with_multi_query, with_hyde, with_decompose, small_chunks, child_chunks, parent_child, with_dedup, with_groundedness, with_model_router, with_agent, with_graph.

**passages_only** (run `20261223T222937Z_passages_only_golden_text`)

- Not compared: there is no finished `today` row for the same questions. Run it first, then this one again.
- Slowest stages: search 0.10 s (p50), 0.26 s (p95); rewrite 0.00 s (p50), 0.00 s (p95); rerank 0.00 s (p50), 0.00 s (p95)

## Hand-written questions about exact numbers (golden_numbers)

### Whole answers

**PROVISIONAL: the answer keys are a draft.**

| Configuration | Questions | Exact number | Answered when it should | Asked when it should | Right lane | Look-ahead leaks | Time per question | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|
| today (provisional) | 20 | 0.94 (n=18) | 1.00 (n=18) | 1.00 (n=2) | 1.00 (n=20) | 0 (n=20) | 0.00 s (p50), 0.01 s (p95) | – (baseline) | 2026-12-23 22:29 | 8aad966 |
| passages_only (provisional) | 20 | 0.94 (n=18) | 1.00 (n=18) | 1.00 (n=2) | 1.00 (n=20) | 0 (n=20) | 0.00 s (p50), 0.00 s (p95) | Outcome as expected: 0 won, 0 lost, 20 tied: no difference | 2026-12-23 22:29 | 8aad966 |

Not tried yet on this set: meaning_only, keyword_any_words, keyword_learned_sparse, with_rerank, with_multi_query, with_hyde, with_decompose, small_chunks, child_chunks, parent_child, with_dedup, with_groundedness, with_model_router, with_agent, with_graph.

**today** (run `20261223T222928Z_today_golden_numbers`)

- Exact number by kind of question: direct_metric 1.00 (n=12); fiscal_trap 0.83 (n=6)

**passages_only** (run `20261223T222928Z_passages_only_golden_numbers`)

- Against `today` (run `20261223T222928Z_today_golden_numbers`):
  - Outcome as expected: 0 won, 0 lost, 20 tied: no difference
- Exact number by kind of question: direct_metric 1.00 (n=12); fiscal_trap 0.83 (n=6)

## Hand-written questions about suppliers and competitors (relationships)

### Whole answers

**PROVISIONAL: the answer keys are a draft.**

| Configuration | Questions | Answered when it should | Right lane | Drafts rejected | Expected companies named | Look-ahead leaks | Time per question | Tokens in / out | Cost (USD) | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today (provisional) | 4 | 1.00 (n=4) | 0.00 (n=4) | 0.00 (n=4) | 0.50 (n=4) | 0 (n=4) | 1.94 s (p50), 3.28 s (p95) | 21,658 / 445 | not known | – (baseline) | 2026-12-23 22:31 | a9e9729 |
| with_graph (provisional) | 4 | 1.00 (n=4) | 1.00 (n=4) | – | 1.00 (n=4) | 0 (n=4) | 0.03 s (p50), 0.08 s (p95) | 0 / 0 | 0.0000 | Outcome as expected: 0 won, 0 lost, 4 tied: no difference | 2026-12-24 12:44 | dc93a4b |

Not tried yet on this set: meaning_only, keyword_any_words, keyword_learned_sparse, with_rerank, with_multi_query, with_hyde, with_decompose, small_chunks, child_chunks, parent_child, with_dedup, passages_only, with_groundedness, with_model_router, with_agent.

**today** (run `20261223T223029Z_today_relationships`)

- Slowest stages: generate 1.32 s (p50), 2.73 s (p95); search 0.49 s (p50), 0.98 s (p95); check 0.01 s (p50), 0.04 s (p95)
- Note: cost not known: set LLM_PRICE_PROMPT_PER_MILLION and LLM_PRICE_COMPLETION_PER_MILLION

**with_graph** (run `20261224T124423.099401Z-4b82_with_graph_relationships`)

- Against `today` (run `20261223T223029Z_today_relationships`):
  - Outcome as expected: 0 won, 0 lost, 4 tied: no difference
- Slowest stages: graph 0.02 s (p50), 0.03 s (p95)
