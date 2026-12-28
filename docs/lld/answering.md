# LLD · Answering: entry function, router, writing, checking

This low-level design (LLD) covers how a question becomes an answer: the entry function `ask()`, the
router that picks a lane (one complete way to an answer), and the last two stages of the text lane,
generate and check. The other parts have their own chapters: [Retrieval](retrieval.md),
[Numbers engine](numbers_engine.md), [Agent lane](agent_lane.md), [Graph example](graph_example.md).

| File in `backend/src/us_rag/query/` | Holds |
|---|---|
| `ask.py`, `types.py` | The entry function and its result |
| `router.py` | The choice of a lane |
| `stages/generate.py` | Writing |
| `stages/check.py`, `numbers_in_text.py` | Checking; reading and comparing numbers |
| `stages/pipeline.py` | Runs all six stages of the text lane, with the one retry |
| `generate.py` | The older entry point `answer()` |

```text
 question, as_of ─1─► ask() ─2─► router ─3─┬─► numbers lane ─┐
                                           ├─► text lane ────┤
                                           ├─► agent lane ───┼─4─► AskResult + trace
                                           ├─► graph lane ───┤
                                           └─► refuse, ask ──┘
```

Arrows: 1 the request; 2 the question; 3 a lane, the companies and a reason; 4 a `LaneResult`, the same
shape from every lane. An LLM, below, is a large language model.

---

## 1. The entry function (`ask.py`)

```python
ask(conn, question, *, as_of, configuration=None, settings=None, models=None,
    strict=False, writer=None, stages=None) -> AskResult

search_only(...the same arguments...) -> SearchResult(retrieved, decision, trace)

missing_models(configuration, settings, models, *, search_only=False) -> list[str]
```

| `AskResult` | Meaning |
|---|---|
| `status` | `answered`, `abstained` (tried, not supported), `refused` (out of scope), `clarify` (a detail is missing) |
| `route` | The lane that produced the answer |
| `text`, `citations` | The answer and its sources, `[accession · section]` or `[accession · period · as-of date]`. An accession is the SEC's ID of a filing |
| `reason` | Why there is no complete answer |
| `numbers` | The exact values behind it |
| `trace` | The full record |

**Rules**

- `as_of` is required and must be a date (`TypeError` otherwise). An empty question is a `ValueError`.
- The trace is written also when the question ends in an error.
- `strict=True` is for evaluation: a missing model raises `NotReadyError` at the start, and no failure is
  replaced by a lesser answer.
- `search_only` runs the router for the companies and then stages 1 to 4, whatever lane the question
  belongs to. Search can so be scored without an LLM.

**Reasons**

