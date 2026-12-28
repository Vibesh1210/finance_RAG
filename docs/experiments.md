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

**What came out.** (run `20261228T123400.368937Z-b72d`) Nothing changed at all. All 26 questions got the same scores as before.

| Score | Laptop, 23 December | GPU server, 28 December | Won / lost / tied |
|---|---|---|---|
| Recall@10 | 0.67 | 0.67 | 0 / 0 / 26 |
| MRR | 0.40 | 0.40 | 0 / 0 / 26 |
| Answer in top 10 | 0.37 | 0.37 | 0 / 0 / 26 |
| Time, middle question | 0.14 s | 0.99 s | |

The scores are provisional: the owner's sample of the keys is still open.

**Decision.** Later differences can be blamed on the technique and not on the machine. The time could not stay as it was.

**Why the search was seven times slower.** The server is not slow; the way to it is long. Our program opened a new connection for
each request, and greeting the server through the tunnel took longer than the work. It now keeps one connection open, and a search takes
0.2 s. The scores are not touched by this.

**What it teaches**

- The prediction was right, and too careful: not even one question moved.
- Moving a model is a change like any other, so it gets its own run. If the machine and the technique change together, nobody can
  say which of them caused the difference.

> **Good practice.** *Keep connections open.* Opening a connection costs several trips to the server and back before the first byte of
> work. Next to the server nobody notices. Through a tunnel or between two data centres it can be most of the waiting time.
>
> In an interview: "Search took one second and the model needed a fraction of it. The rest was opening a connection each time. Reusing the
> connection made it five times faster without touching the model."

**Check yourself.** Why was a known mistake in one answer key left alone for this run?

<details><summary>Answer</summary>

Because only one thing may change at a time. With a repaired key and a new machine in the same run, a different score could have come from
either.

</details>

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

**What came out.** (runs `20261228T123608.149389Z-6fdc`, `20261228T123951.294657Z-0a1a`, `20261228T125135.126909Z-d4bc`, `20261228T125608.723157Z-f6ca`) One technique beats today's default by more than luck, and on one score only: with an invented answer (`with_hyde`) the
right section stands higher (MRR, 35 won and 14 lost on both sets together). No single technique brings the *answer* into the top 10 more
often. The records of the runs show why, and that is worth more than the scores.

In each cell the first figure is for the 60 generated questions and the second for the 26 hand-written ones.

| Configuration | Recall@10: 60 / 26 questions | MRR | Answer in top 10 | Time |
|---|---|---|---|---|
| `today` | 0.85 / 0.69 | 0.56 / 0.37 | 0.60 / 0.33 | 0.2 s |
| `meaning_only` | 0.85 / 0.69 | 0.56 / 0.31 | 0.60 / 0.31 | 0.2 s |
| `keyword_any_words` | 0.90 / 0.69 | 0.57 / 0.39 | 0.58 / 0.35 | 0.2 s |
| `keyword_learned_sparse` | 0.88 / 0.73 | 0.57 / 0.38 | 0.57 / 0.40 | 0.2 s |
| `with_rerank` | 0.88 / 0.75 | 0.58 / 0.44 | 0.60 / 0.38 | 1.5 s |
| `with_decompose` | 0.85 / 0.69 | 0.56 / 0.44 | 0.60 / 0.35 | 0.2 s |
| `with_multi_query` | 0.90 / 0.54 | 0.54 / 0.34 | 0.55 / 0.29 | 5.7 s |
| `with_hyde` | 0.92 / 0.75 | 0.63 / 0.48 | 0.60 / 0.35 | 5.5 s |
| `with_dedup` | 0.85 / 0.69 | 0.56 / 0.37 | 0.60 / 0.33 | 0.2 s |

Won / lost / tied against the parent, question by question, again 60 first and then 26:

