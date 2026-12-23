# LLD · Answering: entry function, router, writing, checking

This low-level design (LLD) covers how a question becomes an answer: the entry function `ask()`, the
router that picks a lane (one complete way to an answer), and the last two stages of the text lane,
generate and check. The other parts have their own files: [retrieval](retrieval.md),
[numbers](numbers_engine.md), [agent](agent_lane.md), [graph](graph_example.md).

Code: `backend/src/us_rag/query/`.

```text
 question, as_of ─1─► ask() ─2─► router ─3─┬─► numbers lane ─┐
                                           ├─► text lane ────┤
                                           ├─► agent lane ───┼─4─► AskResult + trace
                                           ├─► graph lane ───┤
                                           └─► refuse, ask ──┘
```

Arrows: 1 the request; 2 the question; 3 a lane, the companies and a reason; 4 a `LaneResult`, the same
shape from every lane.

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

- `as_of` is required and must be a date (`TypeError` otherwise). An empty question is a
  `ValueError`.
- The trace is written also when the question ends in an error.
- `strict=True` is for evaluation: a missing model raises `NotReadyError` at the start, and no
  failure is replaced by a lesser answer.
- `search_only` runs the router for the companies and then stages 1 to 4, whatever lane the question
  belongs to. Search can so be scored without an LLM (large language model).

**Reasons**

| `reason` | When |
|---|---|
| none | A complete answer |
| `no_llm` | The answer is the best passages. Also given for the configuration `passages_only`, even if an LLM exists |
| `no_passages` | Nothing was found for that date |
| `not_in_sources` | The LLM said that the passages do not contain the answer |
| `check_failed: number, citation, …` | Two drafts failed the check |
| `needs_calculation` | Growth or a difference was asked, and the agent is off |
| `agent_unavailable; …` | An agent question was answered by the text lane; its own reason may follow |
| `step_budget`, `agent_question` | The agent ran out of steps; the agent asks the user |
| `no_links` | The graph has no such relationship |
| other text | From the router or the numbers lane |

**What `ask()` does with the router's choice**

```text
 graph, and the graph is on ───► graph lane
 unanswerable, or graph off ───► refused
 clarify ──────────────────────► the reason, as a question to the user
 metric ───────────────────────► numbers lane ── needs a calculation? ──► agent, if available
 agent, and it is available ───► agent lane ── its LLM fails? ──► text lane
 agent, not available ─────────► text lane, reason agent_unavailable
 narrative, hybrid ────────────► text lane
```

The agent is **available** when three things are true: the configuration has `agent: on`, the
setting `AGENT_ENABLED` is true, and there is an LLM. A question is handed over at most once.

`hybrid` is the router's word for "unclear". With the agent off it runs the text lane only.

## 2. The router (`router.py`)

```python
classify(question, tickers, *, multi_step=False, links=False) -> RouteDecision(route, confidence,
                                                                               tickers, reason)
VERSIONS = {"rules": rules, "model": model}      # each: (ctx) -> RouteDecision
```

**Companies first.** `scan_entities` finds names in any spelling of upper and lower case, but tickers
only in capitals, so that "de" and "cat" are not Deere and Caterpillar.

**Rules, first match wins**

| # | Matches | Route |
|---|---|---|
| 1 | CUSIP; price targets, analysts, share prices; earnings calls; a metric "in Germany" or another country | `unanswerable` |
| 2 | Graph on, and the question asks who supplies, buys from or competes with a named company | `graph` |
| 3 | A company we do not cover. Together with one we do cover: `clarify` | `unanswerable` |
| 4 | Agent on, and several steps: why, growth, difference, or several companies compared in words | `agent` |
| 5 | Risk, disclose, describe, strategy, outlook and similar words | `narrative` |
| 6 | Relationship words | `graph` |
| 7 | "Q3 2024" without "fiscal"; two companies and a quarter; "in 2024"; gross margin of JPMorgan; a metric without a period | `clarify` |
| 8 | A segment word, or a metric of one product ("iPhone revenue") or with an unknown qualifier ("adjusted") | `narrative` |
| 9 | "As of", "announced" | `narrative` (press releases) |
| 10 | A metric and a company | `metric` |
| 11 | Anything else | `hybrid`, or `agent` when it is on |

