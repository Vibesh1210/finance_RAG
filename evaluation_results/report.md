# Evaluation results

Written on 28 December 2026, 14:12 UTC by `make eval-report`. Do not edit: it is replaced by every run.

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

**PROVISIONAL: the answer keys are checked by code and by a second agent, not yet spot-checked by a person.**

| Configuration | Questions | Recall@10 | MRR | nDCG@10 | Answer in top 5 | Answer in top 10 | Answer in passages used | Split answers | Look-ahead leaks | Time per question | Tokens in / out | Cost (USD) | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today (provisional) | 26 | 0.69 (n=26) | 0.37 (n=26) | 0.45 (n=26) | 0.29 (n=26) | 0.33 (n=26) | 0.33 (n=26) | 0 of 40 | 0 (n=26) | 0.22 s (p50), 0.35 s (p95) | 0 / 0 | 0.0000 | – (baseline) | 2026-12-28 12:51 | 121571b-dirty |
| meaning_only (provisional) | 26 | 0.69 (n=26) | 0.31 (n=26) | 0.40 (n=26) | 0.21 (n=26) | 0.31 (n=26) | 0.31 (n=26) | 0 of 40 | 0 (n=26) | 0.21 s (p50), 0.24 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-28 12:51 | 121571b-dirty |
| keyword_any_words (provisional) | 26 | 0.69 (n=26) | 0.39 (n=26) | 0.45 (n=26) | 0.33 (n=26) | 0.35 (n=26) | 0.35 (n=26) | 0 of 40 | 0 (n=26) | 0.23 s (p50), 0.27 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-28 12:51 | 121571b-dirty |
| keyword_learned_sparse (provisional) | 26 | 0.73 (n=26) | 0.38 (n=26) | 0.44 (n=26) | 0.29 (n=26) | 0.40 (n=26) | 0.37 (n=26) | 0 of 40 | 0 (n=26) | 0.21 s (p50), 0.27 s (p95) | 0 / 0 | 0.0000 | Recall@10: 1 won, 0 lost, 25 tied: within noise | 2026-12-28 12:52 | 121571b-dirty |
| with_rerank (provisional) | 26 | 0.75 (n=26) | 0.44 (n=26) | 0.51 (n=26) | 0.33 (n=26) | 0.38 (n=26) | 0.38 (n=26) | 0 of 40 | 0 (n=26) | 1.43 s (p50), 1.77 s (p95) | 0 / 0 | 0.0000 | Recall@10: 2 won, 0 lost, 24 tied: within noise | 2026-12-28 12:53 | 121571b-dirty |
| rerank_50 (provisional) | 26 | 0.83 (n=26) | 0.45 (n=26) | 0.52 (n=26) | 0.29 (n=26) | 0.46 (n=26) | 0.37 (n=26) | 0 of 40 | 0 (n=26) | 2.91 s (p50), 3.59 s (p95) | 0 / 0 | 0.0000 | Recall@10: 4 won, 2 lost, 20 tied: within noise | 2026-12-28 12:54 | 121571b-dirty |
| rerank_50_any_words (provisional) | 26 | 0.87 (n=26) | 0.45 (n=26) | 0.53 (n=26) | 0.29 (n=26) | 0.46 (n=26) | 0.37 (n=26) | 0 of 40 | 0 (n=26) | 2.90 s (p50), 4.50 s (p95) | 0 / 0 | 0.0000 | Recall@10: 1 won, 0 lost, 25 tied: within noise | 2026-12-28 12:55 | 121571b-dirty |
| with_multi_query (provisional) | 26 | 0.54 (n=26) | 0.34 (n=26) | 0.37 (n=26) | 0.27 (n=26) | 0.29 (n=26) | 0.29 (n=26) | 0 of 40 | 0 (n=26) | 6.48 s (p50), 7.40 s (p95) | 2,715 / 2,171 | 0.0000 | Recall@10: 0 won, 5 lost, 21 tied: within noise | 2026-12-28 12:58 | 121571b-dirty |
| multi_query_checked (provisional) | 26 | 0.63 (n=26) | 0.39 (n=26) | 0.44 (n=26) | 0.27 (n=26) | 0.31 (n=26) | 0.31 (n=26) | 0 of 40 | 0 (n=26) | 5.45 s (p50), 6.55 s (p95) | 2,715 / 2,215 | 0.0000 | Recall@10: 3 won, 0 lost, 23 tied: within noise | 2026-12-28 14:06 | 8db71cb-dirty |
| with_hyde (provisional) | 26 | 0.75 (n=26) | 0.48 (n=26) | 0.54 (n=26) | 0.31 (n=26) | 0.35 (n=26) | 0.31 (n=26) | 0 of 40 | 0 (n=26) | 6.71 s (p50), 8.66 s (p95) | 2,611 / 2,755 | 0.0000 | Recall@10: 3 won, 2 lost, 21 tied: within noise | 2026-12-28 13:01 | 121571b-dirty |
| with_decompose (provisional) | 26 | 0.69 (n=26) | 0.44 (n=26) | 0.48 (n=26) | 0.31 (n=26) | 0.35 (n=26) | 0.35 (n=26) | 0 of 40 | 0 (n=26) | 0.22 s (p50), 0.28 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-28 12:52 | 121571b-dirty |
| small_chunks (provisional) | 26 | 0.71 (n=26) | 0.41 (n=26) | 0.48 (n=26) | 0.33 (n=26) | 0.38 (n=26) | 0.38 (n=26) | 0 of 40 | 0 (n=26) | 0.30 s (p50), 0.64 s (p95) | 0 / 0 | 0.0000 | Recall@10: 3 won, 2 lost, 21 tied: within noise | 2026-12-28 14:03 | 8db71cb-dirty |
| child_chunks (provisional) | 26 | 0.63 (n=26) | 0.34 (n=26) | 0.40 (n=26) | 0.19 (n=26) | 0.23 (n=26) | 0.21 (n=26) | 1 of 40 | 0 (n=26) | 0.32 s (p50), 1.55 s (p95) | 0 / 0 | 0.0000 | Recall@10: 2 won, 4 lost, 20 tied: within noise | 2026-12-28 14:03 | 8db71cb-dirty |
| parent_child (provisional) | 26 | 0.63 (n=26) | 0.34 (n=26) | 0.40 (n=26) | 0.19 (n=26) | 0.23 (n=26) | 0.37 (n=26) | 1 of 40 | 0 (n=26) | 0.27 s (p50), 0.39 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-28 14:03 | 8db71cb-dirty |
| with_dedup (provisional) | 26 | 0.69 (n=26) | 0.37 (n=26) | 0.45 (n=26) | 0.29 (n=26) | 0.33 (n=26) | 0.33 (n=26) | 0 of 40 | 0 (n=26) | 0.22 s (p50), 0.29 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 26 tied: no difference | 2026-12-28 12:52 | 121571b-dirty |