| Configuration | Parent | Recall@10 | MRR | Answer in top 10 |
|---|---|---|---|---|
| `meaning_only` | `today` | 0 / 0 / 60; 0 / 0 / 26 | 0 / 0 / 60; 1 / 2 / 23 | 0 / 0 / 60; 1 / 1 / 24 |
| `keyword_any_words` | `today` | 3 / 0 / 57; 0 / 0 / 26 | 19 / 13 / 28; 10 / 6 / 10 | 4 / 5 / 51; 3 / 2 / 21 |
| `keyword_learned_sparse` | `today` | 3 / 1 / 56; 1 / 0 / 25 | 19 / 15 / 26; 10 / 9 / 7 | 4 / 6 / 50; 4 / 1 / 21 |
| `with_rerank` | `today` | 3 / 1 / 56; 2 / 0 / 24 | 16 / 14 / 30; 9 / 7 / 10 | 3 / 3 / 54; 3 / 1 / 22 |
| `with_decompose` | `today` | 0 / 0 / 60; 0 / 0 / 26 | 0 / 0 / 60; 3 / 0 / 23 | 0 / 0 / 60; 1 / 0 / 25 |
| `with_multi_query` | `today` | 4 / 1 / 55; 0 / 5 / 21 | 15 / 18 / 27; 5 / 8 / 13 | 1 / 4 / 55; 0 / 2 / 24 |
| `with_hyde` | `today` | 5 / 1 / 54; 3 / 2 / 21 | 22 / 12 / 26; 13 / 2 / 11 | 3 / 3 / 54; 1 / 1 / 24 |
| `with_dedup` | `today` | 0 / 0 / 60; 0 / 0 / 26 | 0 / 0 / 60; 0 / 0 / 26 | 0 / 0 / 60; 0 / 0 / 26 |

The scores are provisional: the owner's sample of the keys is still open. No run saw a filing from after the question's date.

**Four things that the records show**

**1. The word search did almost nothing, and nobody had noticed.** `today` is called hybrid: it searches by meaning and by words. Its word search
asks for pieces that hold *every* word of the question, and it found something for 1 of 60 generated questions and 4 of 26 hand-written ones.
That is why `meaning_only` scores the same on the generated set. With `keyword_any_words` and `keyword_learned_sparse` the word search
contributes to every question.

**2. More right sections, but not more answers.** The better word searches and the extra wordings find more of the right *sections*. The *piece with
the answer* is not in the top 10 more often. The reason is how the lists are combined. Question G061 shows it:

```text
 the piece that answers G061
     by meaning   1st place  ── 1/(60+1)  = 0.0164 ──┐
                                                     ├── 0.0279 ──► 11th place, out of the top 10
     by words    27th place  ── 1/(60+27) = 0.0115 ──┘

 a piece that is only fairly good, but in both lists
     by meaning   8th place  ── 1/(60+8)  = 0.0147 ──┐
                                                     ├── 0.0294 ──► stands above it
     by words     8th place  ── 1/(60+8)  = 0.0147 ──┘
```

The number 60 makes first place worth hardly more than eighth place. Whoever is best in one list loses to whoever is average in both.

**3. The reranker got too little to read.** It reorders the 20 pieces that search hands over. The answering piece was among them for 39 of 60
questions, and in 36 cases it was in the top 10 already. A perfect reranker could therefore have gained 3 questions of 60 on that score.

**4. The model invents dates.** For `with_multi_query` our Gemma words each question in three more ways. The prompt says "Keep every company name and period
unchanged". It still added a year that was not in the question to 36 of 258 wordings:

| The question says | Gemma searched for | In truth |
|---|---|---|
| Walmart, "fiscal year 2025" | "the fiscal year ending January 31, 2026" | It ended on 31 January 2025 |
| Deere, "fiscal year 2025" | "the fiscal year ending December 31, 2025" | It ended on 2 November 2025 |
| ExxonMobil, no year at all | "during 2023" | The question means the newest report |

Search then looks for the wrong year. On the hand-written set five questions lost a right section and none won one; in four of
the five an invented date was in the wordings. This is the reason for our rule that
periods come from a stored calendar and never from a model.

**Were the predictions right?**