- **`segment_qualifier`** (in `numbers.py`) finds the product word. It looks before the metric
  ("iPhone revenue"), after it ("revenue from iPhone") and at the subject ("iPhone's share of
  revenue"). A word that is in none of its lists counts as a product, because a wrong lane costs less
  than a wrong number.
- **`segment_named`** is a wider test used for the agent; see [agent_lane.md](agent_lane.md).
- **Version `model`** lets an LLM name the lane, as JSON. Companies still come from code. An unusable
  reply is a `ModelBadReply`, and the rules take over. With the agent off, a reply `agent` becomes
  `hybrid`. Reasons that a user sees are fixed sentences, because the model's own words could contain
  a figure.

With the agent and the graph off, the 60 test questions keep the lanes they had in M0, the first
working version. Gate 5 checks this.

## 3. Writing (`stages/generate.py`)

`(ctx, passages, feedback) -> Draft`

| Version | Does |
|---|---|
| `written` | The LLM answers from the passages and marks each claim with a label, `[p2]` |
| `passages` | Shows the best three passages. No LLM, nothing to check |

- **Labels, not filing IDs.** A model copies `[p2]` more reliably than twenty characters. Code puts
  in the real source after the check.
- **"Not in the sources".** If the passages do not contain the answer, the LLM must reply
  `NOT_IN_SOURCES`, and the lane abstains.
- **Passages are data.** They stand in a marked block, and any text that imitates the mark is
  removed, so a filing cannot close its own block and give orders.
- An empty reply is a `ModelBadReply`.

## 4. Checking (`stages/check.py`)

`(ctx, draft, passages) -> CheckResult(ok, failures, numbers_checked, numbers_excused)`

A failure has a kind: `citation`, `number`, `groundedness` or `cut_off`. All reasons go back to the
LLM for one more try. A second failure means `abstained`.

**`standard`: checked by code**

| Checked | Rule |
|---|---|
| Complete | A reply that stopped at the length limit fails (`cut_off`) |
| Citations | At least one. Every label is a supplied passage. Square brackets hold nothing else |
| Numbers | Each stands in a passage **that the answer cites** |
| Scale | "Million" must be stated by that passage, beside the number or in the note of its table |

Examples, for a cited table that says "(in millions)" and contains `416,161`:

| In the answer | Result |
|---|---|
| `416,161` | Pass |
| `$416,161 million` | Pass, because of the table's note. Without the note: fail |
| `$416,161 billion` | Fail: the table says millions |
| `$416.2 billion` | Fail: the LLM rounded, and that is arithmetic |

**What is not a claimed number:** labels such as Item 7, Note 5, 10-K, Q3 and real list numbering. A
year from the question or the as-of date is excused; another year must stand in some supplied passage.
An amount repeated from the question is **not** excused: "yes, it was $500 billion" is a claim.
Digits joined to letters, such as H100, must match letter for letter.

**`with_groundedness`** runs only after `standard` passes. An LLM lists each claim and the passage that
supports it. An unsupported claim fails the draft. It can only make the result stricter.

**What the code check cannot see**

- a sign or direction: "rose" instead of "fell";
- numbers written as words: "two";
- what a figure refers to: the right number for the wrong thing.

**How strict is it?** An engineer's measurement on our own chunks (commit `1e3cd41`): sentences
copied from their own chunk were never rejected (0 of 5,025). A wrong scale was accepted in 0.5% of
cases. A true scale was rejected in 27.8%, because many chunks do not contain their table's note.
The bare figure still passes. Carrying the note into each chunk would help; it is not built.

`numbers_in_text.py` is the one reader of numbers, shared with the agent:

```python
extract_numbers(text) -> list[NumberMention]
text_mismatch(mention, source) -> str | None      # strict: same digits, stated scale
matches_value(mention, value, unit) -> bool       # for exact results: ordinary rounding allowed
```

## 5. When something fails

| Failure | Normal use | Strict |
|---|---|---|
| LLM fails while writing | Passages, `no_llm` | Error |
| LLM fails in the groundedness check | The code check alone, noted in the trace | Error |
| Model router fails | Rules, noted | Error |
| Agent's LLM fails | Text lane, `agent_unavailable` | Error |

## 6. The older entry point

`answer()` in `generate.py` is M0's entry point. Gate 5 uses it. It shares the router and the numbers
lane with `ask()`, so a fix there helps both. Its text part is the old one: if a caller passes
`gemini_generate`, passages are cut at 1,500 characters and **the numbers in the reply are not
checked**. The API, the MCP server and the evaluation never use it.

`verify.py` checks a result of the numbers lane once more before it is shown: right type, value equal
to the source, and a recorded calculation for a computed value.

## 7. The closing statement

Every `answered` text ends with: "This is sourced information for decision support, not investment
advice."

## 8. Tests that pin this

| File | Pins |
|---|---|
| `test_ask.py`, `test_pipeline.py` | Dispatch, reasons, strict mode, traces on errors |
| `test_router.py`, `test_multi_step_router.py`, `test_graph_routes.py` | The rules, the agent route, the graph route |
| `test_segment_questions.py` | Product questions never reach the numbers lane |
| `test_numbers_in_text.py` | Reading and comparing numbers |
| `test_generate_check.py` | Writing, both checks |
| `test_end_to_end.py` | Eight kinds of question through `ask()` and the API |