Not tried yet on this set: passages_only, with_groundedness, with_model_router, with_agent, with_graph.

**today** (run `20261228T125135.126909Z-d4bc_today_golden_text`)

- Slowest stages: search 0.21 s (p50), 0.34 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.50 (n=4); narrative 0.67 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.08 (n=6); point_in_time 0.81 (n=8); segment 0.12 (n=8)

**meaning_only** (run `20261228T125135.126909Z-d4bc_meaning_only_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 1 won, 2 lost, 23 tied: within noise (won F16; lost F08, F11)
  - Answer in top 10: 1 won, 1 lost, 24 tied: within noise (won F16; lost F08)
  - Answer in passages used: 1 won, 1 lost, 24 tied: within noise (won F16; lost F08)
- Slowest stages: search 0.21 s (p50), 0.23 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.50 (n=4); narrative 0.67 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.08 (n=6); point_in_time 0.69 (n=8); segment 0.19 (n=8)

**keyword_any_words** (run `20261228T125135.126909Z-d4bc_keyword_any_words_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 10 won, 6 lost, 10 tied: within noise (won F03, F10, F12, F13, F15, F16, F17, F18, F24, F27; lost F06, F07, F08, F19, F23, F28)
  - Answer in top 10: 3 won, 2 lost, 21 tied: within noise (won F17, F24, F26; lost F06, F19)
  - Answer in passages used: 3 won, 2 lost, 21 tied: within noise (won F17, F24, F26; lost F06, F19)
- Slowest stages: search 0.23 s (p50), 0.27 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.50 (n=4); narrative 0.67 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.25 (n=6); point_in_time 0.75 (n=8); segment 0.12 (n=8)

**keyword_learned_sparse** (run `20261228T125135.126909Z-d4bc_keyword_learned_sparse_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 1 won, 0 lost, 25 tied: within noise (won F14)
  - MRR: 10 won, 9 lost, 7 tied: within noise (won F03, F10, F12, F13, F14, F16, F17, F18, F19, F25; lost F06, F07, F08, F11, F15, F23, F24, F26, F28)
  - Answer in top 10: 4 won, 1 lost, 21 tied: within noise (won F14, F16, F17, F26; lost F08)
  - Answer in passages used: 3 won, 2 lost, 21 tied: within noise (won F14, F16, F26; lost F06, F08)
- Slowest stages: search 0.21 s (p50), 0.27 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.50 (n=4); narrative 0.67 (n=6); point_in_time 1.00 (n=8); segment 0.62 (n=8)
- Answer in top 10 by kind of question: cross_company 0.25 (n=4); narrative 0.17 (n=6); point_in_time 0.69 (n=8); segment 0.38 (n=8)

**with_rerank** (run `20261228T125135.126909Z-d4bc_with_rerank_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 2 won, 0 lost, 24 tied: within noise (won F19, F28)
  - MRR: 9 won, 7 lost, 10 tied: within noise (won F03, F06, F10, F16, F17, F18, F19, F24, F28; lost F07, F08, F11, F15, F23, F25, F26)
  - Answer in top 10: 3 won, 1 lost, 22 tied: within noise (won F16, F17, F28; lost F26)
  - Answer in passages used: 3 won, 1 lost, 22 tied: within noise (won F16, F17, F28; lost F26)
- Slowest stages: rerank 1.20 s (p50), 1.55 s (p95); search 0.21 s (p50), 0.33 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.62 (n=4); narrative 0.83 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.25 (n=4); narrative 0.17 (n=6); point_in_time 0.81 (n=8); segment 0.19 (n=8)

**rerank_50** (run `20261228T125135.126909Z-d4bc_rerank_50_golden_text`)

- Against `with_rerank` (run `20261228T125135.126909Z-d4bc_with_rerank_golden_text`):
  - Recall@10: 4 won, 2 lost, 20 tied: within noise (won F12, F13, F14, F17; lost F07, F19)
  - MRR: 7 won, 10 lost, 9 tied: within noise (won F09, F12, F13, F14, F15, F20, F27; lost F07, F08, F10, F11, F17, F19, F24, F25, F26, F28)
  - Answer in top 10: 4 won, 1 lost, 21 tied: within noise (won F10, F14, F16, F24; lost F08)
  - Answer in passages used: 3 won, 3 lost, 20 tied: within noise (won F14, F16, F24; lost F08, F17, F28)
- Slowest stages: rerank 2.69 s (p50), 3.37 s (p95); search 0.21 s (p50), 0.28 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.62 (n=4); narrative 0.83 (n=6); point_in_time 0.88 (n=8); segment 0.88 (n=8)
- Answer in top 10 by kind of question: cross_company 0.25 (n=4); narrative 0.25 (n=6); point_in_time 0.69 (n=8); segment 0.50 (n=8)

**rerank_50_any_words** (run `20261228T125135.126909Z-d4bc_rerank_50_any_words_golden_text`)

- Against `rerank_50` (run `20261228T125135.126909Z-d4bc_rerank_50_golden_text`):
  - Recall@10: 1 won, 0 lost, 25 tied: within noise (won F07)
  - MRR: 3 won, 3 lost, 20 tied: within noise (won F07, F20, F27; lost F08, F09, F17)
  - Answer in top 10: 1 won, 1 lost, 24 tied: within noise (won F23; lost F17)
  - Answer in passages used: 0 won, 0 lost, 26 tied: no difference
- Slowest stages: rerank 2.68 s (p50), 3.05 s (p95); search 0.23 s (p50), 1.70 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.62 (n=4); narrative 0.83 (n=6); point_in_time 1.00 (n=8); segment 0.88 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.33 (n=6); point_in_time 0.69 (n=8); segment 0.50 (n=8)

**with_multi_query** (run `20261228T125608.723157Z-f6ca_with_multi_query_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 0 won, 5 lost, 21 tied: within noise (lost F10, F18, F19, F24, F25)
  - MRR: 5 won, 8 lost, 13 tied: within noise (won F03, F14, F15, F16, F17; lost F10, F18, F19, F23, F24, F25, F26, F28)
  - Answer in top 10: 0 won, 2 lost, 24 tied: within noise (lost F19, F26)
  - Answer in passages used: 0 won, 2 lost, 24 tied: within noise (lost F19, F26)
- Slowest stages: rewrite 4.02 s (p50), 4.72 s (p95); search 2.09 s (p50), 2.93 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.25 (n=4); narrative 0.33 (n=6); point_in_time 1.00 (n=8); segment 0.38 (n=8)
- Answer in top 10 by kind of question: cross_company 0.00 (n=4); narrative 0.00 (n=6); point_in_time 0.81 (n=8); segment 0.12 (n=8)
- Note: the LLM is counted as our own, at no cost per token

**multi_query_checked** (run `20261228T140356.719046Z-8654_multi_query_checked_golden_text`)

- Against `with_multi_query` (run `20261228T125608.723157Z-f6ca_with_multi_query_golden_text`):
  - Recall@10: 3 won, 0 lost, 23 tied: within noise (won F18, F24, F25)
  - MRR: 6 won, 0 lost, 20 tied: better (won F15, F18, F23, F24, F25, F26)
  - Answer in top 10: 1 won, 0 lost, 25 tied: within noise (won F26)
  - Answer in passages used: 1 won, 0 lost, 25 tied: within noise (won F26)
- Slowest stages: rewrite 4.07 s (p50), 4.80 s (p95); search 1.36 s (p50), 1.97 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 0.67 (n=6); point_in_time 1.00 (n=8); segment 0.38 (n=8)
- Answer in top 10 by kind of question: cross_company 0.00 (n=4); narrative 0.08 (n=6); point_in_time 0.81 (n=8); segment 0.12 (n=8)
- Note: the LLM is counted as our own, at no cost per token

**with_hyde** (run `20261228T125608.723157Z-f6ca_with_hyde_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 3 won, 2 lost, 21 tied: within noise (won F09, F27, F28; lost F10, F18)
  - MRR: 13 won, 2 lost, 11 tied: better (won F03, F06, F07, F09, F15, F16, F17, F18, F20, F25, F26, F27, F28; lost F10, F24)
  - Answer in top 10: 1 won, 1 lost, 24 tied: within noise (won F28; lost F19)
  - Answer in passages used: 0 won, 1 lost, 25 tied: within noise (lost F19)
- Slowest stages: rewrite 4.73 s (p50), 5.79 s (p95); search 2.00 s (p50), 2.80 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 1.00 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.00 (n=4); narrative 0.25 (n=6); point_in_time 0.81 (n=8); segment 0.12 (n=8)
- Note: the LLM is counted as our own, at no cost per token

**with_decompose** (run `20261228T125135.126909Z-d4bc_with_decompose_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 3 won, 0 lost, 23 tied: within noise (won F17, F19, F20)
  - Answer in top 10: 1 won, 0 lost, 25 tied: within noise (won F17)
  - Answer in passages used: 1 won, 0 lost, 25 tied: within noise (won F17)
- Slowest stages: search 0.21 s (p50), 0.28 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.50 (n=4); narrative 0.67 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.25 (n=4); narrative 0.08 (n=6); point_in_time 0.81 (n=8); segment 0.12 (n=8)

**small_chunks** (run `20261228T140314.707784Z-7712_small_chunks_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 3 won, 2 lost, 21 tied: within noise (won F13, F17, F28; lost F08, F26)
  - MRR: 11 won, 4 lost, 11 tied: within noise (won F03, F06, F13, F15, F16, F17, F18, F19, F24, F25, F28; lost F07, F08, F10, F26)
  - Answer in top 10: 4 won, 2 lost, 20 tied: within noise (won F15, F18, F24, F28; lost F08, F26)
  - Answer in passages used: 4 won, 2 lost, 20 tied: within noise (won F15, F18, F24, F28; lost F08, F26)
- Slowest stages: search 0.30 s (p50), 0.63 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.62 (n=4); narrative 0.67 (n=6); point_in_time 0.88 (n=8); segment 0.62 (n=8)
- Answer in top 10 by kind of question: cross_company 0.25 (n=4); narrative 0.25 (n=6); point_in_time 0.69 (n=8); segment 0.25 (n=8)

**child_chunks** (run `20261228T140314.707784Z-7712_child_chunks_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 2 won, 4 lost, 20 tied: within noise (won F14, F28; lost F10, F19, F25, F26)
  - MRR: 7 won, 8 lost, 11 tied: within noise (won F03, F06, F13, F14, F16, F17, F28; lost F07, F08, F10, F15, F19, F23, F25, F26)
  - Answer in top 10: 2 won, 5 lost, 19 tied: within noise (won F16, F17; lost F04, F08, F11, F19, F26)
  - Answer in passages used: 2 won, 5 lost, 19 tied: within noise (won F16, F17; lost F04, F08, F11, F19, F26)
- Slowest stages: search 0.31 s (p50), 1.55 s (p95); rewrite 0.00 s (p50), 0.00 s (p95); rerank 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 0.50 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.00 (n=6); point_in_time 0.56 (n=8); segment 0.12 (n=8)

**parent_child** (run `20261228T140314.707784Z-7712_parent_child_golden_text`)

- Against `child_chunks` (run `20261228T140314.707784Z-7712_child_chunks_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 0 won, 0 lost, 26 tied: no difference
  - Answer in top 10: 0 won, 0 lost, 26 tied: no difference
  - Answer in passages used: 4 won, 0 lost, 22 tied: within noise (won F04, F15, F23, F28)
- Slowest stages: search 0.25 s (p50), 0.38 s (p95); context 0.01 s (p50), 0.04 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.38 (n=4); narrative 0.50 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.00 (n=6); point_in_time 0.56 (n=8); segment 0.12 (n=8)

**with_dedup** (run `20261228T125135.126909Z-d4bc_with_dedup_golden_text`)

- Against `today` (run `20261228T125135.126909Z-d4bc_today_golden_text`):
  - Recall@10: 0 won, 0 lost, 26 tied: no difference
  - MRR: 0 won, 0 lost, 26 tied: no difference
  - Answer in top 10: 0 won, 0 lost, 26 tied: no difference
  - Answer in passages used: 0 won, 0 lost, 26 tied: no difference
- Slowest stages: search 0.21 s (p50), 0.27 s (p95); context 0.00 s (p50), 0.05 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)
- Recall@10 by kind of question: cross_company 0.50 (n=4); narrative 0.67 (n=6); point_in_time 1.00 (n=8); segment 0.50 (n=8)
- Answer in top 10 by kind of question: cross_company 0.12 (n=4); narrative 0.08 (n=6); point_in_time 0.81 (n=8); segment 0.12 (n=8)

### Whole answers

**PROVISIONAL: the answer keys are a draft.**

| Configuration | Questions | Answered when it should | Refused when it should | Asked when it should | Right lane | Look-ahead leaks | Time per question | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|
| passages_only (provisional) | 40 | 1.00 (n=26) | 1.00 (n=10) | 1.00 (n=4) | 1.00 (n=40) | 0 (n=40) | 0.07 s (p50), 0.17 s (p95) | not compared | 2026-12-23 22:30 | ceed0b7 |

Not tried yet on this set: today, meaning_only, keyword_any_words, keyword_learned_sparse, with_rerank, rerank_50, rerank_50_any_words, with_multi_query, multi_query_checked, with_hyde, with_decompose, small_chunks, child_chunks, parent_child, with_dedup, with_groundedness, with_model_router, with_agent, with_graph.

**passages_only** (run `20261223T222937Z_passages_only_golden_text`)

- Not compared: there is no finished `today` row for the same questions. Run it first, then this one again.
- Slowest stages: search 0.10 s (p50), 0.26 s (p95); rewrite 0.00 s (p50), 0.00 s (p95); rerank 0.00 s (p50), 0.00 s (p95)
- **The question files have changed since this run.** Run it again before comparing it with newer rows.

## Hand-written questions about exact numbers (golden_numbers)

### Whole answers

**PROVISIONAL: the answer keys are a draft.**

| Configuration | Questions | Exact number | Answered when it should | Asked when it should | Right lane | Look-ahead leaks | Time per question | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|
| today (provisional) | 20 | 0.94 (n=18) | 1.00 (n=18) | 1.00 (n=2) | 1.00 (n=20) | 0 (n=20) | 0.00 s (p50), 0.01 s (p95) | – (baseline) | 2026-12-23 22:29 | 8aad966 |
| passages_only (provisional) | 20 | 0.94 (n=18) | 1.00 (n=18) | 1.00 (n=2) | 1.00 (n=20) | 0 (n=20) | 0.00 s (p50), 0.00 s (p95) | Outcome as expected: 0 won, 0 lost, 20 tied: no difference | 2026-12-23 22:29 | 8aad966 |

Not tried yet on this set: meaning_only, keyword_any_words, keyword_learned_sparse, with_rerank, rerank_50, rerank_50_any_words, with_multi_query, multi_query_checked, with_hyde, with_decompose, small_chunks, child_chunks, parent_child, with_dedup, with_groundedness, with_model_router, with_agent, with_graph.

**today** (run `20261223T222928Z_today_golden_numbers`)

- Exact number by kind of question: direct_metric 1.00 (n=12); fiscal_trap 0.83 (n=6)

**passages_only** (run `20261223T222928Z_passages_only_golden_numbers`)

- Against `today` (run `20261223T222928Z_today_golden_numbers`):
  - Outcome as expected: 0 won, 0 lost, 20 tied: no difference
- Exact number by kind of question: direct_metric 1.00 (n=12); fiscal_trap 0.83 (n=6)

## Questions written by a model, tuning half: settings are chosen here (generated_tuning)

A model wrote these questions while looking at the passage, so they reuse its words and are easier to find. Use them to compare rows with each other, not as a measure of real quality.

### Search only

**PROVISIONAL: the answer keys are checked by code and by a second agent, not yet spot-checked by a person.**

| Configuration | Questions | Recall@10 | MRR | nDCG@10 | Answer in top 5 | Answer in top 10 | Answer in passages used | Split answers | Look-ahead leaks | Time per question | Tokens in / out | Cost (USD) | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today (provisional) | 60 | 0.85 (n=60) | 0.56 (n=60) | 0.63 (n=60) | 0.55 (n=60) | 0.60 (n=60) | 0.58 (n=60) | 0 of 64 | 0 (n=60) | 0.21 s (p50), 0.29 s (p95) | 0 / 0 | 0.0000 | – (baseline) | 2026-12-28 12:36 | fc4ffb5-dirty |
| meaning_only (provisional) | 60 | 0.85 (n=60) | 0.56 (n=60) | 0.63 (n=60) | 0.55 (n=60) | 0.60 (n=60) | 0.58 (n=60) | 0 of 64 | 0 (n=60) | 0.21 s (p50), 0.27 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 60 tied: no difference | 2026-12-28 12:36 | fc4ffb5-dirty |
| keyword_any_words (provisional) | 60 | 0.90 (n=60) | 0.57 (n=60) | 0.65 (n=60) | 0.48 (n=60) | 0.58 (n=60) | 0.53 (n=60) | 0 of 64 | 0 (n=60) | 0.22 s (p50), 0.28 s (p95) | 0 / 0 | 0.0000 | Recall@10: 3 won, 0 lost, 57 tied: within noise | 2026-12-28 12:36 | fc4ffb5-dirty |
| keyword_learned_sparse (provisional) | 60 | 0.88 (n=60) | 0.57 (n=60) | 0.65 (n=60) | 0.47 (n=60) | 0.57 (n=60) | 0.52 (n=60) | 0 of 64 | 0 (n=60) | 0.21 s (p50), 0.33 s (p95) | 0 / 0 | 0.0000 | Recall@10: 3 won, 1 lost, 56 tied: within noise | 2026-12-28 12:37 | fc4ffb5-dirty |
| with_rerank (provisional) | 60 | 0.88 (n=60) | 0.58 (n=60) | 0.66 (n=60) | 0.52 (n=60) | 0.60 (n=60) | 0.55 (n=60) | 0 of 64 | 0 (n=60) | 1.50 s (p50), 1.90 s (p95) | 0 / 0 | 0.0000 | Recall@10: 3 won, 1 lost, 56 tied: within noise | 2026-12-28 12:39 | fc4ffb5-dirty |
| rerank_50 (provisional) | 60 | 0.92 (n=60) | 0.62 (n=60) | 0.69 (n=60) | 0.55 (n=60) | 0.67 (n=60) | 0.58 (n=60) | 0 of 64 | 0 (n=60) | 3.08 s (p50), 3.94 s (p95) | 0 / 0 | 0.0000 | Recall@10: 2 won, 0 lost, 58 tied: within noise | 2026-12-28 12:59 | 121571b-dirty |
| rerank_50_any_words (provisional) | 60 | 0.92 (n=60) | 0.61 (n=60) | 0.68 (n=60) | 0.55 (n=60) | 0.65 (n=60) | 0.58 (n=60) | 0 of 64 | 0 (n=60) | 2.99 s (p50), 3.88 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 60 tied: no difference | 2026-12-28 13:02 | 121571b-dirty |
| with_multi_query (provisional) | 60 | 0.90 (n=60) | 0.54 (n=60) | 0.63 (n=60) | 0.48 (n=60) | 0.55 (n=60) | 0.52 (n=60) | 0 of 64 | 0 (n=60) | 5.70 s (p50), 7.26 s (p95) | 6,867 / 6,091 | 0.0000 | Recall@10: 4 won, 1 lost, 55 tied: within noise | 2026-12-28 12:45 | db8a26d-dirty |
| multi_query_checked (provisional) | 60 | 0.92 (n=60) | 0.55 (n=60) | 0.64 (n=60) | 0.47 (n=60) | 0.57 (n=60) | 0.53 (n=60) | 0 of 64 | 0 (n=60) | 6.05 s (p50), 7.87 s (p95) | 6,867 / 6,188 | 0.0000 | Recall@10: 1 won, 0 lost, 59 tied: within noise | 2026-12-28 14:12 | 8db71cb-dirty |
| with_hyde (provisional) | 60 | 0.92 (n=60) | 0.63 (n=60) | 0.69 (n=60) | 0.57 (n=60) | 0.60 (n=60) | 0.60 (n=60) | 0 of 64 | 0 (n=60) | 5.47 s (p50), 6.19 s (p95) | 6,627 / 5,732 | 0.0000 | Recall@10: 5 won, 1 lost, 54 tied: within noise | 2026-12-28 12:51 | db8a26d-dirty |
| with_decompose (provisional) | 60 | 0.85 (n=60) | 0.56 (n=60) | 0.63 (n=60) | 0.55 (n=60) | 0.60 (n=60) | 0.58 (n=60) | 0 of 64 | 0 (n=60) | 0.21 s (p50), 0.29 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 60 tied: no difference | 2026-12-28 12:37 | fc4ffb5-dirty |
| small_chunks (provisional) | 60 | 0.88 (n=60) | 0.55 (n=60) | 0.63 (n=60) | 0.47 (n=60) | 0.60 (n=60) | 0.55 (n=60) | 0 of 64 | 0 (n=60) | 0.23 s (p50), 0.54 s (p95) | 0 / 0 | 0.0000 | Recall@10: 4 won, 2 lost, 54 tied: within noise | 2026-12-28 14:02 | 8db71cb |
| child_chunks (provisional) | 60 | 0.88 (n=60) | 0.56 (n=60) | 0.64 (n=60) | 0.42 (n=60) | 0.50 (n=60) | 0.48 (n=60) | 1 of 64 | 0 (n=60) | 0.23 s (p50), 0.34 s (p95) | 0 / 0 | 0.0000 | Recall@10: 3 won, 1 lost, 56 tied: within noise | 2026-12-28 14:02 | 8db71cb |
| parent_child (provisional) | 60 | 0.88 (n=60) | 0.56 (n=60) | 0.64 (n=60) | 0.42 (n=60) | 0.50 (n=60) | 0.62 (n=60) | 1 of 64 | 0 (n=60) | 0.25 s (p50), 0.76 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 60 tied: no difference | 2026-12-28 14:03 | 8db71cb |
| with_dedup (provisional) | 60 | 0.85 (n=60) | 0.56 (n=60) | 0.63 (n=60) | 0.55 (n=60) | 0.60 (n=60) | 0.58 (n=60) | 0 of 64 | 0 (n=60) | 0.22 s (p50), 0.32 s (p95) | 0 / 0 | 0.0000 | Recall@10: 0 won, 0 lost, 60 tied: no difference | 2026-12-28 12:37 | fc4ffb5-dirty |

Not tried yet on this set: passages_only, with_groundedness, with_model_router, with_agent, with_graph.

**today** (run `20261228T123608.149389Z-6fdc_today_generated_tuning`)

- Slowest stages: search 0.21 s (p50), 0.29 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

**meaning_only** (run `20261228T123608.149389Z-6fdc_meaning_only_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 0 won, 0 lost, 60 tied: no difference
  - MRR: 0 won, 0 lost, 60 tied: no difference
  - Answer in top 10: 0 won, 0 lost, 60 tied: no difference
  - Answer in passages used: 0 won, 0 lost, 60 tied: no difference
- Slowest stages: search 0.20 s (p50), 0.26 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

**keyword_any_words** (run `20261228T123608.149389Z-6fdc_keyword_any_words_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 3 won, 0 lost, 57 tied: within noise (won G053, G095, G099)
  - MRR: 19 won, 13 lost, 28 tied: within noise (won G001, G027, G038, G048, G052, G053, G057, G068, G069, G079, G095, G097, G098, G099, G100, G113, G114, G117, G125; lost G025, G032, G044, G046, G061, G063, G072, G075, G081, G089, G110, G115, G116)
  - Answer in top 10: 4 won, 5 lost, 51 tied: within noise (won G032, G053, G097, G099; lost G046, G061, G063, G068, G114)
  - Answer in passages used: 1 won, 4 lost, 55 tied: within noise (won G032; lost G046, G061, G063, G114)
- Slowest stages: search 0.22 s (p50), 0.27 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

**keyword_learned_sparse** (run `20261228T123608.149389Z-6fdc_keyword_learned_sparse_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 3 won, 1 lost, 56 tied: within noise (won G095, G099, G119; lost G063)
  - MRR: 19 won, 15 lost, 26 tied: within noise (won G001, G027, G052, G057, G068, G069, G075, G079, G095, G097, G098, G099, G100, G103, G110, G115, G116, G117, G119; lost G032, G034, G038, G046, G048, G053, G061, G063, G072, G081, G085, G089, G093, G101, G113)
  - Answer in top 10: 4 won, 6 lost, 50 tied: within noise (won G032, G097, G099, G115; lost G061, G063, G068, G075, G113, G114)
  - Answer in passages used: 1 won, 5 lost, 54 tied: within noise (won G115; lost G061, G063, G075, G113, G114)
- Slowest stages: search 0.21 s (p50), 0.33 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

**with_rerank** (run `20261228T123608.149389Z-6fdc_with_rerank_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 3 won, 1 lost, 56 tied: within noise (won G038, G053, G095; lost G063)
  - MRR: 16 won, 14 lost, 30 tied: within noise (won G001, G016, G027, G038, G048, G052, G053, G057, G069, G077, G079, G095, G097, G098, G100, G115; lost G010, G018, G034, G046, G061, G063, G075, G081, G085, G089, G093, G109, G110, G114)
  - Answer in top 10: 3 won, 3 lost, 54 tied: within noise (won G097, G100, G115; lost G061, G063, G075)
  - Answer in passages used: 2 won, 4 lost, 54 tied: within noise (won G097, G115; lost G061, G063, G075, G093)
- Slowest stages: rerank 1.28 s (p50), 1.61 s (p95); search 0.20 s (p50), 0.30 s (p95); context 0.00 s (p50), 0.00 s (p95)

**rerank_50** (run `20261228T125608.747805Z-d512_rerank_50_generated_tuning`)

- Against `with_rerank` (run `20261228T123608.149389Z-6fdc_with_rerank_generated_tuning`):
  - Recall@10: 2 won, 0 lost, 58 tied: within noise (won G099, G119)
  - MRR: 7 won, 7 lost, 46 tied: within noise (won G018, G099, G100, G103, G110, G116, G119; lost G038, G046, G053, G063, G089, G109, G115)
  - Answer in top 10: 5 won, 1 lost, 54 tied: within noise (won G032, G036, G053, G099, G110; lost G068)
  - Answer in passages used: 4 won, 2 lost, 54 tied: within noise (won G032, G099, G100, G110; lost G046, G109)
- Slowest stages: rerank 2.79 s (p50), 3.68 s (p95); search 0.22 s (p50), 0.64 s (p95); context 0.00 s (p50), 0.00 s (p95)

**rerank_50_any_words** (run `20261228T125608.747805Z-d512_rerank_50_any_words_generated_tuning`)

- Against `rerank_50` (run `20261228T125608.747805Z-d512_rerank_50_generated_tuning`):
  - Recall@10: 0 won, 0 lost, 60 tied: no difference
  - MRR: 3 won, 4 lost, 53 tied: within noise (won G046, G063, G125; lost G032, G098, G109, G119)
  - Answer in top 10: 0 won, 1 lost, 59 tied: within noise (lost G109)
  - Answer in passages used: 0 won, 0 lost, 60 tied: no difference
- Slowest stages: rerank 2.71 s (p50), 3.68 s (p95); search 0.25 s (p50), 0.37 s (p95); context 0.00 s (p50), 0.00 s (p95)

**with_multi_query** (run `20261228T123951.294657Z-0a1a_with_multi_query_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 4 won, 1 lost, 55 tied: within noise (won G038, G053, G095, G119; lost G063)
  - MRR: 15 won, 18 lost, 27 tied: within noise (won G001, G016, G038, G044, G046, G048, G052, G053, G079, G095, G098, G110, G113, G115, G119; lost G027, G032, G034, G036, G041, G042, G057, G061, G063, G072, G075, G085, G089, G090, G097, G100, G109, G114)
  - Answer in top 10: 1 won, 4 lost, 55 tied: within noise (won G115; lost G057, G063, G068, G075)
  - Answer in passages used: 0 won, 4 lost, 56 tied: within noise (lost G057, G063, G075, G114)
- Slowest stages: rewrite 4.38 s (p50), 6.02 s (p95); search 1.29 s (p50), 1.35 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Note: the LLM is counted as our own, at no cost per token

**multi_query_checked** (run `20261228T140617.147159Z-dba6_multi_query_checked_generated_tuning`)

- Against `with_multi_query` (run `20261228T123951.294657Z-0a1a_with_multi_query_generated_tuning`):
  - Recall@10: 1 won, 0 lost, 59 tied: within noise (won G063)
  - MRR: 8 won, 7 lost, 45 tied: within noise (won G007, G034, G041, G063, G089, G090, G100, G109; lost G016, G032, G044, G048, G053, G113, G116)
  - Answer in top 10: 1 won, 0 lost, 59 tied: within noise (won G063)
  - Answer in passages used: 1 won, 0 lost, 59 tied: within noise (won G063)
- Slowest stages: rewrite 4.53 s (p50), 6.46 s (p95); search 1.50 s (p50), 1.71 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Note: the LLM is counted as our own, at no cost per token

**with_hyde** (run `20261228T123951.294657Z-0a1a_with_hyde_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 5 won, 1 lost, 54 tied: within noise (won G007, G038, G053, G095, G125; lost G048)
  - MRR: 22 won, 12 lost, 26 tied: within noise (won G007, G016, G027, G038, G046, G052, G053, G063, G068, G069, G079, G085, G093, G095, G097, G098, G110, G113, G115, G117, G119, G125; lost G001, G030, G032, G034, G041, G048, G057, G081, G092, G100, G114, G116)
  - Answer in top 10: 3 won, 3 lost, 54 tied: within noise (won G032, G097, G110; lost G048, G057, G114)
  - Answer in passages used: 4 won, 3 lost, 53 tied: within noise (won G032, G068, G097, G110; lost G048, G057, G114)
- Slowest stages: rewrite 4.30 s (p50), 5.18 s (p95); search 1.14 s (p50), 1.31 s (p95); context 0.00 s (p50), 0.00 s (p95)
- Note: the LLM is counted as our own, at no cost per token

**with_decompose** (run `20261228T123608.149389Z-6fdc_with_decompose_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 0 won, 0 lost, 60 tied: no difference
  - MRR: 0 won, 0 lost, 60 tied: no difference
  - Answer in top 10: 0 won, 0 lost, 60 tied: no difference
  - Answer in passages used: 0 won, 0 lost, 60 tied: no difference
- Slowest stages: search 0.21 s (p50), 0.29 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

**small_chunks** (run `20261228T140210.957099Z-11df_small_chunks_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 4 won, 2 lost, 54 tied: within noise (won G038, G053, G119, G125; lost G098, G118)
  - MRR: 23 won, 20 lost, 17 tied: within noise (won G001, G016, G018, G027, G038, G044, G048, G053, G057, G068, G069, G075, G077, G089, G090, G095, G097, G100, G103, G110, G117, G119, G125; lost G010, G025, G032, G034, G042, G046, G061, G063, G072, G079, G081, G085, G092, G093, G098, G109, G114, G115, G116, G118)
  - Answer in top 10: 5 won, 5 lost, 50 tied: within noise (won G032, G036, G092, G110, G119; lost G034, G063, G085, G113, G118)
  - Answer in passages used: 6 won, 8 lost, 46 tied: within noise (won G032, G036, G068, G092, G110, G119; lost G030, G034, G046, G061, G063, G085, G113, G118)
- Slowest stages: search 0.23 s (p50), 0.53 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

**child_chunks** (run `20261228T140210.957099Z-11df_child_chunks_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 3 won, 1 lost, 56 tied: within noise (won G038, G103, G119; lost G010)
  - MRR: 22 won, 17 lost, 21 tied: within noise (won G016, G018, G032, G038, G044, G048, G053, G057, G068, G069, G077, G089, G090, G097, G098, G100, G103, G110, G114, G115, G117, G119; lost G001, G002, G010, G030, G042, G046, G061, G063, G072, G075, G081, G085, G093, G095, G113, G116, G118)
  - Answer in top 10: 4 won, 10 lost, 46 tied: within noise (won G036, G092, G098, G115; lost G010, G031, G044, G046, G068, G077, G093, G113, G114, G118)
  - Answer in passages used: 4 won, 10 lost, 46 tied: within noise (won G036, G092, G098, G115; lost G010, G030, G031, G044, G046, G077, G093, G113, G114, G118)
- Slowest stages: search 0.23 s (p50), 0.34 s (p95); context 0.00 s (p50), 0.00 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

**parent_child** (run `20261228T140210.957099Z-11df_parent_child_generated_tuning`)

- Against `child_chunks` (run `20261228T140210.957099Z-11df_child_chunks_generated_tuning`):
  - Recall@10: 0 won, 0 lost, 60 tied: no difference
  - MRR: 0 won, 0 lost, 60 tied: no difference
  - Answer in top 10: 0 won, 0 lost, 60 tied: no difference
  - Answer in passages used: 8 won, 0 lost, 52 tied: better (won G025, G030, G031, G068, G077, G093, G097, G114)
- Slowest stages: search 0.24 s (p50), 0.73 s (p95); context 0.00 s (p50), 0.02 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

**with_dedup** (run `20261228T123608.149389Z-6fdc_with_dedup_generated_tuning`)

- Against `today` (run `20261228T123608.149389Z-6fdc_today_generated_tuning`):
  - Recall@10: 0 won, 0 lost, 60 tied: no difference
  - MRR: 0 won, 0 lost, 60 tied: no difference
  - Answer in top 10: 0 won, 0 lost, 60 tied: no difference
  - Answer in passages used: 0 won, 0 lost, 60 tied: no difference
- Slowest stages: search 0.21 s (p50), 0.27 s (p95); context 0.00 s (p50), 0.05 s (p95); rewrite 0.00 s (p50), 0.00 s (p95)

## Hand-written questions about suppliers and competitors (relationships)

### Whole answers

**PROVISIONAL: the answer keys are a draft.**

| Configuration | Questions | Answered when it should | Right lane | Drafts rejected | Expected companies named | Look-ahead leaks | Time per question | Tokens in / out | Cost (USD) | Compared with its parent | Date (UTC) | Code |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| today (provisional) | 4 | 1.00 (n=4) | 0.00 (n=4) | 0.00 (n=4) | 0.50 (n=4) | 0 (n=4) | 1.94 s (p50), 3.28 s (p95) | 21,658 / 445 | not known | – (baseline) | 2026-12-23 22:31 | a9e9729 |
| with_graph (provisional) | 4 | 1.00 (n=4) | 1.00 (n=4) | – | 1.00 (n=4) | 0 (n=4) | 0.03 s (p50), 0.08 s (p95) | 0 / 0 | 0.0000 | Outcome as expected: 0 won, 0 lost, 4 tied: no difference | 2026-12-24 12:44 | dc93a4b |

Not tried yet on this set: meaning_only, keyword_any_words, keyword_learned_sparse, with_rerank, rerank_50, rerank_50_any_words, with_multi_query, multi_query_checked, with_hyde, with_decompose, small_chunks, child_chunks, parent_child, with_dedup, passages_only, with_groundedness, with_model_router, with_agent.

**today** (run `20261223T223029Z_today_relationships`)

- Slowest stages: generate 1.32 s (p50), 2.73 s (p95); search 0.49 s (p50), 0.98 s (p95); check 0.01 s (p50), 0.04 s (p95)
- Note: cost not known: set LLM_PRICE_PROMPT_PER_MILLION and LLM_PRICE_COMPLETION_PER_MILLION

**with_graph** (run `20261224T124423.099401Z-4b82_with_graph_relationships`)

- Against `today` (run `20261223T223029Z_today_relationships`):
  - Outcome as expected: 0 won, 0 lost, 4 tied: no difference
- Slowest stages: graph 0.02 s (p50), 0.03 s (p95)