| Technique | Expected | What happened |
|---|---|---|
| Vectors only | A little worse | Equal on the generated set, slightly worse MRR on the other. The reason was not the one I gave: there was hardly any word search to lose |
| Any word | Better MRR | The direction is right (29 won, 19 lost on both sets), within luck |
| Learned word weights | Like any word | Right |
| Reranker | The largest gain | **Wrong.** I had not checked how many answers were in its pool |
| Split the question | No difference on generated questions | Right. On the hand-written ones, some of which compare companies, MRR won 3 and lost 0 |
| Several wordings | A little more recall, more noise | Right on the generated set (4 won, 1 lost). **Wrong on the hand-written one** (0 won, 5 lost), mostly because of the invented dates |
| Invented answer | No gain, perhaps a loss | **Wrong.** The best MRR of all rows on both sets. I expected text about the wrong quarter. My explanation, which is not tested: the prompt forbids figures, so Gemma writes in the tone of a report, and that tone is close to the right section. It does not find the answering piece more often: 4 won, 4 lost |
| Generated against hand-written | Generated scores higher | Right: 0.85 against 0.69 for `today` |

**Decision.** `today` stays the default for now. `with_hyde` is worth combining with the reranker: it has the right section on top, and the answering piece is among its 20 for 47
of 60 questions instead of 39. It costs 5 seconds a question. Three follow-ups come out of this card: a larger pool for the reranker (Card 2), the way the two lists
are combined, and a check by code that throws away a wording with an invented date. `with_dedup` changes nothing in the search scores, because it acts after the search.

> **Good practice.** *Work out the ceiling before you build.* Before adding a reranker, count how often the answer is among the pieces it will read. That
> count is the best result it can reach. Ours was 39 of 60, and 36 were in the top 10 already, so the step could not shine whatever model we chose.
>
> In an interview: "My reranker gained almost nothing. I looked at the candidate pool instead of the model: in a third of the cases the answer was
> not in it. A reranker cannot find, it can only sort."

> **Good practice.** *Score the thing the reader needs.* Finding the right section feels like success, but the writer gets pieces of text. If only sections
> are counted, a change that pushes the answer out of the top 10 looks like progress.
>
> In an interview: "Recall on sections went up and answers in the top 10 did not. So I report both, and I choose by the second."

> **Good practice.** *A rule in a prompt is a wish; a rule in code holds.* The model was told to keep the period and changed it in one wording of seven. If a
> rule matters, let the model write and let code check what it wrote.
>
> In an interview: "Query rewriting made my search worse. The model had silently added wrong fiscal years. I found it by reading the traces of the
> questions that got worse, not by looking at the average."

**Check yourself.** A chunk is 1st by meaning and does not appear in the word list at all. Another is 10th in both. Which one wins with the constant 60?

<details><summary>Answer</summary>

The second: 1/70 + 1/70 = 0.0286 against 1/61 = 0.0164. Two average places beat one excellent place. A smaller constant, or more weight for the
better list, changes that.

</details>

---

## Card 2. A larger pool for the reranker

**What was asked.** On Card 1 the reranker gained much less than expected. Was it the reranker, or what we gave it to read? It can only
reorder the pieces that search hands over. On the tuning half the answering piece was among its 20 pieces for 39 of 60 questions. For the
other 21 even a perfect reranker had nothing to find.

**Prediction** (written on 28 December 2026, after the runs of Card 1 on the generated questions and before these runs)

| Configuration | What changes | I expect | Because |
|---|---|---|---|
| `rerank_50` | The reranker reads 50 pieces instead of 20 | The answering piece is in the pool for about 46 of 60. Answer in top 10 rises from 0.60 to about 0.65 | A larger pool holds more answers, but also more pieces that only look right |
| `rerank_50_any_words` | Also: any word may match in the word search | The best row so far, about 0.68 | The word search finally contributes, and the reranker removes the noise that it brings |

Time grows with the number of pieces read: about 3.5 seconds a question instead of 1.5.

**What would prove me wrong.** The pool holds more answers, and the top 10 does not. Then the reranker itself is the weak part for these
filings, and more reading does not help.

**How it was measured**

- What changes: one setting in each row; the parent of each row is the row before it.
- Compared with: `with_rerank`, then `rerank_50`.
- Questions: `generated_tuning` (60) and `golden_text` (26). The final half stays untouched.
- Command: `make eval SET=<set> CONFIG="rerank_50 rerank_50_any_words"`

