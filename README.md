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

**The answer keys are drafts. They have not passed the three checks yet: by code, by a second AI agent, and by the owner on a random sample ([why](docs/adr/ADR-0032-three-checks-no-manual-verification.md)). Do not quote any score.**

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

The PDFs are made for reading. Each is built from the Markdown page beside it, which is what programs and AI agents
read.

| You want to… | Open |
|---|---|
| Understand the project | [High-level design, PDF](docs/hld.pdf) (HLD): sections 2, 6 and 7 give the picture in ten minutes. [Markdown](docs/hld.md) |
| Look up how one part is built | [Low-level design, PDF](docs/lld.pdf) (LLD), one chapter per part. [Markdown](docs/lld/README.md) |
| Know why it is built this way | [Decision records, PDF](docs/adr.pdf) (ADRs). [Markdown](docs/adr/README.md) |
| Know what is done, open and next | [Status, PDF](docs/status.pdf). [Markdown](docs/status.md) |
| See the results | [Section 12.5 of the HLD](docs/hld.md#125-results-so-far), then the [full report](evaluation_results/report.md) |
| See how it is tested and measured | [Testing and evaluation](docs/lld/testing_and_evaluation.md) |
| Run it, load data, repair it | [Runbook, PDF](docs/runbook.pdf). [Markdown](docs/runbook.md) |
| Start the models on the GPU machine | [The GPU machine, step by step, PDF](docs/GPU/gpu_server_setup.pdf). [Markdown](docs/GPU/README.md) |
| See it explained in pictures | The showcase website: animated flows, the results as a dashboard, recorded answers, a practice page. Built, not published yet. [How to run it](frontend/README.md); [its plan, PDF](frontend/docs/showcase_site_plan.pdf) ([Markdown](frontend/docs/showcase_site_plan.md)) |
| Read the plans of work not built yet | [Evaluation experiments, PDF](docs/plans/EV1_evaluation_experiments.pdf) ([Markdown](docs/plans/EV1_evaluation_experiments.md)) |
| Check answer keys, or read the random sample | [Runbook, section 6](docs/runbook.md#check-the-answer-keys-of-a-set) |
| See ideas for later | [Section 21 of the HLD](docs/hld.md#21-future-scope) |
| Look up a term | [Glossary](docs/hld.md#24-glossary) |
| Find the backend code and commands | [backend/README.md](backend/README.md) |
| Work on it with an AI agent | [CLAUDE.md](CLAUDE.md), the working rules |

```text
backend/              Python source, database definitions, tests, gates, scripts
frontend/             the showcase website (static pages) and its plan
docs/                 hld and lld (the design), adr (decisions), runbook, status,
                      plans (not built yet), learning (notes), archive (the original designs)
golden/               test questions and answer keys
fixtures/             saved inputs, such as the SEC's company list
evaluation_results/   the results table and the report
```

This is a learning project. It gives sourced information for decisions, not investment advice.
