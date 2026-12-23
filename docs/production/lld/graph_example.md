# LLD · Graph example

This is a small example of GraphRAG: answering from stored relationships between companies instead of
from text passages. It can answer "Which competitors do Caterpillar and Deere both name?", where two
filings must be combined. It is an example to learn from, not a complete map, and it is off by default
(configuration `with_graph`).

Code: `backend/src/us_rag/graph/` · tables `graph_nodes`, `graph_links`
([data_model.md](data_model.md)).

## 1. The two halves

```text
 BUILD, by hand          filings ─1─► LLM ─2─► checks in code ─3─► graph tables
                                                                       │ 4
 ANSWER, no LLM          question ─5─► companies + relation ───────────┴─6─► names + quotes
```

Arrows: 1 passages that talk about suppliers, customers or competitors; 2 proposed links, each with a quote;
3 links that passed; 4 links public on the as-of date; 5 the question; 6 the answer. LLM means large
language model.

## 2. Building (`extract.py`)

```python
run_extraction(...) -> ExtractionReport
extract_links(conn, llm, tickers, *, max_calls=12, log=None) -> int
```

The LLM reads passages from Item 1 and Item 1A (business and risk factors) that contain words such as
"competitor". It proposes links: name, relation, quote. **Code decides what is stored.** A link is
refused when:

| Reason | Check |
|---|---|
| `bad_form`, `unknown_relation` | Not in the requested form |
| `quote_not_in_passage` | The quote does not stand in the passage word for word |
| `quote_has_figures` | Figures belong to the numbers lane, not here |
| `not_a_name` | "our customers" is not a company |
| `name_not_in_quote` | The quote does not name the company |
| `names_the_filer` | A company cannot be its own competitor |

A link always reads "*name* is a supplier, customer or competitor **of the company that filed**",
because a filing speaks about its own company. Names are matched after removing endings such as "Inc.",
capital letters and punctuation; nothing is guessed. Each passage and each refusal is logged in
`traces/graph_extraction.jsonl`, and a passage already read is skipped.

**Loaded today** (24 December 2026, model `gemini-2.5-flash-lite`): 117 names and 139 links, 125 of
them competitors from 7 filings and 14 suppliers from 2 filings.

| Filed by | Links |
|---|---|
| Caterpillar | 50 |
| Microsoft | 31 |
| NVIDIA | 30 |
| Deere | 21 |
| Costco | 6 |
| Walmart | 1 |

## 3. Answering (`answer.py`)

`run_graph(ctx) -> LaneResult`. No LLM is involved.

| Shape | Example |
|---|---|
| Of one company | "Who competes with NVIDIA?" |
| Who names it | "Which companies name Walmart as a competitor?" |
| Shared, two steps | "Which competitors do Caterpillar and Deere both name?" |
| Between two | "What is the relationship between NVIDIA and TSMC?" |

- Only links public on the as-of date count. If several filings say the same, the newest is quoted.
- Relations are read from both ends: if A supplies B, then B is a customer of A.
- A company outside our ten is written as a quote in the answer spells it.
- The answer lists the names and then the sentence from each filing, with its citation.
- Questions about size ("how much revenue comes from …") are declined: the graph holds no figures.
- Nothing found: `abstained`, reason `no_links`. That means "no filing read so far says so", not "there
  is no such relationship". Companies often do not name their suppliers or customers.

**A known mismatch.** The evaluation's four relationship questions (F29 to F32) expect a refusal,
because they were written before the graph existed. The graph lane returns `abstained` with `no_links`
for them. They ask for things that the filings do not state by name.

**A set of its own.** `relationships` holds four questions that the stored links can answer: NVIDIA's
suppliers, NVIDIA's competitors, Costco's named competitors, and who names Costco. The score is the share of
expected companies that the answer names. The keys are drafts, taken from the same links, so the set cannot
show what the extraction missed. First result (provisional):
`with_graph` chose the right lane 4 of 4 times and named all expected companies without a model; `today`, where
Gemini wrote from passages, named half.

## 4. Limits

- Six of the ten companies have links, and only from the passages read.
- A person has not reviewed the links. The checks prove that the quote exists and contains the name, not
  that the LLM chose the right relation.
- Two spellings of one company that differ by more than an ending stay two names.

## 5. Tests that pin this

`test_graph.py` (each refusal, each question shape, as-of dates) and `test_graph_routes.py` (when the
router chooses the graph).