**What came out.** (runs `20261228T125608.747805Z-d512` and `20261228T125135.126909Z-d4bc`) The reranker was not the weak part. With 50 pieces to read, the
answer reaches the top 10 more often on both question sets.

In each cell the first figure is for the 60 generated questions and the second for the 26 hand-written ones.

| Configuration | Recall@10: 60 / 26 questions | MRR | Answer in top 10 | Time |
|---|---|---|---|---|
| `today` | 0.85 / 0.69 | 0.56 / 0.37 | 0.60 / 0.33 | 0.2 s |
| `with_rerank` | 0.88 / 0.75 | 0.58 / 0.44 | 0.60 / 0.38 | 1.5 s |
| `rerank_50` | 0.92 / 0.83 | 0.62 / 0.45 | 0.67 / 0.46 | 3.1 s |
| `rerank_50_any_words` | 0.92 / 0.87 | 0.61 / 0.45 | 0.65 / 0.46 | 3.0 s |

Won / lost / tied against the parent, 60 first and then 26:

| Configuration | Parent | Recall@10 | MRR | Answer in top 10 |
|---|---|---|---|---|
| `with_rerank` | `today` | 3 / 1 / 56; 2 / 0 / 24 | 16 / 14 / 30; 9 / 7 / 10 | 3 / 3 / 54; 3 / 1 / 22 |
| `rerank_50` | `with_rerank` | 2 / 0 / 58; 4 / 2 / 20 | 7 / 7 / 46; 7 / 10 / 9 | 5 / 1 / 54; 4 / 1 / 21 |
| `rerank_50_any_words` | `rerank_50` | 0 / 0 / 60; 1 / 0 / 25 | 3 / 4 / 53; 3 / 3 / 20 | 0 / 1 / 59; 1 / 1 / 24 |

How often the answering piece is where it is needed, out of 60 and out of 26:

| Configuration | Among the pieces the reranker reads: 60 / 26 | In the top 10 |
|---|---|---|
| `with_rerank` | 39 / 13 | 36 / 12 |
| `rerank_50` | 48 / 18 | 40 / 14 |
| `rerank_50_any_words` | 49 / 23 | 39 / 14 |

Against `today`, with both sets counted together:

| Configuration | Score | Won / lost | Chance by luck |
|---|---|---|---|
| `rerank_50` | Recall@10 | 10 / 2 | 0.04 |
| `rerank_50` | MRR | 36 / 19 | 0.03 |
| `rerank_50` | Answer in top 10 | 14 / 6 | 0.12 |
| `rerank_50` | Answer among the 8 pieces that reach the writer | 9 / 8 | 1.00 |

"Chance by luck" is the sign test: how often a split at least this uneven would come up if both searches were equally good. Below 0.05 is usually called more than luck. Here several
scores and configurations are tried, so one of them can pass by accident. That is why the final half has to confirm it.

**Where the answers of the 60 generated questions are lost now** (`rerank_50`)

```text
 60 questions
  ├── 12   the answering piece is not among the 50      search did not find it
  ├──  8   it is among the 50, but not in the top 10    the reranker put it too low
  └── 40   it is in the top 10
```

**Were the predictions right?**

- `rerank_50`: yes. About 46 of 60 answers in the pool were expected and 48 came; 0.65 in the top 10 was expected and 0.67 came.
- `rerank_50_any_words`: **no.** I expected the best row and it adds nothing. On the hand-written set the pool holds 23 answers instead of 18, and the top 10
  still holds 14. What I had written down as the sign of a weak reranker happened here: the extra answers are in the pool and stay low.
- Time: 3.1 seconds instead of the expected 3.5.

**Decision.** `rerank_50` is the best candidate so far. It does not become the default yet, for two reasons. The final half has not confirmed it. And the 8 pieces
that reach the writer hold the answer no more often than before, so a written answer would hardly get better. The next cards work on the merging of
the lists, on the invented answer in front of the reranker, and on the number of pieces for the writer.

