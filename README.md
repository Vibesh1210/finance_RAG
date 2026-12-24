# US Equity Financial RAG

This system answers questions about ten US companies from the reports they file with the SEC, the US
stock-market regulator, for fiscal years 2024 and 2025. Every answer names its source and uses only what
was public on the date you ask about. When the sources do not support an answer, the system declines or
asks back instead of guessing.

**RAG** (retrieval-augmented generation) means: find the relevant source first, then answer from it.
With financial reports the simple version is dangerous, because a wrong number looks exactly like a right
one. So here code looks up and calculates every number, and code checks what a language model writes.

## How a question is answered

```text
             question + "as of" date
                        │
                        ▼
                     ROUTER ───────────────► refuse, or ask for a missing detail
        ┌───────────────┼────────────────┐
        ▼               ▼                ▼
  NUMBERS LANE      TEXT LANE        AGENT LANE (optional)
  exact lookup      1 rewrite        an LLM plans the steps
  in a database     2 search         and calls the other two
  of tagged         3 rerank         lanes as tools; code
  figures; no       4 context        does all calculations
  model             5 generate             │
        │           6 check                │ its own check
        │               │                  │
        └───────────────┼──────────────────┘
                        ▼
        answer + sources + trace (a record of every step)
```

A language model (LLM) is optional. Without one, the numbers lane works in full, the text lane returns
the best passages with their sources, and the agent is off.

## What it demonstrates

| Concept | Here |
|---|---|
| **Hybrid search** | Search by meaning (vectors) and by keywords, merged into one list |
| **Reranking** | A slower model reads the best results again and re-orders them |
| **Query rewriting** | Several wordings of a question, an imagined answer (HyDE), or one search per company |
| **Parent-child chunks** | Search small pieces of text, then hand over the larger passage around each |
| **Checked generation** | Every number and citation in a written answer is compared with its source. A draft that fails twice is thrown away |
| **An agent with tools** | An LLM plans several steps. It may ask for figures and calculations, never invent them |
| **A graph example** | Who supplies or competes with whom, with the sentence from the filing as proof |
| **Evaluation** | Named configurations are compared question by question, with a significance test: could luck alone explain the difference? |

Each technique is one setting in [`configurations.yaml`](configurations.yaml), so it can be switched and
measured by itself.

## Results so far: PROVISIONAL

**The answer keys are drafts that nobody has confirmed against the filings yet. Do not quote these
scores.** They come from [`evaluation_results/report.md`](evaluation_results/report.md), written on 23
and 24 December 2026 (UTC).

**Search, 26 questions about filing text**

| Configuration | What changes | Recall@10 | MRR | Answer in top 10 | Compared with its parent |
|---|---|---|---|---|---|
| `today` | The baseline | 0.67 | 0.40 | 0.37 | – |
| `meaning_only` | No keyword search | 0.63 | 0.32 | 0.37 | Within noise |
| `keyword_any_words` | Any word may match, not all | 0.67 | 0.45 | 0.46 | Within noise |
| `with_rerank` | Reranker on | 0.73 | 0.39 | 0.40 | Within noise |
| `with_decompose` | One search per company | 0.67 | 0.47 | 0.38 | Within noise |
| `small_chunks` | Smaller pieces of text | 0.69 | 0.49 | 0.40 | **MRR better** (11 won, 2 lost); the rest within noise |
| `child_chunks` | Very small pieces | 0.62 | 0.38 | 0.27 | Within noise |
| `parent_child` | Those pieces, handing over the larger passage | 0.62 | 0.38 | 0.27 | Same search as `child_chunks`, its parent; answer in the passages used 0.40 against 0.27, within noise |
| `with_dedup` | Repeated pieces dropped | 0.67 | 0.40 | 0.37 | No difference |

*Recall@10:* share of the right filing sections among the ten best found. *MRR:* how high the first right
section stands (1 is first place). *Answer in top 10:* is the sentence that answers the question in one of
the ten best pieces? *Within noise:* the difference did not pass the significance test. With many rows,
about one in twenty passes by luck, so the one winner has to be confirmed on another question set.

**Whole answers**

| Questions | Configuration | Result |
|---|---|---|
| 20 about exact numbers | `today` | 0.94 of the 18 that have a figure are exactly right; both unclear questions were asked back |
| 40 of the text set | `passages_only` (no LLM) | Answered, refused or asked back as expected in all 40. This does not say that the passages are right |
| 4 about suppliers and competitors | `with_graph` | Named all expected companies; the text lane (`today`) named half |

Nothing newer than the question's date was found in any of these runs. **Not measured yet:** the quality
of written answers, the agent, and five more configurations.

## Run it

You need Docker Desktop and [`uv`](https://docs.astral.sh/uv/), which installs Python. Run everything from
this folder.

```bash
cp .env.example .env            # then set SEC_EDGAR_USER_AGENT with your e-mail address
cp .env.dev.example .env.dev    # settings of this machine; the defaults work
make up                         # start the database
make sync                       # Python packages and model libraries, about 2 GB
make migrate && make seed       # tables, companies and fiscal periods
```

Then load the filings, which takes hours on a laptop: see
[section 3 of the runbook](docs/production/04_runbook.md). After that:

```bash
make serve                      # the API, on this machine only; leave it running
curl -s http://127.0.0.1:8000/query -H 'Content-Type: application/json' \
  -d '{"question": "What was Apple'\''s total net sales for fiscal year 2025?", "as_of": "2026-03-01"}'
```

`make check` runs the code style check and the unit tests. `make eval SET=golden_text` measures the
baseline.

## Read next

| You want to… | Open |
|---|---|
| Understand the idea in plain words | [How to understand this project](docs/learning_docs/00_how_to_understand_this_project.md) |
| See how it is built | [High-level design](docs/production/02_hld.md), then the [list of all pages](docs/production/README.md) |
| Know why it is built this way | [Decision records](docs/production/adr/README.md) |
| Run it, load data, repair it | [Runbook](docs/production/04_runbook.md) |
| See how it is tested and measured | [Evaluation and testing](docs/production/03_evaluation_and_testing.md) |
| Know what is done, open and next | [Status](docs/implementation/status.md), [roadmap](docs/implementation/roadmap.md) |

```text
backend/              Python source, database definitions, tests, gates, scripts
frontend/             design of a user interface; none is built yet
docs/                 production (as built), learning_docs (plain words), implementation (the plan)
golden/               test questions and answer keys
fixtures/             saved inputs, such as the SEC's company list
evaluation_results/   the results table and the report
```

This is a learning project. It gives sourced information for decisions, not investment advice.
