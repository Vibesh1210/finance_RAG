# ADR-0028: EV1: the evaluation experiments, each with a prediction, a card and a chart

| | |
|---|---|
| **Status** | Accepted as a plan; its experiments are not built. Four points wait for the owner. **Amended by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):** no hand grading, no hand-checked sets |
| **Date** | 2026-12-24 |
| **Type** | Process and scope |

## Context

The system is a RAG system (retrieval-augmented generation: search first, then write from what was found).
R1, the step that built its present form, decided to build first and measure afterwards (ADR-0025). The
machinery for measuring exists. The evidence is thin:

- 26 search questions, with answer keys that nobody has confirmed;
- 11 of 17 configurations measured (a configuration is a named choice of one version per stage);
- no written answer graded, and no chart.

The owner asked for the experiments that industry teams run on a RAG system, step by step, with charts and
explanations, to learn from and to show. The plan was approved on 24 December 2026.

## Decision

The work is one step, called **EV1** (evaluation, step 1). The full plan is
[EV1_evaluation_experiments.md](../plans/EV1_evaluation_experiments.md).

| # | Decision | Reason |
|---|---|---|
| 1 | Every experiment follows one loop: question, prediction, run, compare, decide, record. The prediction is written before the run | Learning happens where the prediction was wrong |
| 2 | The questions are split into a tuning half and a final half. Settings are chosen on the first; numbers we quote come from the second. A winner must win on both before a default changes | A setting can fit the questions it was chosen on by luck |
| 3 | Every experiment ends in an experiment card (one page) and a chart. Techniques that did not help are shown too | A number without its story teaches nothing |
| 4 | Every score shows its number of questions and a range | 26 questions prove little, and the reader must see that |
| 5 | Order: question sets first; search when the model server on the GPU machine answers; answers when the LLM (large language model) runs; speed, load and cost during the cloud step; then robustness, continuous checks and outside proof | Each part waits for what it needs |
| 6 | E2, the evaluation check in CI (automatic checks on GitHub), becomes a part of EV1, its step 8.1 | It guards the scores that EV1 produces |
| 7 | The charts appear on the Results page of the website, step UI1 (ADR-0029) | One place for all results |

**Not decided yet. These wait for the owner:**

| Question | Why it is open |
|---|---|
| Which Gemma model, and which size? | Nothing that needs written answers can start without it |
| May a plain-RAG baseline, in which an LLM does arithmetic, be built for measurement only? | It touches the hard rule that no model does arithmetic. **Until the owner says yes, the rule stands without exception and the baseline is not built.** If allowed, it is never served |
| Try a second embedding model? | Optional; needs time on the GPU machine |
| Attempt a public question set (FinanceBench)? | Not checked yet whether it covers our companies and years |

**Decided since:** who grades the answers. A Claude Code agent does, and such agents also write the question sets
([ADR-0031](ADR-0031-claude-code-as-judge-and-question-writer.md), 25 December 2026).

## Consequences

- Nothing is measured by this decision. The scores of today stay provisional until the keys have passed the
  three checks of ADR-0032.
- The hard rules do not change.
- The sweeps, new scores, stress sets, load test, CI check and chart export have to be built.
- Of the owner's time it needs a spot check of about 25 keys for each set, and reading the cards. At first about five
  hours were planned, most of them for checks by hand.
- When one of the open questions is answered, this record is updated in the same change.
- When EV1 is built, its content moves into the high-level and low-level design, and the plan is deleted
  (ADR-0030).