> **Good practice.** *Follow the answer through the pipeline.* Count at each step how many answers are still there: found by search, in the top 10, among the pieces
> for the writer. The largest drop shows where to work. One score at the end cannot tell you that.
>
> In an interview: "Of 60 answers, search missed 12 and the reranker dropped 8. So I worked on search first."

**Check yourself.** Reading 50 pieces takes twice as long as reading 20. When would you keep 20?

<details><summary>Answer</summary>

When the answer is nearly always among the first 20 already, or when a user waits for the reply and 1.5 seconds more matter. On our questions a pool of 20 holds
the answer for 39 of 60, so the time is well spent.

</details>

---

## Card 3. Throwing away invented years

**What was asked.** On Card 1 the technique "several wordings" lost right sections on the hand-written questions, and Gemma had added
years that nobody asked about. The prompt already forbids it. Does a check by code repair the harm? And is the technique worth
its time then?

**The change.** A wording that names a year the question does not name is not searched. The original question always is.

```text
 the question ──► Gemma writes 3 wordings ──► CODE: is there a year that is not in the question?
                                                 │ no                      │ yes
                                                 ▼                         ▼
                                         search with it              throw it away
```

**Prediction** (written on 28 December 2026, after reading the records of Card 1 and before this run)

| Question set | I expect | Because |
|---|---|---|
| 26 hand-written | Recall@10 rises from 0.54 to about 0.67. That is no better than `today` (0.69) | Wordings are thrown away for 6 questions. In 4 of the 5 that lost a section an invented year was in the wordings |
| 60 generated | No visible change: Recall@10 stays near 0.90 | Only 7 questions lose a wording, and the invented years did little harm there |

So the check repairs the harm, and the technique still does not earn its 5.7 seconds a question.

**What would prove me wrong.** The lost sections stay lost. Then the wordings themselves lead the search away, and the years
were only the part that is easy to see.

**How it was measured**

- What changes: the check, and nothing else. Gemma gets the same prompt and should give the same wordings.
- Compared with: `with_multi_query`, question by question, and with `today`.
- Questions: `generated_tuning` (60) and `golden_text` (26). The final half stays untouched.
- Command: `make eval SET=<set> CONFIG=multi_query_checked`

**What came out.** (runs `20261228T140617.147159Z-dba6` and `20261228T140356.719046Z-8654`) The check repairs most of the harm and harms almost nothing. The technique is still not worth its time.

In each cell the first figure is for the 60 generated questions and the second for the 26 hand-written ones.

| Configuration | Recall@10: 60 / 26 questions | MRR | Answer in top 10 | Time |
|---|---|---|---|---|
| `today` | 0.85 / 0.69 | 0.56 / 0.37 | 0.60 / 0.33 | 0.2 s |
| `with_multi_query` | 0.90 / 0.54 | 0.54 / 0.34 | 0.55 / 0.29 | 5.7 s |
| `multi_query_checked` | 0.92 / 0.63 | 0.55 / 0.39 | 0.57 / 0.31 | 6.1 s |

The scores are provisional: the owner's sample of the keys is still open. No run saw a filing from after the question's date.

**A surprise on the way: the model did not repeat itself.** I had assumed that Gemma gives the same wordings again, because its **temperature** is 0. That setting
means "always take the most likely next word". Yet only 37 of 86 replies were the same as in the run before. So this run changed two things at once: the check, and the wordings.

**How it was separated.** The trace keeps every reply. I played the recorded replies back through both versions, so that only the check differed:

```text
 recorded reply of Gemma ──┬──► version without the check ──► scores ──┐
                           │                                           ├──► only the check differs
                           └──► version with the check ─────► scores ──┘
```

| Replies played back, with the check against without it | Recall@10: won / lost | MRR | Answer in top 10 |
|---|---|---|---|
| The replies of the first run, 86 questions | 4 / 0 | 8 / 1 | 2 / 0 |
| The replies of the second run, 86 questions | 4 / 0 | 8 / 1 | 2 / 0 |

Both sets of replies give the same picture. In the plain comparison of the two runs MRR stood at 14 won and 7 lost: six more wins and six more losses, and all of those
came from other wordings.

**Were the predictions right?**

