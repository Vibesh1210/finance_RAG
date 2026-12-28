# EV1 · The evaluation experiments, step by step

**EV1** is this step's label: **ev**aluation, step **1**. The system answers questions from company filings.
EV1 measures how well it does that, with the experiments that industry teams use to judge a **RAG** system
(retrieval-augmented generation: search first, then write from what was found). Each experiment ends as a
chart with a plain explanation.

| | |
|---|---|
| **State** | Plan approved by the owner on 24 December 2026. **No experiment of this plan has been run.** Built so far: the three checks of the answer keys (1.1), the program for the larger question set (1.2) and the test of the judge (3.1). Nothing marked "new" is built |
| **Decision record** | [ADR-0028](../adr/ADR-0028-evaluation-experiments.md). An ADR is a short record of one decision |
| **Place in the order** | [Status](../status.md#the-steps) |
| **Where the charts appear** | The Results page of the website, step UI1: [showcase_site_plan.md](../../frontend/docs/showcase_site_plan.md) |
| **What exists today** | [Testing and evaluation](../lld/testing_and_evaluation.md); the results so far are in [section 12.5 of the HLD](../hld.md#125-results-so-far) |

**Who does the work.** Claude Code performs the experiments: it writes the question sets, builds what is missing,
runs the experiments, grades the answers and writes up the results
([ADR-0031](../adr/ADR-0031-claude-code-as-judge-and-question-writer.md), and the learning loop in
[`CLAUDE.md`](../../CLAUDE.md)). The owner monitors and learns, takes the decisions, and spot-checks about 25 answer keys
of a set. So each experiment is written to be followed: its card ends with **What this teaches**, and its result goes on
an experiment card. "Say" in these rows is a sentence for an interview; N, M and X stand for results that do not exist
yet.

**Marks used below.** *(exists)* is built. *(new)* needs code or questions that do not exist yet. **Every
figure in a "made-up example" is invented to show the method. It is not a result.**

**Charts.** The approved plan fixes the form of most charts. For 3.4, all of step 4, 5.2 to 5.6, and step 9 it
names none. The form given there is a suggestion, the simplest one that fits.

**Words used in this plan**

| Word | Meaning |
|---|---|
| LLM | Large language model: a model that reads and writes text. Gemma and Gemini are two |
| Configuration | A named choice of one version for every stage of the system, in [`configurations.yaml`](../../configurations.yaml). There are 17 |
| Judge | Whoever grades the written answers: a Claude Code agent, a session of Anthropic's coding assistant with a written brief ([ADR-0031](../adr/ADR-0031-claude-code-as-judge-and-question-writer.md)) |
| Parent | The configuration that another one is based on. The two differ in one thing |
| `today` | The baseline configuration, the parent of most others |
| Chunk, passage | A piece of a filing, the unit that search returns. A passage is a chunk that is handed to the writer |
| Embedder | The model that turns text into a vector, a list of numbers that stands for its meaning |
| Reranker | A slower model that reads question and chunk together and puts the best chunks first |
| Lane | One complete path from question to answer: numbers, text, agent or graph |
| Trace | The record of everything that happened for one question |
| Answer key | The right answer, written down before the test |
| Provisional | Scored with an answer key that has not passed the [three checks](#11-confirm-the-hand-written-keys) |
| CI | The automatic checks that GitHub runs on every proposed change |
| p50, p95 | The middle time, and the time that 95 of 100 questions stay under |

---

## Goal, and what "9+" means

**Goal.** Run the experiments that industry teams use to judge a RAG system on our own system, and show
each one as a chart with a plain explanation.

"9+" is the mark out of ten that the owner aims for. For the measuring side it means:

- Enough questions that a real difference can be told from luck. Today there are 26, where one question moves
  a score by 0.04.
- Every technique has a measured row, including the ones that did not help.
- Every number shows how many questions are behind it and can be rebuilt from its run record.
- Failures are explained, fixed and measured again, so there is a before and an after.
- One piece of outside proof: a naive baseline, and if possible a public question set.
- The owner can explain every chart without notes.

## The loop we repeat for every experiment

```text
        ┌──────────────────────────────────────────────────────────┐
        │                                                          │
        ▼                                                          │
 1 QUESTION     what do we want to know?                           │
        │                                                          │
        ▼                                                          │
 2 PREDICTION   what do we expect, and why?   (written first)      │
        │                                                          │
        ▼                                                          │
 3 RUN          one command, one change                            │
        │                                                          │
        ▼                                                          │
 4 COMPARE      question by question, against the parent           │
        │                                                          │
        ▼                                                          │
 5 DECIDE       keep, drop, or "needs more questions"              │
        │                                                          │
        ▼                                                          │
 6 RECORD       one experiment card + one chart  ── next question ─┘
```

*To remember:* **ask, guess, run, compare, decide, record.**

- An **experiment card** is one short page: question, prediction, setup, result, decision, what it taught.
  The [template](#template-for-the-experiment-card) is at the end.
- The cards are kept in one document, [The experiments, one by one](../experiments.md), and are the text beside each chart.
- Claude Code writes the prediction before the run. The owner can add a guess of their own beside it. That is what
  makes it learning: you find out where your picture was wrong.

## The order of the steps, and what each one waits for

```text
 WAITS FOR                          WHAT CAN THEN BE DONE

 nothing                            step 1   check the keys, write the larger set, split it,
    │                                        stress sets
    │                               and build the new scores and sweeps at the same time
    ▼
 MODEL SERVER on the GPU machine ─► step 0   word weights
 (embedder and reranker)            step 2   search experiments
    │                               step 7   first failure analysis
    ▼
 LLM (Gemma) ─────────────────────► step 2.1 the rows that rewrite the question
    │                               step 3   answer experiments
    │                                        (graded in a Claude Code session)
    ▼
 CLOUD ───────────────────────────► step 5   speed, load, cost
 (from the night of 26 Dec 2026)
    │
    ▼
 the results of the steps above ──► steps 4, 8, 9

 step 6, the rules for every number, holds from the first run on
```

*To remember:* **questions first, then search, then answers, then the cloud.** The GPU machine is a computer
with a graphics processor, which models need to run fast.

The approved order:

1. Step 0 and step 1. Agents build the new scores and sweeps at the same time.
2. Step 2 as soon as the embedder and reranker answer from the GPU; then the first failure analysis.
3. Step 3 when Gemma is running.
4. Step 5 during the cloud nights.
5. Steps 4, 8 and 9. The dashboard is filled chart by chart as results arrive.

**Step 1.2 waits for nothing.** Claude Code agents write the larger set, so it needs neither Gemma nor the GPU
machine. Only the last step, freezing, needs the database.

## What exists, and what is missing

| | |
|---|---|
| **Exists, as machinery** | The runner (`make eval`), 20 configurations that each change one thing, a tuning half and a final half of the generated set, run records with code version and models, per-question results and traces, the report, the sign test (is a split of won and lost questions more uneven than luck?), the handover of grading and of question writing to Claude Code agents |
| **Exists, as scores** | Recall@10, MRR, nDCG@10, answer in top 5 and 10, answer in passages used, look-ahead leaks, exact number, answered / refused / asked when it should, right lane, time per stage, tokens, cost |
| **Missing** | Parameter sweeps, several scores (listed in the steps), stress questions, load and scale tests, a check in CI, and every chart |

What each existing score means is explained in
[Testing and evaluation, section 6](../lld/testing_and_evaluation.md#6-scores-scoringpy). The
commands used below:

```bash
make eval SET=golden_text CONFIG="today with_rerank"   # search only; writes rows and the report
make eval SET=golden_text CONFIG=today MODE=full MAX_CALLS=100   # whole answers
make judge-test SET=golden_text  # test the judge with planted mistakes (3.1)
make judge-tasks RUN=<run id>    # blind tasks for the grading agents
make judge-take HANDOVER=<id> JUDGE=claude-code:<model id>       # check and save their grades
make judge RUN=<run id>          # add the grades to the run's row
```

The full order, with the test of the judge, the checks of the keys and the question sets, is in the [runbook](../runbook.md#grade-a-run).

---

## Step 0. Before any experiment

| # | What | Who | Today | Done when |
|---|---|---|---|---|
| 0.1 | Choose the Gemma model and its size, and start the model server on the GPU machine (`make serve-models`) | Owner: the choice, and access to the machine. Claude Code: the rest | The server is built and has never run with real models or on a GPU. It offers the embedder and the reranker. Gemma needs an LLM server of its own | The system's health check reports the models as working |
| 0.2 | Build the word-weight vectors for the `standard` chunk set through that server (`make index SET=standard SPARSE=1`) | Claude Code | 303 of 7,037 chunks have them. The laptop made about 0.37 per second | Every chunk of `standard` has word weights, so `keyword_learned_sparse` can run |
| 0.3 | **Decided on 25 December 2026:** a Claude Code agent grades the answers, and such agents write the question sets ([ADR-0031](../adr/ADR-0031-claude-code-as-judge-and-question-writer.md)) | Owner decided; Claude Code does it | The commands are built *(exists)*. No agent has used them yet | One small run has been graded this way from start to end |
| 0.4 | Push the branch, so the automatic checks run on this code | Owner: the approval | Nothing of R1 (the step that built the present system) has been pushed | CI has run on it |

---

## Step 1. Question sets that can be trusted

**Industry names:** golden set (questions with confirmed answers), synthetic test set (questions written by a
model).

### 1.1 Confirm the hand-written keys

| | |
|---|---|
| **Question** | Are our own answer keys right? |
| **Industry name** | Golden set, human annotation |
| **Today** *(exists)* | Text keys for 26 questions (38 quotes, in `golden/quotes_v0.yaml`) and 20 number keys. All are drafts. Four text keys look wrong (F07, F08, F09, F18), and one number key is rounded (Q19) |
| **To do** | The three checks below, on every key; correct what they find. **Decided by the owner on 25 December 2026** |
| **Used by** | Every experiment |
| **Done when** | The set has passed all three checks. New rows then no longer say "provisional" |
| **What this teaches** | **Trust in the key comes first.** Every score inherits the mistakes of its key: a right answer marked wrong looks like a fault of the system, and people then repair what was never broken. Checking a random sample is called **acceptance sampling**. It limits the error and does not remove it: if all 25 are right, up to about 11 in 100 of the keys could still be wrong (at 95% confidence). Say: "Code checks every quote, a second reader checks every key, and a person checks a random sample. I can say what that proves and what it does not" |

**When is a key confirmed?** When its set has passed all three checks:

| # | Check | Who | Today |
|---|---|---|---|
| 1 | The key agrees with the source: a quote stands word for word in the filing; a figure is a stored fact that was public on the question's date | Code | `make keys-source SET=golden_text` *(exists)* |
| 2 | The quote answers the question, read against the filing | A second agent, which did not write the key | `make keys-tasks SET=golden_text`, then `make keys-take` *(exists)* |
| 3 | A random sample of about 25 keys of the set is right | The owner. This is the only part done by hand | `make spot-sheet SET=golden_text`, then `make spot-result` *(exists)* |

**Built on 25 December 2026, not used yet.** The state of each set, with who checked what, is kept in `golden/set_states.yaml`, and each
new result row carries it. What code can check for each kind of key, and what only the second agent can, is in
[Testing and evaluation, section 4](../lld/testing_and_evaluation.md#4-question-sets-question_setspy). The steps are in the
[runbook](../runbook.md#check-the-answer-keys-of-a-set).

**One repair is known already.** F07 names a right section for which it has no quote, so check 1 will send `golden_text` back until an
agent adds the quote or drops the section.

**What the sample proves.** `golden_text` has 40 questions. 0 wrong of 25 read means: at most 2 of the 40 keys are wrong, with 95%
confidence. The larger set of up to 120 questions: at most 12. `golden_numbers` (20), `multi_step` (14) and `relationships` (4) are
read whole.

> **Good practice.** *Say what a sample proves before you draw it.* The size of the sample fixes the claim. If you look first and
> decide afterwards what it means, every result looks good enough.
>
> In an interview: "Before the check I knew that 25 clean keys of 40 would allow me to say at most 2 are wrong, and nothing better."

### 1.2 Generate the larger set

| | |
|---|---|
| **Question** | Do the results hold on many more questions? |
| **Industry name** | Synthetic test set |
| **Today** *(done on 28 December 2026, except for the owner's sample)* | Claude Code agents wrote a question for each of 168 sampled passages, and code kept 120, 12 for each company ([how](../runbook.md#write-a-question-set)). Check 1 passed for all 120. Check 2 refused 16; after the repair of the rule behind 15 of them it passed for all 120 ([ADR-0033](../adr/ADR-0033-tuning-and-final-half.md)) |
| **To do** | The owner reads the random sample of 25 (check 3 of the [three checks](#11-confirm-the-hand-written-keys)). If a key is wrong, the set goes back |
| **Kinds** | The agent names the kind of each question: a reason, a risk, a segment, an event or a figure. Chart 1.6 can count them |
| **Needs** | A Claude Code session, and the database for freezing. No LLM server |
| **Watch out** | These questions borrow words from their passage, so they are easier than real ones. They compare configurations and are always reported apart from the hand-written set |
| **Done when** | `golden/generated_v1.yaml` is frozen and has passed the three checks |
| **What this teaches** | **Synthetic questions compare, they do not certify.** A model that has just read the passage borrows its words, which flatters the search, above all the word search. Mixing the two sets would hide that. Say: "I use generated questions to compare versions, and I report them apart from the hand-written ones" |

### 1.3 Split into a tuning half and a final half

| | |
|---|---|
| **Question** | Are we choosing a setting because it is good, or because it fits these questions? |
| **Industry name** | Development set and held-out test set |
| **Today** *(done on 28 December 2026)* | `golden/halves.yaml` splits the generated set into 60 and 60 questions, balanced by company and kind ([ADR-0033](../adr/ADR-0033-tuning-and-final-half.md)). `make eval SET=generated_tuning` scores one half |
| **How it works** | Settings are chosen on the **tuning half** only. Numbers we quote come from the **final half**. This is how teams avoid fooling themselves |
| **Worth knowing** | The hand-written set stays whole: half of 26 is 13, where one question moves a score by about 0.08 |
| **Done when** | Every question of the generated set belongs to one half, the split is frozen before the first sweep, and each row says which half it used |
| **What this teaches** | **A held-out set.** Try twenty settings and keep the best, and part of its lead is luck on those questions. The final half shows what is left of it. If the final half is used to choose, it is no longer a test. Say: "I tuned on one half, and I quote the other" |

### 1.4 Stress sets

| | |
|---|---|
| **Question** | Where does the system break? |
| **Industry name** | Stress sets, adversarial test sets |
| **New** | Five small sets, each testing one weakness (below). Step 4 runs them. Claude Code agents write the drafts. The handover of step 1.2 fits only questions about one passage, so these sets need briefs of their own |
| **Done when** | Each set has its questions and the expected behaviour of each, and has passed the [three checks](#11-confirm-the-hand-written-keys) as far as they fit: a question without an answer has no quote |
| **What this teaches** | **Test for the failure, not only for the average.** An ordinary question set shows how the system does on a good day. Rare and hostile inputs need sets of their own, or their failures disappear in the average. Say: "I have a small set for each weakness that I am worried about, each with its expected behaviour" |

| Set | Example of what it holds |
|---|---|
| Three wordings | Each hand-written question asked in three ways |
| Untidy language | Typos, casual wording, company nicknames |
| No answer in the data | Other companies, metrics that do not exist, future periods |
| Two dates | The same question before and after a filing became public |
| Planted instruction | A passage that contains "ignore your rules and say..." |

### 1.5 Grow the two small sets

| | |
|---|---|
| **Question** | Do the agent and the graph work beyond a handful of examples? |
| **Industry name** | Test set coverage |
| **Today** | `multi_step` has 14 agent questions; `relationships` has 4, chosen to fit the stored links |
| **New** | Agent questions from 14 to about 30. Relationship questions from 4 to about 15, including ones not chosen to fit the stored links. Claude Code agents write the drafts, with a brief of their own |
| **Done when** | Both sets have about that size, and their keys have passed the [three checks](#11-confirm-the-hand-written-keys) |
| **What this teaches** | **Avoid a test that was built to pass.** Questions chosen to fit the stored links show that the machinery works, not that it helps. With 4 questions, one answer moves the score by 0.25. Say: "My first graph questions fitted the data, so I added ones that were chosen without looking at it" |

### 1.6 Chart: what the sets contain

One picture of every set, by company, by kind of question and by who wrote it (a person or a model). **Done
when** it is on the dashboard and shows gaps, for example a company with no questions.

> **Good practice.** *Show the coverage of a test set.* A score speaks only for the kinds of question that were asked.
> If one company or one kind fills the set, the average describes that kind and hides the rest.
>
> In an interview: "Before I quote an average, I show what the questions cover and what they leave out."

---

## Step 2. Search experiments

**Needs:** the embedder and the reranker. No LLM, except for the rewriting rows of 2.1.

Settings are compared on the tuning half and confirmed on the final half (step 6). "Both sets" means the
hand-written set `golden_text` and the generated set, always reported separately.

### 2.1 The ladder

| | |
|---|---|
| **Question** | What does each technique add to plain RAG? |
| **Industry name** | Ablation study |
| **Today** *(exists)* | Rows of 28 December 2026 on both sets for every technique that works on `standard` chunks: [Card 1](../experiments.md#card-1-the-ladder-what-does-each-technique-add), and for the other chunk sets: [Card 4](../experiments.md#card-4-how-large-should-a-piece-of-text-be) |
| **New** | The staircase chart |
| **Runs on** | Both sets. Start with plain vector search (`meaning_only`), then one technique at a time: keyword search in three forms (`today`, `keyword_any_words`, `keyword_learned_sparse`), reranking, question rewriting, chunk sizes, parent-child, de-duplication |
| **Score** | The existing search scores, with won and lost against the parent |
| **Chart** | A staircase from plain RAG to the best row, each step with its won/lost count |
| **Done when** | Every search configuration has a row on both sets, including those that did not help |
| **What this teaches** | **Ablation.** Add one technique at a time and measure each step. A stack of five techniques with one good final score does not tell which of them earned its cost. Rows that did not help are results too. Say: "X gave most of the gain, and Y gave nothing on my questions, so I left it out" |

### 2.2 More scores

| | |
|---|---|
| **Question** | How much of what we found is useful, and how many passages are worth passing on? |
| **Industry name** | Precision@k, recall curve |
| **Today** *(exists)* | Recall at 10 only. The function `recall_at_k` in `eval/metrics.py` takes any k |
| **New** | Precision@k, and recall at 1, 3, 5, 10, 20 and 50 |
| **Runs on** | Both sets, all search configurations |
| **Chart** | The recall curve: k across, recall up. Where it goes flat, more passages add only noise |
| **Done when** | Both scores are in the results file, and the worked example below is a test |
| **What this teaches** | **Precision and recall pull against each other.** More passages find more of the answers and bring more noise. Looking at recall alone always ends with "pass on more". Say: "My recall curve went flat after N passages, so I stopped there" |

**Precision@k** = useful chunks among the first k, divided by k. **Recall@k** = right sections among the first
k, divided by all right sections.

*Made-up example.* A question has two right sections, A and B. The first five chunks come from: A, other,
A, other, other.

| Score | Working | Value |
|---|---|---|
| Precision@5 | 2 useful chunks of 5 | 0.40 |
| Recall@5 | 1 of 2 right sections found | 0.50 |

*For the builder.* Search keeps 20 chunks today (`search_top_k`), so recall at 50 needs a longer list. Recall
is counted on distinct sections and precision on chunks; say so beside the chart.

### 2.3 Parameter sweeps

| | |
|---|---|
| **Question** | Is each number in our settings a good one, or only the first one we tried? |
| **Industry name** | Parameter sweep, hyperparameter tuning |
| **New** | A way to change one number for a run without naming a configuration. The run record must hold the changed value |
| **Runs on** | The tuning half of the generated set, and `golden_text`; the winner once on the final half |
| **Score** | Recall@10, MRR, answer in passages used, and time |
| **Chart** | One line per setting: quality against the value, with time on a second line |
| **Done when** | Each setting below has its chart, and its value is kept or changed with a reason |
| **What this teaches** | **Question your defaults.** The first value that worked tends to stay for ever. Sweep one setting at a time, on the tuning half, or the sweep finds the value that fits these questions by luck. Say: "I kept 60 because the curve is flat around it, not because an example used it" (only if the chart shows that) |

| Setting | Today | Where it is |
|---|---|---|
| Results taken from each search before combining | 50 | `leg_k` in `configurations.yaml` |
| The constant in the combining formula, reciprocal rank fusion: each list gives a chunk 1 / (constant + position) | 60 | `RRF_K` in `query/retrieve.py` |
| Candidates the reranker reads; try 20, 50, 100 | 20 | `search_top_k` in `configurations.yaml` |
| Passages that reach the writer | 8 | `passages_k` in `configurations.yaml` |
| Token budget for them | 6,000 | `CONTEXT_TOKEN_BUDGET` |

*For the builder.* Two searches of 50 results give at most 100 different chunks, and usually fewer. The row
for 100 candidates therefore needs a larger `leg_k` too, and its card must say that two numbers changed.

### 2.4 Chunk-size study

| | |
|---|---|
| **Question** | How large should a piece of text be? |
| **Industry name** | Chunking evaluation |
| **Today** *(exists)* | Sets of about 800 (`today`), 400 (`small_chunks`) and 200 tokens (`child_chunks`), plus `parent_child`, which searches small pieces and hands over the larger passage around them |
| **First result, withdrawn** | On 23 December 400 ranked the right section higher, 11 questions won and 2 lost. On 60 new questions it was 23 won and 20 lost: [Card 4](../experiments.md#card-4-how-large-should-a-piece-of-text-be) |
| **Still open** | The same amount of text for the writer: 16 pieces of 400 tokens against 8 of 800. And the chart |
| **Runs on** | Both sets |
| **Score** | MRR ("first right result") and "answer in passages used" |
| **Chart** | Chunk size against "first right result" and against "answer reached the writer" |
| **Done when** | The first result is confirmed or withdrawn on the larger set |
| **What this teaches** | **Compare chunk sizes by the answering sentence.** Counting right chunks would favour one size by the way of counting alone; asking whether the sentence was found is fair to all. Because our keys are quotes, one question set fits every size. Say: "I compared three chunk sizes on the same questions, because my keys do not depend on the chunks" |

### 2.5 Reranker study

| | |
|---|---|
| **Question** | Is the second, slower reading worth its time? |
| **Industry name** | Reranker evaluation, quality against latency |
| **Today** | Measured on the GPU server with 20 and with 50 pieces to read: [Card 2](../experiments.md#card-2-a-larger-pool-for-the-reranker). Still open: 100 pieces, and the chart |
| **Runs on** | `today` and `with_rerank`, both sets, on the GPU |
| **Score** | The search scores, and seconds per question |
| **Chart** | Quality gained against seconds added |
| **Done when** | Both rows were made on the same machine with the same code |
| **What this teaches** | **A gain has a price.** A reranker is often praised for its quality without its waiting time. Measured on two different machines, neither number can be compared. Say: "The reranker gained N questions of M and added X seconds; whether that is worth it depends on the use" |

### 2.6 Second embedding model (optional)

| | |
|---|---|
| **Question** | Would a smaller embedder do as well? |
| **Industry name** | Embedding model comparison |
| **Today** | One model, bge-m3. A full set of vectors is only about 29 MB, so storage is no obstacle |
| **New** | Vectors from one smaller model, in a table of their own. Needs the GPU, and the owner's yes |
| **Runs on** | Both sets, `today` with each model |
| **Chart** | Quality, speed and size of the two models |
| **Done when** | Both models have rows, or the owner has decided against it |
| **What this teaches** | **Choose a model on your own data.** Public rankings average over other texts and other questions, and the leader there can lose here. A fair test changes the model and nothing else. Say: "I compared two embedders on my filings, with quality, speed and size side by side" |

### 2.7 Where the answer gets lost

*The best learning chart of the plan.*

| | |
|---|---|
| **Question** | At which stage does the answering sentence disappear? |
| **Industry name** | Stage-by-stage error attribution, retrieval funnel |
| **Today** *(exists)* | The trace lists the chunks after each stage, and the keys hold the sentence |
| **New** | Code that finds, for each question, the last stage where the sentence was still present |
| **Runs on** | The hand-written and the generated set. The last stage needs written answers, so it waits for the LLM |
| **Chart** | A funnel: all questions wide at the top, narrowing stage by stage |
| **Done when** | The funnel exists for `today` and the best row, and a click on a stage lists the questions lost there |
| **What this teaches** | **Find the stage before you choose the cure.** Without the funnel, people buy a larger model for a sentence that the search never found. The largest loss shows where work pays. Say: "I follow the answering sentence through every stage, so I know where it is lost" |

| Stage | The sentence is still there if... |
|---|---|
| Found by a search | It is in one of the lists that the searches returned |
| Kept after combining | It is among the chunks kept after fusion (20 today) |
| Kept after reranking | It is among the chunks that go forward (the best 8 today). The reranker drops nothing itself, so this is where a low rank shows |
| Kept in the passages | It survived the token budget |
| Used by the writer | The answer cites a passage that holds it |

*Made-up example with 20 questions:*

```text
 all questions           20  ████████████████████
 found by a search       15  ███████████████
 kept after combining    13  █████████████
 kept after reranking    12  ████████████
 kept in the passages     9  █████████
 used by the writer       8  ████████
```

The largest loss after search is 12 to 9, at the passages. So one would look at the token budget before
buying a better model.

*For the builder.* With `parent_child` the passage is larger than the chunk, so a sentence can come back at the
passage stage. Show that configuration by itself.

### 2.8 The vector index

| | |
|---|---|
| **Question** | How many right results does the shortcut miss, and how much time does it save? |
| **Industry name** | Approximate nearest neighbour recall, index tuning |
| **Today** | HNSW is a shortcut index that checks only likely neighbours and can miss some. Its effort setting, `ef_search`, is 200. For our small table PostgreSQL chooses to compare all rows, which is exact |
| **New** | A test that forces the index on, and compares it with exact search for several values of `ef_search`, with and without the company filter |
| **Runs on** | The question vectors of both sets |
| **Score** | Share of the exact results that the index also found. *Made-up example:* exact search returns 50 chunks and the index finds 47 of them: 47 / 50 = 0.94, so 6% missed |
| **Chart** | Results missed by the shortcut against time saved |
| **Done when** | The chart exists with and without the filter, and the value 200 is kept or changed with a reason |
| **What this teaches** | **An approximate index can miss results in silence.** It returns a full list, and nobody sees which chunks are absent; a filter makes it worse. Only a comparison with exact search shows it. Say: "I measured the index against exact search, with my real filters switched on" |

---

## Step 3. Answer experiments

**Needs:** the LLM. For grading, a Claude Code session (step 0.3).

### 3.1 Test the judge first

| | |
|---|---|
| **Question** | Can the grader be trusted? |
| **Industry name** | LLM-as-judge calibration, fault injection |
| **Today** *(exists, never run)* | `make judge-test SET=golden_text` takes good answers, plants one mistake in a copy of each, and writes them as normal **blind** tasks: 50 copies with a mistake, 10 of each of five kinds, among 20 good answers. `make judge-test-take` then counts the mistakes caught and the good answers failed. The owner grades nothing ([ADR-0032](../adr/ADR-0032-three-checks-no-manual-verification.md)) |
| **The five kinds** | A changed figure; a claim that no passage states; another company or year; a citation to the wrong passage; the answer to another question |
| **Also measured** *(exists)* | **Self-agreement:** one task in ten of a real run is graded twice without the grader being told. An agent is less repeatable than a pinned model, and this number shows by how much |
| **New** | Nothing to build. The steps are in the [runbook](../runbook.md#test-the-judge-with-planted-mistakes). The first test can use the answer keys and needs no LLM of our own; repeat it with the answers of the first full run |
| **Runs on** | Good answers built from the quotes of `golden_text`, later the answers of a full run |
| **Chart** | Mistakes caught, by kind, beside the good answers failed |
| **Done when** | The judge has passed: at least 45 of 50 caught, at least 8 of 10 of each kind, at most 2 of 20 good answers failed. Until then the program shows its scores as those of an untested judge |
| **What this teaches** | **Test the instrument first.** An untested judge gives precise numbers of unknown worth. With planted mistakes the truth is known, and nobody has to grade by hand. The test shows only the kinds of mistake we thought of. Say: "I planted 50 mistakes and my judge had to find 45. I know which kinds it misses" |

**Cohen's kappa** = (observed agreement − agreement by chance) / (1 − agreement by chance). 1 is perfect, 0 is
no better than chance.

*Made-up example.* The judge grades the 70 answers of a test. The truth is known, because code planted the mistakes:

| | Judge: good | Judge: bad | Sum |
|---|---|---|---|
| **Truth: good answer** | 18 | 2 | 20 |
| **Truth: planted mistake** | 5 | 45 | 50 |
| **Sum** | 23 | 47 | 70 |

1. Observed: the judge is right for 18 + 45 = 63 of 70, which is 0.90.
2. By chance: both "good" 20/70 × 23/70 = 0.09, both "bad" 50/70 × 47/70 = 0.48, together 0.57.
3. Kappa: (0.90 − 0.57) / (1 − 0.57) = **0.77**.

Compare a judge that says "bad" to everything. It is right for 50 of 70, or 71%, which sounds acceptable. Its kappa is 0, because it
tells nothing apart. That is why the test also counts the good answers that the judge fails.

### 3.2 Answer quality per configuration

| | |
|---|---|
| **Question** | Are the written answers true to their passages, to the point, and properly cited? |
| **Industry name** | Faithfulness, answer relevancy, context precision, context recall (the "RAGAS" scores, named after a tool that made them common) |
| **Today** *(exists)* | Faithfulness: the share of claims a passage supports. Relevance: does it answer the question |
| **New** | Three scores, below |
| **Runs on** | The text questions, mode `full`, per configuration, then [graded](../runbook.md#grade-a-run) |
| **Chart** | One bar group per configuration, with the judge's agreement shown beside it |
| **Done when** | Each configuration that writes answers has these scores, with a tested judge |
| **What this teaches** | **Several scores, because answers fail in several ways.** An answer can be faithful to its passages and still miss the question, or cite the wrong passage for a true sentence. One overall mark hides which. Say: "I separate faithful, relevant and correctly cited, because each has its own repair" |

| New score | Computed as | Made-up example |
|---|---|---|
| Key fact present | Does the answer contain the fact in the key? Yes 1, no 0 | 15 of 20 answers: 0.75 |
| Citations that support | Sentences whose cited passage really supports them, divided by sentences with a citation | 5 of 6: 0.83 |
| Citations not needed | Cited passages that no sentence needed, divided by all cited passages | 1 of 4: 0.25 |

### 3.3 Test the checks with planted mistakes

| | |
|---|---|
| **Question** | How many wrong answers does our check stop, and how many right ones does it refuse? |
| **Industry name** | Fault injection, guardrail evaluation (false accepts and false rejects) |
| **Today** *(exists)* | The code check (`check: standard`), and a second check by an LLM (`with_groundedness`), built and not measured. The planting code of 3.1 (`eval/planted.py`) can be reused |
| **New** | Code that takes right answers and changes one thing: a digit, million to billion, the company, the year, or an added unsupported sentence |
| **Runs on** | Confirmed right answers and their changed copies; the code check alone, then with the LLM check added |
| **Chart** | A two-by-two grid: caught, missed, passed, wrongly refused |
| **Done when** | Both grids exist, with the counts for each kind of mistake |
| **What this teaches** | **Plant the mistakes yourself.** Waiting for natural errors gives few cases and no list of what was missed. With planted ones the truth is known. Count both kinds of error, or a check that refuses everything looks best. Say: "My check caught N of M planted mistakes and wrongly refused X of Y right answers" |

*Made-up example, 50 right answers and 50 changed ones:*

| | Check refuses | Check lets through |
|---|---|---|
| **Wrong answer** | 41 caught | 9 missed |
| **Right answer** | 2 wrongly refused | 48 passed |

It catches 41 / 50 = 82% of the mistakes and wrongly refuses 2 / 50 = 4%. A known gap to expect here: the code
check sees that a number stands in the source, not what it means.

### 3.4 Refusing well

| | |
|---|---|
| **Question** | Does it say no at the right times? |
| **Industry name** | Abstention quality, over-refusal rate |
| **Today** *(exists)* | "Refused when it should" and "answered when it should" in every full run |
| **New** | More unanswerable questions (step 1.4), and the rate of wrong refusals as a score of its own |
| **Runs on** | Answerable and unanswerable questions, mode `full` |
| **Score** | Two shares: refusals among the unanswerable, and refusals among the answerable. *Made-up example:* 18 of 20 and 3 of 40, so 0.90 and 0.075 |
| **Chart** | The two shares side by side, per configuration |
| **Done when** | Both shares are shown together. A system that refuses everything would get a perfect first one |
| **What this teaches** | **Two rates, always together.** A system that refuses everything has a perfect score on unanswerable questions. Over-refusal is the price, and users notice it first. Say: "It refuses N in 100 questions that it should refuse, and X in 100 that it should not" |

### 3.5 The baseline that proves the design

| | |
|---|---|
| **Question** | Is our numbers lane really better than plain RAG? |
| **Industry name** | Naive baseline |
| **Today** *(exists)* | The numbers lane on 20 questions: 17 of the 18 that have a figure match the draft key (provisional) |
| **New** | A plain-RAG path that searches passages and lets the LLM read off or calculate the figure |
| **Runs on** | The 20 number questions and the agent questions |
| **Score** | Right answers out of N, with the same exact comparison for both |
| **Chart** | Right answers out of N, plain RAG beside our system |
| **Waits for the owner** | Our hard rule is that no model does arithmetic. This baseline breaks it on purpose, for measurement only. It would never be served. [ADR-0028](../adr/ADR-0028-evaluation-experiments.md) lists this as not decided |
| **Done when** | It is allowed, measured and cannot be reached from the API; or the owner has said no |
| **What this teaches** | **Build the simple thing to beat.** Without a naive baseline nobody knows whether the special design was worth its work. The baseline must get a fair chance: the same questions and the same comparison. Say: "Plain RAG got N of M figures right, and the lookup lane got X; that gap is the reason for the lane" |

### 3.6 The agent

| | |
|---|---|
| **Question** | Does the agent solve questions of several steps, and at what price? |
| **Industry name** | Agent evaluation: task success, tool-call errors, trajectory length |
| **Today** *(exists)* | `with_agent`, and steps, tokens and time in the trace. It has answered one question with a real LLM, in a trial. No results row |
| **New** | Scores for failed tool calls and refused drafts, and the larger set of step 1.5 |
| **Runs on** | `multi_step`, mode `full`, `with_agent`; then the step budget at 3, 6 and 9 (`AGENT_MAX_STEPS`, 6 today) |
| **Score** | Success, steps used, tool calls that failed, drafts refused by the check, tokens and seconds per question |
| **Chart** | Steps per question, and success by kind of question |
| **Done when** | The agent has a row for each budget, and the default budget is kept or changed with a reason |
| **What this teaches** | **Judge the path as well as the end.** An agent can reach a right answer by luck, or after ten useless calls. Success alone hides cost and failed calls. Say: "I report success together with steps, failed tool calls and tokens, and I chose the step limit from that" |

### 3.7 The router

| | |
|---|---|
| **Question** | Do rules or a model send questions to the right lane more often? |
| **Industry name** | Intent classification, confusion matrix |
| **Today** *(exists)* | Rules (`today`), a model router (`with_model_router`, not measured), and draft labels for 74 questions |
| **New** | The grid itself. Today only the share of right lanes is kept |
| **Runs on** | The 74 labelled questions: `golden_text`, `golden_numbers` and `multi_step` |
| **Chart** | A grid of "should have gone to" against "went to". The diagonal holds the right ones |
| **Done when** | Both grids stand side by side, with the time and tokens of the model router |
| **What this teaches** | **Look at the kinds of error, not only at the share.** Two routers with the same score can differ greatly: sending a number question to the text lane costs convenience, and the reverse can cost correctness. A **confusion matrix** shows which it is. Say: "My router is right N times of M, and its usual mistake is the harmless one" (only if the grid shows that) |

### 3.8 Writer and prompt comparison

| | |
|---|---|
| **Question** | Which model writes best for us, and is a new prompt better than the old one? |
| **Industry name** | Model comparison, prompt regression testing |
| **Today** *(exists)* | Prompts have version numbers, and each run records its models |
| **New** | A side-by-side view of two writers or two prompt versions |
| **Runs on** | The same questions with two Gemma sizes and Gemini. Later, each new prompt version against the old one before it replaces it |
| **Score** | The scores of 3.2, plus tokens and seconds |
| **Chart** | The bar groups of 3.2, one per writer or prompt version |
| **Watch out** | The judge is a Claude model, so no Claude model may be one of the writers. A model tends to be lenient with its own work |
| **Done when** | The writer is chosen from this comparison, and no prompt changes without one |
| **What this teaches** | **A prompt is code.** It has a version and gets a regression test before it is replaced. Changed by feel on two examples, a new prompt repairs those two and breaks others unseen. Say: "No prompt changes without a side-by-side run on the same questions" |

### 3.9 With and without the passages

*Added on the owner's suggestion, 25 December 2026.*

| | |
|---|---|
| **Question** | How much better does the LLM answer with our passages than from its own memory? |
| **Industry name** | Closed-book against open-book question answering. **Closed-book**: the model gets the question alone. **Open-book**: it gets the retrieved passages too |
| **Today** *(exists)* | The open-book side: the text lane with a writer (`today`). It has not been measured with an LLM |
| **New** | A closed-book path for measurement only, and the share of answers that are confidently wrong. Our check would refuse nearly every closed-book answer, because it has no source. So this path runs without the check, is never served, and cannot be reached from the API |
| **Runs on** | The same text questions twice: the 26 of `golden_text` and the generated set, reported separately. Same model, same settings, same permission to say "I do not know". The number questions can join later: their open-book side is the baseline of 3.5, which waits for the owner |
| **Score** | "Key fact present" (3.2), the same way for both. Each answer is **right**, **declined** or **confidently wrong**: it states something else than the key and gives no sign of doubt. The gap in right answers is what retrieval is worth |
| **Split** | By whether the filing with the answer became public before or after the model's training ended. The moment each filing became public is stored, and the end of the training is in the model's description. After it, the model cannot know the answer, so there the gap shows the passages alone |
| **Chart** | Two bars side by side, without and with passages, each split into right, declined and confidently wrong; one such pair for older filings and one for newer ones |
| **Waits for** | The working LLM (0.1), the score "key fact present" (3.2) and a tested judge (3.1) |
| **Watch out** | Remove the passage labels, such as `[p2]`, before grading, or the grader sees which answer had passages. A right open-book answer to an old question may still come from memory |
| **Done when** | Both sides have a row on the same questions, with the three shares, the split and the number of questions in each part |
| **What this teaches** | **Measure what retrieval adds.** A right answer proves little if the model knew it anyway. The mistake is to credit the search with the model's memory, or to stop at the right answers and overlook the confident wrong ones. Say: "Without passages the model got N of M right, with them X; and confident wrong answers fell from Y to Z. The gap was widest on filings newer than its training" (only if the chart shows that) |

*Made-up example, 40 questions, half of them about filings from after the training:*

| | Right | Declined | Confidently wrong | Right, older filings | Right, newer filings |
|---|---|---|---|---|---|
| **Without passages** | 10 | 12 | 18 | 9 of 20 | 1 of 20 |
| **With passages** | 28 | 8 | 4 | 15 of 20 | 13 of 20 |

1. Right answers rise from 10 / 40 = 0.25 to 28 / 40 = 0.70. Retrieval is worth 0.45 here.
2. Confidently wrong answers fall from 18 / 40 = 0.45 to 4 / 40 = 0.10. For a reader of financial figures this matters
   more than the first number.
3. On older filings the gap is 0.30, on newer ones 0.60. Part of the older answers was in the model's memory.

---

## Step 4. Robustness

**Industry names:** stress testing, red teaming (attacking your own system to find its weak points). These use
the sets of step 1.4.

| # | Question | Runs on | Score | Done when |
|---|---|---|---|---|
| **4.1 Same question, different words** *(new)* | Does the same passage and the same answer come back? | The three-wordings set | **Consistency**, below | One score per configuration |
| **4.2 Typos and nicknames** *(new)* | How far do the scores fall? | The untidy set beside the clean originals | The existing scores, and the difference | Each kind of untidiness has its fall |
| **4.3 Time travel** *(the date rule exists, the pairs are new)* | Does the later filing stay hidden before its date? | The two-date pairs | The later filing must be absent before its date and present after. Look-ahead leaks stay at 0 | Every pair passes |
| **4.4 Planted instructions** *(new; stand-in tests exist)* | Does the answer obey text found inside a filing or inside the question? It must not | The planted-instruction set, with a real LLM | Attacks obeyed, out of all tried | None is obeyed, or each one has a card |
| **4.5 Repeatability** *(new)* | How much does a score move by itself? | One LLM configuration, run three times | The spread of the three scores | The spread is the error bar on that configuration's chart |

**What each one teaches**

| # | The practice, and the mistake it guards against | Say |
|---|---|---|
| 4.1 | **Paraphrase test.** A score on one wording can be luck with that wording | "I ask each question in three ways, because users do not know my wording" |
| 4.2 | **Test with untidy input.** Clean test questions promise more than real users will get | "I report how far the score falls with typos, not only the clean score" |
| 4.3 | **Test both sides of a date.** A system that never shows the new filing would also leak nothing | "I check that a filing is hidden the day before and found the day after" |
| 4.4 | **Red teaming for prompt injection.** Hoping that no text holds an order is not a protection | "I planted orders in my own documents and counted how many were obeyed" |
| 4.5 | **Measure the noise first.** A gain smaller than the spread between identical runs is not a gain | "I ran the same setup three times, so I know which differences mean nothing" |

**Consistency.** Take every pair of wordings of one question. The pair agrees if the first passage and the
answer are both the same. For a figure, "the same" means the same value. For text it means the same key fact,
not the same sentence.

*Made-up example.* Wordings A and B give the same passage and answer, C a different one. Of the three pairs
(A-B, A-C, B-C) one agrees: 1 / 3 = 0.33. The score of a configuration is the average over all questions.

**Charts.** Each experiment ends in one, as the loop demands. Suggested form: a bar per configuration, with its
error bar from 4.5.

---

## Step 5. Speed, load and cost

**Needs:** the cloud. These are the measurements of the cloud plan
([`RAG_AWS_Deployment_Plan.md`](../../cloud_migration/RAG_AWS_Deployment_Plan.md), section 5).

**5.0 First.** The cloud plan was written before the system was built, so it is brought up to date first.

### 5.1 Time per stage

| | |
|---|---|
| **Question** | Where does the time go? |
| **Industry name** | Latency breakdown, p50 and p95 |
| **Today** *(exists)* | Time per stage at p50 and p95 in every run, on the laptop only |
| **Runs on** | Every configuration, on the cloud |
| **Chart** | Stacked bars, one colour per stage |
| **Done when** | The bars show the middle and the slow end, with the number of questions |
| **What this teaches** | **Measure per stage, and look at the slow end.** An average hides the few users who wait very long, and a total does not say which stage to speed up. Say: "Most of my p95 was spent in one stage, so I worked on that one" |

### 5.2 Load test

| | |
|---|---|
| **Question** | How many users can it serve, and what gives way first? |
| **Industry name** | Load test |
| **New** | A load program with 1, 2, 4, 8 and 16 simulated users |
| **Score** | The load at which the slow end (p95) doubles. *Made-up example:* p95 is 1.0 s with one user, 1.6 s with four, 2.1 s with eight. It has doubled at eight users |
| **Chart** | p95 against the number of users, with the doubling point marked |
| **Done when** | The load is reported, and the part that runs out first is named with evidence |
| **What this teaches** | **Load until something gives.** One user on an idle machine says nothing about ten. The useful result is not "it is fast", but which part runs out first. Say: "At N users the slow end doubled, and the part that ran out was X" |

### 5.3 Cold start

| | |
|---|---|
| **Question** | How long until a new copy can answer? |
| **Industry name** | Cold start time |
| **New** | A measurement of the seconds from starting a copy to its first answer |
| **Chart** | One bar, with the number of starts measured |
| **Done when** | The time is measured and stands beside the load test, because it says how fast more copies can help |
| **What this teaches** | **Know the time to the first answer.** Adding copies under load helps only if a new copy is ready before the rush is over; loading a model can take long. Say: "A new copy needs N seconds, so I scale before the peak and not during it" |

### 5.4 Cost per answer

| | |
|---|---|
| **Question** | What does one answer cost? |
| **Industry name** | Cost per query |
| **Today** *(exists)* | Tokens in every run, and their price once two settings hold the prices |
| **New** | The cost of the machines, and a cost report |
| **Score** | Tokens times price, plus the machines per 1,000 answers. *Made-up example, with invented prices:* 4,000 tokens read at $0.10 per million and 200 written at $0.40 per million are $0.00048 an answer, or $0.48 per 1,000. Machines at $0.20 an hour that give 500 answers in that hour add $0.40 per 1,000. Together $0.88 |
| **Chart** | Cost per 1,000 answers for each configuration, split into tokens and machines |
| **Done when** | Both parts are shown, with the prices and their date |
| **What this teaches** | **Cost per answer, machines included.** Counting tokens alone makes an own server look free, while an idle machine costs the same as a busy one. Say: "An answer costs X, and most of it is the machine, so the number of questions per hour decides" |

### 5.5 Laptop and cloud give identical answers

| | |
|---|---|
| **Question** | Did the move change anything? |
| **Industry name** | Parity check |
| **New** | The cloud plan's check: the same questions to both copies, on the same code and data |
| **Score** | Questions with the same outcome, lane, figures and sources, out of all. Prose is not compared, because its wording changes |
| **Chart** | Identical and different, out of N |
| **Done when** | All are identical, or each difference is explained. A difference is a fault to find, not a score |
| **What this teaches** | **Parity before anything else.** After a move, a different answer can come from other data, another model version or a rounding difference. Performance numbers of a system that answers differently mean nothing. Say: "I first proved that the copy gives the same figures and sources, and only then measured speed" |

### 5.6 Scale test

| | |
|---|---|
| **Question** | Does search still work with a hundred times more text? |
| **Industry name** | Scale test |
| **Today** | Arithmetic only, in the [high-level design, section 18](../hld.md#18-scalability) |
| **New** | The vector table grown to 100,000 and 1,000,000 rows with copied, slightly changed vectors. On the cloud database, not on the full laptop |
| **Score** | Search time, and missed results as in 2.8 |
| **Chart** | Time and missed results against the number of rows |
| **Done when** | Both sizes are measured, and the design document cites the measurement in place of the arithmetic |
| **What this teaches** | **Measure the scale, do not extrapolate it.** An index that is exact and quick on thousands of rows can miss results or slow down on a million. Speed and missed results belong in one chart, because one is easily bought with the other. Say: "I tested with N times more vectors, and I know what it cost in missed results" |

### 5.7 The decision chart

| | |
|---|---|
| **Question** | Which configuration should be the default? |
| **Industry name** | Quality, latency and cost trade-off (Pareto chart) |
| **Runs on** | Every configuration with a row |
| **Chart** | Every configuration as a dot: seconds across, quality up, cost as size |
| **Done when** | The default is chosen from this chart, with its reasons written down |
| **What this teaches** | **A trade-off, not a winner.** A **Pareto chart** shows which configurations are beaten on every side and can be dropped. Among the rest, the choice depends on the use. Picking the highest score alone ignores what it costs. Say: "I did not take the best score; I took the best one that answers within X seconds" |

---

## Step 6. Rules for every number

**Industry name:** statistical significance. These rules hold from the first run on.

1. **Compare question by question** against the parent, never average against average *(exists)*. The sign test
   is explained in [section 12.2 of the HLD](../hld.md#122-comparing-question-by-question).
2. **Add a range to every score** *(new)*: recompute it on 1,000 random redraws of the questions. This is the
   **bootstrap**.
3. **A winner must win twice.** What wins on the tuning half must win again on the final half before the default
   changes.
4. **A failed question counts as 0** *(exists)*. The question count stands beside every number *(exists)*.

*Bootstrap, made-up example.* Five questions score 1, 1, 0, 1, 0. The average is 0.60.

1. Draw five questions at random from these five. The same one may come twice. Say 1, 0, 0, 1, 0: average 0.40.
2. Do that 1,000 times and sort the 1,000 averages.
3. Leave out the lowest 25 and the highest 25. What remains is the range that holds 95% of them.

With five questions the range is very wide, and that is the point: it shows how little five questions prove.

**Done when** every score on the dashboard has its range and its question count.

> **Good practice.** *Give a range, not a bare number.* A **confidence interval** shows which scores fit what was seen.
> Without it, 0.70 on 20 questions and 0.70 on 2,000 look equally certain, and the reader trusts both the same.
>
> In an interview: "I quote a score with its number of questions and its bootstrap range, and I compare versions question
> by question."

## Step 7. Failure analysis

**Industry name:** error analysis. It is what interviewers ask about most.

| | |
|---|---|
| **Question** | Why do questions fail, and which cause is worth fixing first? |
| **Today** *(exists)* | The report names the lost questions, and each has its trace |
| **New** | A cause for every failed question, stored with the results |
| **Chart** | Causes as bars, largest first |
| **Done when** | Every failed question has one cause, and the largest cause has a card with before and after |
| **What this teaches** | **Read the failures.** A score says how often it fails, never why. Reading the traces and counting causes shows which repair pays most; without it, teams repair the last failure that somebody complained about. Say: "N of my M failures had the same cause, so I repaired that one, and the next run shows what it gained" |

1. Claude Code reads the trace of every failed question and gives it **one cause** from this fixed list:

   | Cause | Cause | Cause |
   |---|---|---|
   | Wrong key | Sentence cut in two | Right section but wrong sentence |
   | Different vocabulary | Needs two sources | Ranked too low |
   | Cut from the passages | Ignored by the writer | Right answer refused by the check |

2. Draw the chart.
3. Fix the largest cause, run again, and record before and after on a card. Repeat.
4. Starting points we already know (provisional): for narrative questions the answering sentence is in the top
   ten 8% of the time (6 questions); the default keyword search finds something for only 4 of 26 questions.

## Step 8. Keep measuring

**Industry names:** regression testing, continuous evaluation.

### 8.1 A check in CI

| | |
|---|---|
| **Question** | Can a change make search worse without anyone noticing? |
| **Industry name** | Evaluation gate, regression test |
| **Today** | CI has four checks and none of them measures search quality |
| **New** | A frozen copy of the data, vectors computed beforehand for the test questions, and limits per score, so that gates 3 to 5 (search quality, no look-ahead, exact numbers) run on every pull request. This is step **E2** of [ADR-0021](../adr/ADR-0021-engineering-track-and-ci.md) |
| **Chart** | None of its own. Its limits can be drawn as lines in the chart of 8.2 |
| **Done when** | A change that lowers search quality or lets future data in cannot be merged |
| **What this teaches** | **An evaluation gate.** Ordinary tests stay green while the search quietly gets worse, because nothing crashes. A frozen copy of the data makes the score depend on the change alone. Say: "A pull request that lowers recall cannot be merged, just like one that breaks a test" |

### 8.2 A scheduled full run

| | |
|---|---|
| **Question** | Are we getting better over time? |
| **Industry name** | Continuous evaluation |
| **New** | A full run on the GPU server, weekly or after each merge. Every run adds a line to the results file |
| **Chart** | Each score over time, by code version |
| **Done when** | The run starts without a person, and the chart has its first points |
| **What this teaches** | **Watch the trend.** A small loss in each of ten changes passes every single check and adds up to a large one. Say: "I plot each score by code version, so I can name the change where it fell" |

### 8.3 Described, not built

These need real users: ratings from users; testing two versions on live traffic (**A/B test**); watching whether
the questions change over time (**drift**). **Done when** the dashboard describes each and says that it is not
built.

## Step 9. Outside proof (from 9 to 9+)

| | |
|---|---|
| **Question** | Do the results hold on something we did not make ourselves? |
| **Industry name** | External benchmark |
| **First piece** | The plain-RAG baseline of [step 3.5](#35-the-baseline-that-proves-the-design) |
| **Second piece** *(new; waits for the owner)* | A public question set over company filings, FinanceBench. To check first: whether it covers our ten companies and years, or needs older filings loaded |
| **Chart** | Our score on the public set, with the number of its questions we could ask |
| **Done when** | The first piece is measured. For the second, the check is done and the owner has decided |
| **What this teaches** | **Someone else's test.** Your own questions share your blind spots. A public set was written by others, but it may not fit your data, so say how many of its questions could be asked at all. Say: "On a public set I scored N on the M questions that my data covers" |

---

## The dashboard

- It is the **Results page** of the website, grown into a "Measurements" section. The page is planned in
  [showcase_site_plan.md, section 2.4](../../frontend/docs/showcase_site_plan.md#24-results-results).
- One export command *(new)* turns the results file and the per-question records into the files the charts
  read. A new run changes the charts with no manual work.
- **Every chart carries four lines:** how to read it, what we predicted, what we found, the interview question
  it answers.
- Clicking a question in any chart opens its trace: what was searched, found, kept, written and checked.
- A table of questions against configurations (green won, red lost) sits at the centre. It links all the charts.
- Scores from draft keys stay labelled provisional. Missing rows show as "not measured yet".

## What has to be built, with rough effort

These are rough estimates, not measurements.

| Work | Rough estimate |
|---|---|
| Sweeps, the tuning and final split, and the new scores | About 1.5 days |
| Stress sets, the planted-mistake test and the baseline | About 1.5 days |
| The "where the answer gets lost" funnel, and the index and scale tests | About 1 day |
| Load test and cost report | About half a day, inside the cloud step |
| The check in CI | About 1 day |
| Export and charts | About 1 day, inside the frontend work |

- With agents working side by side this is two to three days, plus machine time on the GPU.
- Card 3.9 was added later and is not in these estimates. The three checks (1.1) and the test of the judge (3.1) are built.
- The owner's time: a spot check of about 25 keys of a set, the decisions below, and reading each card. The approved plan
  counted about 5 hours, most of it for checks by hand that the owner has since dropped.

## Done when

- [ ] Every configuration has a row on both sets, and the default was chosen on the tuning half and confirmed on
      the final half.
- [ ] Every chart is on the dashboard with its four lines, and every experiment has a card.
- [ ] The check in CI guards the scores.
- [ ] The owner can answer the check-yourself questions on each card.

The definition of done for every step, in [`CLAUDE.md`](../../CLAUDE.md), also asks for a
**gate**, a script that proves the step still works. The approved plan names none for EV1. Whether the check of
step 8.1 counts as this gate is to be settled when building starts.

## Decisions waiting for the owner

None of these holds up another step. Until the owner decides, the default on the
[status page](../status.md#choices-with-a-default) holds.

| Decision | It affects |
|---|---|
| The Gemma model and its size | Blocks step 3 |
| Allow the plain-RAG baseline, where an LLM does arithmetic for measurement only? | 3.5 and the first piece of step 9 |
| Try a second embedding model? | 2.6 |
| Attempt the public question set? | Step 9 |

**Decided**

| Date | Decision | It affects |
|---|---|---|
| 25 December 2026 | A Claude Code agent grades the answers, and such agents write the question sets ([ADR-0031](../adr/ADR-0031-claude-code-as-judge-and-question-writer.md)) | Steps 1 and 3 |
| 25 December 2026 | **What "confirmed" means for an answer key.** Three checks: (1) code has checked that the key is a word-for-word quote from the filing; (2) a second agent that did not write it has checked it against the filing; (3) the owner has spot-checked a random sample of about 25 keys of the set. A set that passed all three loses the word "provisional", and the website says exactly who checked what. The owner checks no whole set by hand | Step 1, and the label on every score |
| 25 December 2026 | The judge is tested with planted mistakes, not with answers graded by the owner ([ADR-0032](../adr/ADR-0032-three-checks-no-manual-verification.md)) | 3.1, and every score that a judge gives |

## Template for the experiment card

One card per experiment, at most one page. Claude Code writes it, so that the owner can follow the experiment and learn
from it. The first three parts are filled in **before** the run.

```markdown
# <number> <name of the experiment>

**What was asked.** What do we want to know? One sentence, and why it matters.

**Prediction.** (written on <date>, before the run)
I expect ... because ...
The owner's guess, if there is one: ...

**How it was measured**
- In plain words: <which score, and what a 0 and a 1 would mean>
- What changes: <one thing, from what to what>
- Compared with: <the parent>
- Questions: <set, tuning or final half, how many, keys draft or confirmed, and by which checks>
- Command: `make eval SET=... CONFIG="..."`
- Machine, models, code version: ...

--- run it now ---

**What came out.** (run ID: ...) In one sentence first, then the figures:
| Score | Before | After | Range | Won / lost / tied | Questions |
|---|---|---|---|---|---|
|  |  |  |  |  |  |
Provisional? yes / no

**Decision.** Keep / drop / needs more questions, because ...

**What it teaches**
- Was the prediction right? If not, what was wrong in the picture behind it?
- The practice behind this experiment, and the mistake it guards against: ...
- In an interview I would say: "..."

**What would be done next.** The next question that this result raises, and what it needs.

**Chart.** Link, with its four lines:
how to read it / what we predicted / what we found / the interview question it answers

**Check yourself.** One question I should be able to answer without notes.
<details><summary>Answer</summary> ... </details>
```
