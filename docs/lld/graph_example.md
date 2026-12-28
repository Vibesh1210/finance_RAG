# LLD · Graph example

This is a small example of GraphRAG: answering from stored relationships between companies instead of from
text passages. It can answer "Which competitors do Caterpillar and Deere both name?", where two filings
must be combined. It is an example to learn from, not a complete map, and it is off by default
(configuration `with_graph`). This low-level design (LLD) describes how the links are made, corrected and
read.

| File in `backend/src/us_rag/graph/` | Does |
|---|---|
| `extract.py` | Reads passages with an LLM (large language model) and stores links |
| `names.py` | Decides when two spellings are one company, and finds names in a text |
| `renormalize.py` | Brings stored links in line with the rules of today, without an LLM |
| `answer.py` | Answers a question from the links, without an LLM |

The tables are `graph_nodes` (companies) and `graph_links` (one statement of one filing);
see [Data model](data_model.md#graph_nodes--graph_links).

## 1. The two halves

```text
 BUILD, by hand     filings ─1─► LLM ─2─► checks in code ─3─► graph tables ◄─4─ renormalize
                                                                  │ 5
                                                                  ▼
 ANSWER, no LLM     question ─6─► companies + relation ───────► links ─7─► names + quotes
```

Arrows: 1 passages that talk about suppliers, customers or competitors; 2 proposed links, each with a
quote; 3 links that passed; 4 the same rules applied again to what is stored; 5 links public on the as-of
date; 6 the question; 7 the answer.

## 2. Building (`extract.py`)

```python
extract_links(conn, llm, tickers, *, max_calls=12, log=None) -> int       # links stored
run_extraction(conn, llm, tickers, *, max_calls=12, log=None, ...) -> ExtractionReport
```

The LLM reads passages from the business and risk sections (Item 1 and Item 1A of the annual report, Part
II Item 1A of the quarterly one) that contain words such as "competitor". It proposes links: name,
relation, quote. **Code decides what is stored.** A link is refused when:

| Reason | Check |
|---|---|
| `bad_form`, `unknown_relation` | Not in the requested form |
| `quote_not_in_passage` | The quote does not stand in the passage word for word |
| `quote_has_figures` | Figures belong to the numbers lane, not here |
| `not_a_name` | "our customers" is not a company |
| `name_not_in_quote` | The quote does not name the company |
| `names_the_filer` | A company cannot be its own competitor |
| `only_an_owner` | The quote names the company only as an owner or partner of another. "CASE (part of CNH Industrial N.V.)" names CASE as a competitor, not CNH |

A link always reads "*name* is a supplier, customer or competitor **of the company that filed**", because a
filing speaks about its own company. Each passage and each refusal is logged in
`traces/graph_extraction.jsonl`, and a passage already read is skipped.

## 3. When are two names one company? (`names.py`)

Names are compared after removing capital letters, punctuation and legal endings such as "Inc.". So
"Kubota Corp." and "Kubota" are one company, and "Kubota Tractor Corporation" is another. **Nothing is
guessed.** Two names that differ by more are one company only if a person wrote them into the list
`SAME_COMPANY`:

| Kept as | Also written |
|---|---|
| Alphabet | Google |
| AMD | Advanced Micro Devices |
| Cisco | Cisco Systems |
| Deere | Deere Construction & Forestry |
| Huawei | Huawei Technologies |
| IBM | International Business Machines |
| Liugong | Guangxi LiuGong Machinery |
| Meta | Meta Platforms, Facebook |
| SDLG | Shandong Lingong Construction Machinery |
| TSMC | Taiwan Semiconductor Manufacturing (Company) |

The rule for the list: only the same company, or its only operating company, never a parent with several.

**Correcting what is stored (`renormalize.py`).** After a change of the rules, this command applies them to
the links in the database. It calls no model.

```bash
uv run --no-sync python -m us_rag.graph.renormalize            # shows what would change
uv run --no-sync python -m us_rag.graph.renormalize --apply    # changes it, all or nothing
```

`make_plan(conn) -> Plan` merges companies that are now one, removes links whose quote names only an owner,
removes a link that the merge made a repeat, and drops companies without a link. The first form uses the
read-only login, so it cannot change anything. A second run after `--apply` finds nothing to do.

It was applied on 24 December 2026: 10 links removed, 5 names merged.

**Loaded today** (extracted with `gemini-2.5-flash-lite`): 129 links between 106 companies, from 7 filings.
115 are competitors and 14 are suppliers.

| Filed by | Links |
|---|---|
| Caterpillar | 41 |
| Microsoft | 30 |
| NVIDIA | 30 (16 competitors, 14 suppliers) |
| Deere | 21 |
| Costco | 6 |
| Walmart | 1 |

## 4. Answering (`answer.py`)

`run_graph(ctx) -> LaneResult`. No LLM is involved.

| Shape | Example |
|---|---|
| Of one company | "Who competes with NVIDIA?" |
| Who names it | "Which companies name Walmart as a competitor?" |
| Shared, two steps | "Which competitors do Caterpillar and Deere both name?" |
| Between two | "What is the relationship between NVIDIA and TSMC?" |

Step by step: find the companies and the relation in the question; read the links that were public on the
as-of date; follow them; write the names, and below them the sentence from each filing with its citation.

- If several filings say the same, the newest is quoted.
- Relations are read from both ends: if A supplies B, then B is a customer of A.
- A company outside our ten is shown as a visible quote spells it. If the quote uses another name, the
  answer says so: "Alphabet Inc. (there: Google)".
- A question may use any name of the list above.

## 5. How it fails

| What happens | What the user sees |
|---|---|
| No link fits | `abstained`, reason `no_links`. It means "no filing read so far says so", not "there is no such relationship" |
| A question about size, "how much revenue comes from …" | Declined with `no_links`: the graph holds no figures |
| The graph is off | The router refuses: relationships are not covered |
| While building, the LLM fails or its quota ends | The run stops and reports it. The same command continues later |

**A known mismatch.** Four questions of the main question set (F29 to F32) expect a refusal, because they
were written before the graph existed. With the graph on, the lane returns `abstained` with `no_links`.
They ask for things that the filings do not state by name.

**A set of its own.** `relationships` holds four questions that the stored links can answer: NVIDIA's
suppliers, NVIDIA's competitors, Costco's named competitors, and who names Costco. The score is the share
of expected companies that the answer names. Result, provisional because the keys have not been checked yet, measured
again after the correction of 24 December 2026:

| Configuration | Right lane | Expected companies named | Typical time |
|---|---|---|---|
| `with_graph`, no model | 4 of 4 | All | 0.03 s |
| `today`, Gemini writing from passages | 0 of 4 | Half | 1.94 s |

The keys are taken from the same links, so the set cannot show what the extraction missed.

## 6. Tests that pin this

`test_graph.py` (each refusal, the names, the correction command, each question shape, as-of dates),
`test_graph_routes.py` (when the router chooses the graph), and gate R1, the script that proves the
promises of this build step.

## 7. Known limits

- Six of the ten companies have links, and only from the passages read: 11 passages of 7 filings.
- A person has not reviewed the links. The checks prove that the quote exists and contains the name, not
  that the LLM chose the right relation.
- Two spellings that nobody put on the list stay two companies. "Walmart's Sam's Club", which Costco names,
  is one of them; whether it belongs to Walmart is for the owner to decide.
