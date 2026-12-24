# ADR-0031: A Claude Code agent grades the answers and writes the question sets

| | |
|---|---|
| **Status** | Accepted. The machinery is built; nothing has been graded and no question has been written with it yet. **Amended by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):** item 8, how the judge is tested |
| **Date** | 2026-12-25 |
| **Type** | Architecture and process |

## Context

The evaluation needs two jobs that code cannot do: grading whether a written answer is supported by its
passages (the **judge**), and writing a larger set of test questions. The judge was Gemini (ADR-0008). The
questions were to come from calls to the working LLM, the large language model that also writes the answers.

- The free Gemini quota ended after about 21 calls on 24 December 2026. Grading needs hundreds.
- The planned writer, Gemma, and the judge, Gemini, come from the same publisher and may share blind spots.
- A paid key would break the rule that model calls cost nothing.

The owner decided on 25 December 2026: "I will like you to spin up an agent which will act as judge rather than
gemini. we will make the dataset by claude code only."

## Decision

| # | Decision | Reason |
|---|---|---|
| 1 | The judge is a Claude Code agent: a session of Anthropic's coding assistant that gets a written brief | Another model family than the writer, no price per call, no daily limit of 20 |
| 2 | Claude Code agents write the question sets | The same reasons. It does not have to wait for our own LLM server |
| 3 | The work is handed over **by files**. The program writes tasks, an agent writes replies, the program checks them and takes them in (`eval/handover.py`) | An agent is not an address that a program can call |
| 4 | **Blind grading:** a task holds the question, the passages and the answer under a random ID, in shuffled order. It does not say which run, configuration or model the answer comes from | A grader that knows which version is "the improved one" may favour it |
| 5 | A reply passes the same checks as a reply of an LLM. A bad or missing one is listed and not taken in. A run gets its row only when every answer has a grade | The tested code stays in use, and no gap is hidden |
| 6 | **Self-agreement:** one task in ten is given twice, under two IDs and in two files. The program reports how often both grades are the same | An agent cannot be pinned like a call with a fixed model and temperature. This number shows how much it varies |
| 7 | Each grade records the model ID that the person names, the date it was taken in, and the version of the rubric and of the brief | A later reader can see what graded what |
| 8 | The judge counts only after a test. *Changed the same day by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):* code plants mistakes in good answers, and the judge has to find them. At first the owner was to grade about 20 answers by hand for a comparison | A grader has to be tested before it is trusted |
| 9 | Each brief is one file among the prompts, with a version. The program copies it into every tasks file | One copy, and the agent needs nothing else |

**What stays.** The working LLM, which writes answers, rewrites questions and plans for the agent lane, is not
touched: Gemma on the owner's server (ADR-0025). Of ADR-0008 these parts stay: model calls cost nothing, Gemini
reads figures out of press releases, and no LLM is switched on by a key alone. Its part on grading is replaced.

**The second way.** The code can still send grading to Gemini (`JUDGE=gemini`) and question writing to the working
LLM (`LLM=1`). It costs nothing to keep. It is not the default and not the plan.

## Consequences

**Better**

- Writer and judge no longer come from the same publisher.
- Grading and question writing do not wait for a quota, a paid key or our LLM server.

**Costs and limits**

- **Less repeatable.** The same agent may grade differently tomorrow, and a model can change behind its name. The
  answers to this are blind tasks, the recorded model ID, self-agreement and the test with planted mistakes. They
  measure the problem; they do not remove it.
- **The model ID is what the person types.** Code cannot check it.
- **The rules of the brief are requests.** The way back to the run is not in the agent's folder, but nothing
  technical stops an agent from opening other files. The number and length of the passages, and the style of an answer, can
  also hint at a version.
- **A person starts it.** Grading is a step in a Claude Code session, not a part of `make eval`, so it cannot run in
  the automatic checks on GitHub.
- **It is not free of limits.** It uses the owner's Claude Code plan, which has usage limits of its own.
- **Texts leave our machines.** Passages, questions and answers go to Anthropic. The filings are public, so this is
  acceptable, as it was for Gemini.
- **One family writes the questions and grades the answers.** This is acceptable. An answer key is a sentence copied
  word for word, which code checks, and its set stays provisional until it has passed the three checks of
  [ADR-0032](ADR-0032-three-checks-no-manual-verification.md). The judge does not use the key: it grades
  only whether the passages support the answer. The choice of questions can still have a bias of its own, so the
  sets are reported apart from hand-written ones.
- Few tasks are repeated in a small run: 3 of 26. One self-agreement figure proves little; look at several runs.

**What would change the decision**

- A failed test with planted mistakes, or poor self-agreement.
- A working LLM from Anthropic. Then the judge would grade its own family again.
- The need to grade without a person, for example after every merge. That needs a model that a program can call.

How to do it: [runbook, section 6](../runbook.md#6-evaluation). How it is built:
[Testing and evaluation](../lld/testing_and_evaluation.md#7-the-judge-judgepy).