| `reason` | When |
|---|---|
| none | A complete answer |
| `no_llm` | The LLM is missing or failed; the answer is the best passages |
| `passages_only` | The configuration asks for passages, so no LLM was wanted |
| `no_passages` | Nothing was found for that date |
| `not_in_sources` | The LLM said that the passages do not contain the answer |
| `check_failed: number, citation, …` | Two drafts failed the check |
| `groundedness_not_checked` | The LLM check was asked for but could not run. The answer passed the code check only |
| `needs_calculation`, `not_a_company_total`, `unresolved_period`, `restated_totals`, … | From the numbers lane; [the full list](numbers_engine.md#7-reasons-for-declining) |
| `agent_unavailable; …` | An agent question was answered by the text lane; its own reason may follow, for example `agent_unavailable; passages_only` |
| `step_budget`, `agent_question` | The agent ran out of steps; the agent asks the user |
| `no_links` | The graph has no such relationship |
| other text | A sentence from the router, such as "Netflix is not one of the 10 companies covered" |

**What `ask()` does with the router's choice**

```text
 graph, and the graph is on ───► graph lane
 unanswerable, or graph off ───► refused
 clarify ──────────────────────► the reason, as a question to the user
 metric ───────────────────────► numbers lane ── needs a calculation? ──► agent, if on
 agent, and it is available ───► agent lane ── its LLM fails? ──► text lane
 agent, not available ─────────► text lane, reason agent_unavailable
 narrative, hybrid ────────────► text lane
```

The agent is **available** when three things are true: the configuration has `agent: on`, the setting
`AGENT_ENABLED` is true, and there is an LLM. A question is handed over at most once.

`hybrid` is the router's word for "unclear". With the agent off it runs the text lane only.

## 2. The router (`router.py`)

```python
classify(question, tickers, *, multi_step=False, links=False)
    -> RouteDecision(route, confidence, tickers, reason)
VERSIONS = {"rules": rules, "model": model}      # each: (ctx) -> RouteDecision
```

**Companies first.** `scan_entities` finds names in any spelling of upper and lower case, but tickers only
in capitals, so that "de" and "cat" are not Deere and Caterpillar.

**Rules, first match wins**

| # | Matches | Route |
|---|---|---|
| 1 | CUSIP; price targets, analysts, share prices; earnings calls; a metric "in Germany" or another country | `unanswerable` |
| 2 | Graph on, and the question asks who supplies, buys from or competes with a named company | `graph` |
| 3 | A well-known company we do not cover. Together with one we do cover: `clarify` | `unanswerable` |
| 4 | An unknown name standing where a company would stand, beside a metric | `clarify` |
| 5 | Agent on, and several steps: why, growth, difference; a figure compared across periods or companies; several companies compared in words | `agent` |
| 6 | Risk, disclose, describe, strategy, outlook and similar words | `narrative` |
| 7 | Relationship words | `graph` |
| 8 | "Q3 2024" without "fiscal"; two companies and a quarter; "in 2024"; gross margin of JPMorgan; a metric without a period | `clarify` |
| 9 | A segment word | `narrative` |
| 10 | "As of", "announced" | `narrative` (press releases) |
| 11 | A metric with a word that changes what is measured: "iPhone revenue", "adjusted", "excluding", "guidance" | `narrative` |
| 12 | A metric and a company | `metric` |
| 13 | Anything else | `hybrid`, or `agent` when it is on |

- **"How did X compare …"** is about figures if it names a metric we hold, with two periods or two
  companies, and nothing else is left over. With the agent on it goes there (rule 5). With the agent off it
  goes to the numbers lane, which gives both figures and no difference. "Compare Apple's and Microsoft's
  revenue for fiscal 2025" asks only for the figures and stays with the numbers lane in both cases.
- **Rules 4 and 11 use the reading of the numbers lane** (`read_question`): every word of the question must
  be accounted for. A word on no list counts as one that changes the figure, because a wrong lane costs
  less than a wrong number. The reason then says "a figure other than the company's reported total (…)"
  with the words that caused it. More in
  [Numbers engine, "Reading the question"](numbers_engine.md#3-reading-the-question).
- **`segment_named`** is a wider test used for the agent
  ([Agent lane, "Questions about one product or segment"](agent_lane.md#4-questions-about-one-product-or-segment)).
- **Version `model`** lets an LLM name the lane, as JSON. Companies still come from code. An unusable reply
  is a `ModelBadReply`, and the rules take over. A reply `metric` still has to pass the tests of rules 4
  and 11. With the agent off, a reply `agent` becomes `hybrid`. Reasons that a user sees are fixed
  sentences, because the model's own words could contain a figure.

With the agent and the graph off, the 60 test questions keep the lanes they had in M0, the first working
version. Gate 5, a script that proves M0 still works, checks this.

## 3. Writing (`stages/generate.py`)

`(ctx, passages, feedback) -> Draft`

| Version | Does |
|---|---|
| `written` | The LLM answers from the passages and marks each claim with a label, `[p2]` |
| `passages` | Shows the best three passages. No LLM, nothing to check |

- **Labels, not filing IDs.** A model copies `[p2]` more reliably than twenty characters. Code puts in the
  real source after the check.
- **"Not in the sources".** If the passages do not contain the answer, the LLM must reply
  `NOT_IN_SOURCES`, and the lane abstains.
- **Passages are data.** They stand in a marked block, and any text that imitates the mark is removed, so a
  filing cannot close its own block and give orders.
- An empty reply is a `ModelBadReply`.

## 4. Checking (`stages/check.py`)

`(ctx, draft, passages) -> CheckResult(ok, failures, numbers_checked, numbers_excused)`

```text
 draft ─1─► standard (code) ─2─► with_groundedness (LLM, if chosen) ─3─► answer
                │ 4                         │ 4
                └───────────┬───────────────┘
                            ▼
             reasons back to the writer, once; then abstain
```

Arrows: 1 text with labels; 2 only a draft that passed; 3 labels replaced by sources; 4 a list of failures,
each of the kind `citation`, `number`, `groundedness` or `cut_off`.

**`standard`: checked by code**

| Checked | Rule |
|---|---|
| Complete | A reply that stopped at the length limit fails (`cut_off`) |
| Citations | At least one. Every label is a supplied passage. Square brackets hold nothing else |
| Numbers | Each stands in a passage **that the answer cites** |
| Numbers in words | A quantity is converted and checked like digits: "five billion", "twenty percent" |
| Unusual numerals | "¾" is read as 0.75. What cannot be read must stand letter for letter in a cited passage |
| Currency | EUR, GBP, JPY, CNY and RMB are not read as dollars |
| Scale | "Million" must be stated by the filing for that figure (next heading) |

Examples, for a cited table that contains `416,161` and whose note says "(in millions)":

| In the answer | Result |
|---|---|
| `416,161` | Pass |
| `$416,161 million` | Pass, because of the note |
| `$416,161 billion` | Fail: the table says millions |
| `$416.2 billion` | Fail: the LLM rounded, and that is arithmetic |

### Where the scale of a figure may be stated

Filings write "(in millions)" once above a table, and cutting the text can separate the two. So the check
looks in this order:

1. **In the cited passage**: beside the number, or in the note of its table. A note that says something
   else decides against the figure at once.
2. **Above the passage**, if the passage has the digits and states no scale. The check reads the earlier
   text of the **same section of the same filing**, as it was known on the as-of date, and accepts one of
   two things:
   - the note of the **same table**. The search goes upwards and stops at a sentence, an introduction or a
     second row of periods, because beyond it the table is another one;
   - a statement about the **whole section**, such as "All amounts are presented in millions of dollars".
     It counts for money only.

Rows that count things (employees, stores, shares), amounts per share, cents, and amounts of a million or
more are never given a scale from above. If the draft itself writes "in millions" above its own figures,
that too must be stated by a cited passage or above it.

The class `NotesAbove` does this second step, for this check and for the
[agent's](agent_lane.md#5-the-final-check).

### What is not a claimed number

Labels such as Item 7, Note 5, 10-K, Q3 and real list numbering. A year from the question or the as-of date
is excused; another year must stand in some supplied passage. An amount repeated from the question is
**not** excused: "yes, it was $500 billion" is a claim. Digits joined to letters, such as H100, must match
letter for letter.

A number **word** is a quantity when it comes with a scale from "hundred" upwards, a percent sign or word,
dollars, cents or a currency sign, or is thirteen or more. "One of the largest" and "three segments" are
ordinary prose and are left alone.

### The second version, `with_groundedness`

It runs only after `standard` passes. An LLM lists each claim and the passage that supports it. An
unsupported claim fails the draft. It can only make the result stricter. It has not been measured, because
no LLM was available.

### What the code check cannot see

- what a figure refers to: the right number for the wrong thing;
- which of the cited passages a figure comes from;
- direction: "rose" instead of "fell", and the sign;
- small number words without a unit: "two";
- "doubled", "a third of", and a count that looks like a year;
- a percentage in a table of money: a cell of 40 percent under the note "(in millions)" can pass as
  "$40 million".

So these three sentences pass, if the cited passage contains the number:

| Sentence | What is wrong |
|---|---|
| "Net income was 416,161 million" | That figure is revenue |
| "Revenue fell to 416,161 million" | It rose |
| "Apple hired 2025 engineers" | 2025 is a year |

**The check proves that a number is in a cited passage, not what it means.** The answer to this is
`with_groundedness`. The agent's own check is stricter: it also compares company, period, metric and
direction.

### How strict is it?

Measurements by engineers on our own chunks:

| Measured | Result | Commit |
|---|---|---|
| Sentences with digits, each against the chunk it was copied from | 3 of 24,093 rejected, all because of cut-off list numbering | `c8ed0ef` |
| Sentences with number words, same test | 0 of 240 rejected | `c8ed0ef` |
| True statements of the form "$X million", set `standard` | 2.8% rejected; 27.8% before the text above a passage was read | `ddcb33d` |
| The same, set `small` | 2.9% rejected; 52.1% before | `ddcb33d` |
| A wrong scale word | Accepted in 0.5% of cases, measured before the text above was read | `1e3cd41` |

The bare figure still passes where the scale is refused.

`numbers_in_text.py` is the one reader of numbers, shared with the agent:

```python
extract_numbers(text) -> list[NumberMention]
text_mismatch(mention, source) -> str | None      # strict: same digits, stated scale
scale_stated_above(mention, source, above) -> bool
matches_value(mention, value, unit) -> bool       # exact results: correct rounding allowed
```

## 5. When something fails

| Failure | Normal use | Strict |
|---|---|---|
| LLM fails while writing | Passages, `no_llm` | Error |
| LLM fails in the groundedness check | The code check alone, reason `groundedness_not_checked` | Error |
| Model router fails | Rules, noted in the trace | Error |
| Agent's LLM fails | Text lane, `agent_unavailable` | Error |
| Embedder fails | `ModelError` to the caller; number questions still work | Same |

## 6. The older entry point

`answer()` in `generate.py` is M0's entry point. Gate 5 uses it; the API, the MCP server and the evaluation
never do. It shares the router and the numbers lane with `ask()`, so a fix there helps both. It has no
configurations and writes no trace.

Its text part searches the old way and takes six passages. What happens then depends on the caller:

| The caller | Result |
|---|---|
| passes no LLM function (the default) | A list of the sections where the answer stands |
| passes one, such as `gemini_generate` | The LLM writes from the first 1,500 characters of each passage. **The reply goes through the same check, `standard`.** There is no second try: a number or citation without support gives `abstained` with `check_failed: …` |

## 7. The closing statement

Every `answered` text ends with: "This is sourced information for decision support, not investment
advice."

## 8. Tests that pin this

| File | Pins |
|---|---|
| `test_ask.py`, `test_pipeline.py` | Dispatch, reasons, strict mode, traces on errors |
| `test_router.py`, `test_multi_step_router.py`, `test_graph_routes.py` | The rules, the agent route, the graph route |
| `test_segment_questions.py` | Product questions never reach the numbers lane |
| `test_numbers_in_text.py` | Reading and comparing numbers, scale notes |
| `test_generate_check.py` | Writing, both checks, the text above a passage |
| `test_generate.py` | The older `answer()`, checked replies included |
| `test_end_to_end.py` | Eight kinds of question through `ask()` and the API |

## 9. Known limits

- The router reads patterns of words. An unusual wording can reach the wrong lane; a wrong lane costs an
  answer, not a wrong number.
- Nobody has judged the quality of written answers yet. Gemini wrote four for the results table, and all
  four passed the check.
- The check's blind spots are listed under "What the code check cannot see".