- Hand-written questions: the direction is right, the size a little smaller. 0.67 was expected and 0.63 came. Of the 5 questions that had lost a section 3 got it back. It stays below `today`, as expected.
- Generated questions: right, no visible change (one question won).
- "Gemma should give the same wordings": **wrong**, see above.

**Decision.** If wordings by a model are ever used, then only with this check. `multi_query_checked` does not become part of the default: against `today` it puts the answer
into the top 10 less often (1 won, 4 lost), and it costs 6 seconds. The same check should guard the imagined answer (HyDE), which added a year for 6 of 60 generated questions.

> **Good practice.** *Temperature 0 is not a promise.* On a GPU that serves several requests at once, tiny rounding differences can tip the choice between two words, and from there the
> whole reply goes another way. So keep every reply of the model. Then a change behind the model can be tested on the same replies.
>
> In an interview: "Two runs at temperature 0 gave different wordings for more than half of the questions. I replayed the recorded replies, so that only my change differed."

**Check yourself.** Why does the check look at years and not at months or quarters?

<details><summary>Answer</summary>

Because the model often says the same period in another way: "Q1 2024" for "the first quarter of 2024", or "as of March 31, 2025" for the end of a quarter. A stricter rule would
throw away good wordings. A year that is not in the question is almost always a mistake.

</details>

---

## Card 4. How large should a piece of text be?

**What was asked.** The filings are cut into pieces of about 800 tokens (a token is roughly three quarters of a word). On 23 December pieces of 400
tokens ranked the right section higher on the hand-written questions: 11 won and 2 lost. Among several comparisons one can win by
luck. Does it win again on questions it has not seen?

```text
 one page of a filing, cut in three ways

 about 800 tokens   [            piece 1            ][            piece 2            ]
 400 tokens         [   piece 1   ][   piece 2   ][   piece 3   ][   piece 4   ]
 200 tokens         [  1  ][  2  ][  3  ][  4  ][  5  ][  6  ][  7  ][  8  ]
                       ▲
                       └── "search small, read large": this small piece is found,
                           and the passage of about 1,000 tokens around it is handed on
```

**The trade-off.** One vector stands for a whole piece. A large piece mixes several topics, so its vector is a blur of all of them. A small piece
has a sharp vector and little text around the answer.

**Prediction** (written on 28 December 2026, before the runs. The result of 23 December on the hand-written questions was known)

| Configuration | Pieces | I expect on the 60 generated questions | Because |
|---|---|---|---|
| `small_chunks` | 400 tokens | MRR rises from 0.56 to about 0.60. Answer in top 10 stays near 0.60 | Sharper vectors, but ten pieces now hold half as much text |
| `child_chunks` | 200 tokens | MRR about as `today`. Answer in top 10 falls to about 0.45 | Ten pieces hold a quarter of the text, and many pieces lose the context that says what they are about |
| `parent_child` | search 200, read about 1,000 | Search scores exactly as `child_chunks`. Answer among the passages for the writer comes back to about 0.58 | The step acts after the search |

On the hand-written questions I expect the gain of `small_chunks` in MRR again, with fewer wins than 11, because eight answer keys have been
repaired since.

**What would prove me wrong.** `small_chunks` wins nothing on the generated questions. Then the result of 23 December was luck or belonged to those 26 questions.

**How it was measured**

- What changes: the size of the pieces. `child_chunks` is the step in between, so that `parent_child` changes one thing only.
- Compared with: `today`, and `parent_child` with `child_chunks`.
- Questions: `generated_tuning` (60) and `golden_text` (26). One question set fits every size, because a key is a quote and not the number of a piece.
- Command: `make eval SET=<set> CONFIG="small_chunks child_chunks parent_child"`

**What came out.** (runs `20261228T140210.957099Z-11df` and `20261228T140314.707784Z-7712`) **The win of the 400-token pieces did not repeat.** On the 60 questions that it had not seen, `small_chunks` is level with
`today`. The result of 23 December is withdrawn.

In each cell the first figure is for the 60 generated questions and the second for the 26 hand-written ones.

