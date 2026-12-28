# The experiments, one by one

Each experiment of the evaluation plan ([EV1](plans/EV1_evaluation_experiments.md)) gets one card here: what was asked, what
was expected, how it was measured, what came out and what it teaches. Claude Code runs the experiments and writes the
cards. All figures come from [`report.md`](../evaluation_results/report.md), which a program writes.

> **Good practice.** *Write the prediction down before the run.* After a result is known, every explanation sounds obvious. A prediction
> that was wrong shows what we had not understood. Here the predictions are committed to git before the run, so the order can
> be checked.
>
> In an interview: "I committed my prediction before I ran the experiment. Where I was wrong I learned the most."

**The scores in one minute**

| Score | Question it answers | 0 means | 1 means |
|---|---|---|---|
| Recall@10 | Are the right sections of the filings among the ten best that search found? | None was found | All were found |
| MRR | How far up is the first right one? 1st place gives 1, 2nd place 1/2, 3rd place 1/3 | Not found | Always first |
| Answer in top 10 | Does one of the first ten pieces of text contain the sentence that answers the question? | Never | Always |

A **configuration** is a named choice of versions for each step of the pipeline. Every configuration is compared with its
**parent**, which differs in one thing only: how many questions got better (won), worse (lost) or stayed equal (tied).

---

## Card 0. The same search on another machine

**What was asked.** The embedder, the model that turns text into vectors, now runs on the GPU server and not on the laptop. Does
search still find the same things? Without this check every later difference could come from the machine.

**Prediction** (written on 28 December 2026, before the run). Almost no change: Recall@10 stays at 0.67, give or take one question
(0.04), and at most 2 of the 26 questions change. It is the same model with the same weights. The server calculates with
different hardware, and perhaps with less exact numbers, so vectors differ in the last digits. That can swap two chunks with
nearly the same score, and nothing more.

**How it was measured**

- What changes: the machine and the software that run the embedder. The chunks are the same 7,037 pieces of text.
- Compared with: the row of `today` from 23 December 2026.
- Questions: `golden_text`, 26 questions, with **unchanged** answer keys, although one of them (F07) is known to be wrong. It is
  repaired afterwards: one change at a time.
- Command: `make eval SET=golden_text CONFIG=today`

---

## Card 1. The ladder: what does each technique add?

**What was asked.** The system has many search techniques. Which of them helps on our filings, and which only costs time? The
trade calls this an **ablation study**.

**Prediction** (written on 28 December 2026, before the runs)

| Technique | Configuration | I expect | Because |
|---|---|---|---|
| Vectors only | `meaning_only` | A little worse than `today` | Names and exact terms are what word search is good at |
| Word search, any word | `keyword_any_words` | Better MRR than `today` | `today` asks for chunks that contain *all* words of the question. Long questions then find nothing |
| Learned word weights | `keyword_learned_sparse` | About the same as any-word search, or slightly better | The model knows which words of a question matter |
| Reranker | `with_rerank` | The largest gain in MRR and in "answer in top 10" | It reads question and passage together; the vectors were made apart from each other |
| Split the question | `with_decompose` | No difference on the generated questions | They all ask about one company, so there is nothing to split |
| Several wordings | `with_multi_query` | A small gain in recall | More wordings reach more passages, and bring more noise |
| Invented answer | `with_hyde` | No gain, perhaps a loss | The model invents an answer that sounds right for another quarter |

And across all rows: the generated questions score higher than the hand-written ones, because their writer had just read
the passage and borrows its words.

**How it was measured**

- What changes: one technique in each row. Everything else is `today`.
- Compared with: `today`, question by question.
- Questions: `golden_text` (26) and the tuning half of the generated set, `generated_tuning` (60). The final half stays
  untouched until a winner is chosen ([ADR-0033](adr/ADR-0033-tuning-and-final-half.md)).
- Command: `make eval SET=<set> CONFIG="today meaning_only ..."`
