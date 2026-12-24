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

**The answer keys are drafts that nobody has confirmed against the filings yet. Do not quote any score.**

- 11 of the 17 configurations have been measured, search on 26 questions about filing text.
- One difference passes the significance test: with smaller pieces of text, the first right section stands higher in
  the list. With many comparisons one can pass by luck, so it has to be confirmed on another question set.
- Nothing newer than a question's date was found in any run.
- Not measured yet: the quality of written answers, the agent, and five more configurations.

The figures, and how to read them, are in [section 12.5 of the high-level design](docs/hld.md#125-results-so-far). The
full record is [`evaluation_results/report.md`](evaluation_results/report.md).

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
[section 3 of the runbook](docs/runbook.md). After that:

```bash
make serve                      # the API, on this machine only; leave it running
curl -s http://127.0.0.1:8000/query -H 'Content-Type: application/json' \
  -d '{"question": "What was Apple'\''s total net sales for fiscal year 2025?", "as_of": "2026-03-01"}'
```

`make check` runs the code style check and the unit tests. `make eval SET=golden_text` measures the
baseline.

## Where to look

The two designs are also PDFs, made for reading: [hld.pdf](docs/hld.pdf) (the whole system) and
[lld.pdf](docs/lld.pdf) (each part in detail).

| You want to… | Open |
|---|---|
| Understand the project | [High-level design](docs/hld.md) (HLD): sections 2, 6 and 7 give the picture in ten minutes. [PDF](docs/hld.pdf) |
| Look up how one part is built | [Low-level design](docs/lld/README.md) (LLD), one page per part. [PDF](docs/lld.pdf) |
| Know why it is built this way | [Decision records](docs/adr/README.md) (ADRs) |
| Know what is done, open and next | [Status](docs/status.md) |
| See the results | [Section 12.5 of the HLD](docs/hld.md#125-results-so-far), then the [full report](evaluation_results/report.md) |
| See how it is tested and measured | [Testing and evaluation](docs/lld/testing_and_evaluation.md) |
| Run it, load data, repair it | [Runbook](docs/runbook.md) |
| Read the plans of work not built yet | [Evaluation experiments](docs/plans/EV1_evaluation_experiments.md), [showcase website](frontend/docs/showcase_site_plan.md) |
| Do the owner's sign-off checks | [Checklist](docs/plans/m0_signoff_checklist.md) |
| See ideas for later | [Section 21 of the HLD](docs/hld.md#21-future-scope) |
| Look up a term | [Glossary](docs/hld.md#24-glossary) |
| Find the backend code and commands | [backend/README.md](backend/README.md) |
| Work on it with an AI agent | [CLAUDE.md](CLAUDE.md), the working rules |

```text
backend/              Python source, database definitions, tests, gates, scripts
frontend/             the plan of a user interface; none is built yet
docs/                 hld and lld (the design), adr (decisions), runbook, status,
                      plans (not built yet), learning (notes), archive (the original designs)
golden/               test questions and answer keys
fixtures/             saved inputs, such as the SEC's company list
evaluation_results/   the results table and the report
```

This is a learning project. It gives sourced information for decisions, not investment advice.