| Configuration | Recall@10: 60 / 26 questions | MRR | Answer in top 10 | Answer among the passages for the writer | Text for the writer |
|---|---|---|---|---|---|
| `today` (800) | 0.85 / 0.69 | 0.56 / 0.37 | 0.60 / 0.33 | 0.58 / 0.33 | about 5,400 tokens |
| `small_chunks` (400) | 0.88 / 0.71 | 0.55 / 0.41 | 0.60 / 0.38 | 0.55 / 0.38 | about 2,850 tokens |
| `child_chunks` (200) | 0.88 / 0.63 | 0.56 / 0.34 | 0.50 / 0.23 | 0.48 / 0.21 | about 1,400 tokens |
| `parent_child` (200, reads 1,000) | 0.88 / 0.63 | 0.56 / 0.34 | 0.50 / 0.23 | 0.62 / 0.37 | about 5,650 tokens |

Won and lost with both sets counted together:

| Comparison | MRR | Answer in top 10 | Answer among the passages for the writer |
|---|---|---|---|
| `small_chunks` against `today` | 34 / 24, chance by luck 0.24 | 9 / 7 | 10 / 10 |
| `child_chunks` against `today` | 29 / 25 | 6 / 15, chance by luck 0.08 | 6 / 15, chance by luck 0.08 |
| `parent_child` against `child_chunks` | the same search | the same search | **12 / 0**, chance by luck below 0.01 |
| `parent_child` against `today` | 29 / 25 | 6 / 15 | 12 / 9 |

The scores are provisional: the owner's sample of the keys is still open. No run saw a filing from after the question's date. Every search took 0.2 to 0.3 seconds.

**Three things that the results show**

**1. A win on few questions can vanish.** On the hand-written questions `small_chunks` still leads in MRR, with 11 won and 4 lost (on 23 December it was 11 and 2; answer keys have been repaired since). On the new
questions it is 23 won and 20 lost. That is what luck looks like: strong on the questions where it was found, gone elsewhere.

**2. Half the text, the same answers.** With pieces of 400 tokens the writer gets half as much text, and the answer is in it as often as before. The answers are therefore packed more densely.
What happens if the writer gets 16 small pieces instead of 8, as much text as today? That is the next question to ask.

**3. "Search small, read large" does its job.** With 200 tokens alone the answer reaches the writer less often. Handing on the larger passage around each piece repairs that completely:
12 questions won and none lost. It is the only change on this card that is clearly more than luck. Against `today` it is still only level.

**Were the predictions right?**

- `small_chunks` on the generated questions: **wrong** for MRR. I expected 0.60 and it stayed at 0.55. Right for the answer in the top 10 (0.60).
- `child_chunks`: right. MRR as `today`, and the answer in the top 10 fell, to 0.50 instead of the expected 0.45.
- `parent_child`: right. The search scores are those of `child_chunks`, and the answers for the writer came back, to 0.62 instead of the expected 0.58.
- Hand-written questions: the gain is still there, but with 11 wins and 4 losses, which can be luck (0.12).

**Decision.** The pieces stay at about 800 tokens. `small_chunks` is worth a second look, because it packs the answers more densely. The website and the README said that smaller chunks pass the
test for luck; both now show the new rows.

> **Good practice.** *Repeat a win on new questions before you believe it.* Whoever tries ten changes on the same 26 questions will find one that "wins". A second set of questions, which played no part in the
> choice, tells a real gain from a lucky one. This is called **replication**, and it is why part of our questions is still locked away.
>
> In an interview: "Smaller chunks won 11 to 2 on my first set. On 60 new questions it was 23 to 20. I withdrew the claim. That is what the second set was for."

> **Good practice.** *Compare at the same amount of text.* Eight pieces of 400 tokens hold half as much as eight pieces of 800. Whoever compares only the number of pieces compares two things at once: the size of
> the pieces and the amount of text the writer reads.
>
> In an interview: "I report how many tokens reach the writer beside every score. The same score with half the text is a gain in cost and speed."

**Check yourself.** Why do `child_chunks` and `parent_child` have exactly the same MRR?

<details><summary>Answer</summary>

Because both search with the same small pieces. `parent_child` swaps the piece for the larger passage only afterwards, and MRR is taken from the search.

</details>
