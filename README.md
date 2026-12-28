# Filings Q&A

**Ask about a US company's official filings. Get the exact figure with its source and date, or a clear no.**

<p><a href="https://vibesh1210.github.io/finance_RAG/">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/question-dark.svg">
  <img width="100%" src="docs/readme/question-light.svg" alt="A recorded question travels through the system. “What was Apple's total net sales for fiscal year 2025?”, asked as of 1 Mar 2026. The router picks the numbers lane. It looks up the fiscal year, the tagged figure and the day it became public. The answer: $416,161 million, from Apple's annual report (10-K), public since 31 Oct 2025. No model was used.">
</picture>
</a></p>

<sub>A real answer, recorded on 24 December 2026. It took 0.23 seconds; the picture is slower.</sub>

### [Open the website: animated flows and every measurement](https://vibesh1210.github.io/finance_RAG/)

| 10 | 350 | 41,175 | 7,037 |
|:-:|:-:|:-:|:-:|
| companies | filings | tagged figures | text passages |

This is a **RAG** system (retrieval-augmented generation): find the right source first, then answer from it. In finance a
wrong figure looks exactly like a right one. So code looks up and calculates every number. A large language model (LLM)
only reads and writes, and code checks what it wrote.

## The design

<p><a href="https://vibesh1210.github.io/finance_RAG/map/">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/design-dark.svg">
  <img width="100%" src="docs/readme/design-light.svg" alt="Block diagram. A question with a date enters a router, which refuses, asks back, or picks one of four lanes: numbers, agent, text or graph. The agent uses the numbers and text lanes as tools. Agent and text lane reach models only through a model gateway. The numbers, text and graph lanes read PostgreSQL with pgvector, and nothing published after the date. A trace records every step. 350 filings were loaded before any question, as 41,175 tagged figures and 7,037 passages.">
</picture>
</a></p>

Every question carries a date, and nothing published after it is used. A router picks one of four lanes:

- **Numbers:** looks up figures that companies tag in their filings. No model takes part.
- **Text:** searches the filings in six stages. Each stage can be swapped in [one file](configurations.yaml).
- **Agent** and **graph:** for several steps, and for links between companies. Built, and off by default.

Without an LLM, figures still work and text questions return the best passages.

Read more: [the design in ten minutes](docs/hld.md#2-summary), [the decisions and their reasons](docs/adr/README.md).

## What makes it different

<p><a href="https://vibesh1210.github.io/finance_RAG/flows/as-of/">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/dates-dark.svg">
  <img width="100%" src="docs/readme/dates-light.svg" alt="Johnson & Johnson's revenue for the first half of 2023. From 31 Jul 2023 the known figure was $50,276 million. From 25 Jul 2024, after a business was separated, it was $42,413 million.">
</picture>
</a></p>

**The date decides.** Johnson & Johnson revised a figure a year later. The database keeps both, each with the day it
became public. A question sees only what was known on its own date.

**Some figures are never filed.** There is no quarterly report for a fourth quarter. For Caterpillar in 2024, code
subtracts three filed quarters from the filed year: 64,809 − 15,799 − 16,689 − 16,106 = **$16,215 million**, with four sources.

**Some figures do not exist.** JPMorgan is a bank and has no gross margin. Asked to compare it with Apple's, the system
says so and asks back.

**A draft is not an answer.** An LLM wrote how fast NVIDIA's revenue grew, twice, and each time left out a source. The
reader got: “I found some data, but could not write a reply that it supports.” The figures were right and the check too
strict. It was corrected, and the question is now answered.

## The measurements

<p><a href="https://vibesh1210.github.io/finance_RAG/results/">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/measurements-dark.svg">
  <img width="100%" src="docs/readme/measurements-light.svg" alt="One change of ten passes the test for luck, on 26 questions with provisional answer keys. An imagined answer (HyDE): 13 won, 2 lost, passes with a chance by luck of 1%. Smaller chunks: 11 won, 4 lost, 12%. Any word may match: 10 won, 6 lost, 45%. Split the question: 3 won, 0 lost, 25%. Rerank the results: 9 won, 7 lost, 80%. Learned word weights: 10 won, 9 lost, 100%. Very small chunks: 7 won, 8 lost, 100%. Leave out repeats: 0 won, 0 lost. Search by meaning only: 1 won, 2 lost, 100%. Several wordings: 5 won, 8 lost, 58%.">
</picture>
</a></p>

| 17&nbsp;of&nbsp;18 | 0 | 60&nbsp;of&nbsp;60 | 17&nbsp;of&nbsp;20 |
|:-:|:-:|:-:|:-:|
| exact figures right | texts from the future | text and figure questions in the right lane | set-ups measured |

> [!NOTE]
> **All scores are provisional.** AI agents wrote the answer keys. Code and a second agent have checked those of the text
> questions; the [third check](docs/adr/ADR-0032-three-checks-no-manual-verification.md), a random sample read by the
> owner, is still open.

**The method:** change one thing, ask the same 26 questions, and count each as won, lost or tied against the baseline. Won
means that the right section stands higher in the list (a score called MRR). A significance test then asks how often luck
alone would split them this way.

**The result:** one change passes. With an imagined answer (HyDE), an LLM writes what the answer could look like, and the
search looks for text like it: 13 won, 2 lost and 11 tied. Among several comparisons one can pass by luck, so a change must
win again on new questions before it becomes the default.

**A claim we withdrew:** smaller chunks (the pieces of text that are searched) passed this test at first. On a second, larger
set of questions the win did not repeat. Today they stand at 11 won, 4 lost and 11 tied, which can be luck
([the full story](docs/experiments.md#card-4-how-large-should-a-piece-of-text-be)).

**Each experiment has a card** with a prediction that was committed before the run, the result, and what it teaches, also
where the prediction was wrong: [the experiments](docs/experiments.md).

**What the default gets wrong:** questions about suppliers and competitors. They need the graph lane, which is off by
default, so none of the four reached the right lane. With the graph on, all four did.

Read more: [all results, and how to read them](docs/hld.md#125-results-so-far), [the full report](evaluation_results/report.md),
[the next experiments](docs/plans/EV1_evaluation_experiments.md).

## Concepts covered

| Concept | How it is used here | State |
|---|---|---|
| [Hybrid search](docs/lld/retrieval.md#3-search-searchpy) | By meaning (vectors) and by words, merged by rank | Measured |
| [Chunk sizes](docs/hld.md#1114-chunk-sizes) | 800, 400 and 200 tokens (word pieces) | Measured |
| [Parent-child chunks](docs/lld/retrieval.md#5-context-contextpy) | Search small pieces, hand on the larger passage around each | Measured |
| [Reranking](docs/lld/retrieval.md#4-rerank-rerankpy) | A slower model reads the best results again | Measured |
| [Query rewriting](docs/lld/retrieval.md#2-rewrite-rewritepy) | One search per company; several wordings; an imagined answer (HyDE) | Measured |
| [Routing](docs/lld/answering.md#2-the-router-routerpy) | Fixed rules pick the lane; an LLM can do it instead | Rules measured, LLM not yet |
| [Checked generation](docs/lld/answering.md#4-checking-stagescheckpy) | Code compares each figure and citation with its source | Built, written answers not graded yet |
| [Agent with tools](docs/lld/agent_lane.md) | An LLM plans the steps, code runs five tools and does the sums | Built, not measured yet |
| [Graph](docs/lld/graph_example.md) | 129 links between companies, each with its sentence as proof | Measured on 4 questions |
| [Point-in-time data](docs/lld/data_model.md#3-the-as-of-read-rule) | Each row has the day it became public; revised figures are linked | Measured |
| [Evaluation](docs/lld/testing_and_evaluation.md) | Question by question, with a sign test | In use |
| [LLM as judge](docs/hld.md#124-the-judge-and-its-calibration) | Judge and writer come from different publishers; planted mistakes test the judge | Built, not used yet |
| [Tracing](docs/lld/configurations_and_tracing.md#4-the-trace) | One line of JSON records every step of a question | In use |
| [Model serving](docs/lld/model_gateway.md) | Embedder and reranker in the process, or behind HTTP | HTTP not run with real models yet |
| [MCP server](docs/lld/api_and_mcp.md#2-the-mcp-server) | The same tools for other LLM applications | Built and tested |

## Where it runs

Today everything runs on one laptop with 8 GB of memory: PostgreSQL in Docker, the models inside the Python process. A
model server for a machine with a graphics processor (GPU) is written and [has not run on one yet](docs/GPU/README.md).
The cloud is planned: a small container, a managed database, and the models behind addresses of their own.

<!-- The cloud picture goes here, below the text: write a function in docs/tools/readme_pictures.py, add it to PICTURES,
     run `make readme-pictures`, and copy one of the <picture> blocks above. Then correct the last sentence. -->

## Run it

You need Docker Desktop and [`uv`](https://docs.astral.sh/uv/), which installs Python.

```bash
cp .env.example .env            # then set SEC_EDGAR_USER_AGENT with your e-mail address
cp .env.dev.example .env.dev    # settings of this machine; the defaults work
make up                         # start the database
make sync                       # Python packages and model libraries, about 2 GB
make migrate && make seed       # tables, companies and fiscal periods
```

[Load the filings](docs/runbook.md#3-loading-data), which takes hours on a laptop. Then ask:

```bash
make serve                      # the API, on this machine only; leave it running
curl -s http://127.0.0.1:8000/query -H 'Content-Type: application/json' \
  -d '{"question": "What was Apple'\''s total net sales for fiscal year 2025?",
       "as_of": "2026-03-01"}'
```

`make check` runs the style check and the unit tests. `make eval SET=golden_text` measures the baseline.

## Where to look

| You want to | Open |
|---|---|
| Understand the whole design | High-level design: [PDF](docs/hld.pdf), [Markdown](docs/hld.md) |
| See how one part is built | Low-level design: [PDF](docs/lld.pdf), [Markdown](docs/lld/README.md) |
| Know why it is built this way | Decision records: [PDF](docs/adr.pdf), [Markdown](docs/adr/README.md) |
| Know what is done and what is open | Status: [PDF](docs/status.pdf), [Markdown](docs/status.md) |
| Run it, load data, repair it | Runbook: [PDF](docs/runbook.pdf), [Markdown](docs/runbook.md) |
| Look up a term | [Glossary](docs/hld.md#24-glossary) |

<details>
<summary>For maintainers and AI agents: plans, checks and the folders</summary>

The PDFs are for reading. Each is built from the Markdown page beside it, which programs and AI agents read.

| You want to | Open |
|---|---|
| Find the backend code and commands | [backend/README.md](backend/README.md) |
| Run or change the website | [frontend/README.md](frontend/README.md). Its plan: [PDF](frontend/docs/showcase_site_plan.pdf), [Markdown](frontend/docs/showcase_site_plan.md) |
| Start the models on the GPU machine | [PDF](docs/GPU/gpu_server_setup.pdf), [Markdown](docs/GPU/README.md) |
| See how it is tested and measured | [Testing and evaluation](docs/lld/testing_and_evaluation.md) |
| Read the plan of the experiments | [PDF](docs/plans/EV1_evaluation_experiments.pdf), [Markdown](docs/plans/EV1_evaluation_experiments.md) |
| Check answer keys, or read the random sample | [Runbook, section 6](docs/runbook.md#check-the-answer-keys-of-a-set) |
| See ideas for later | [Section 21 of the high-level design](docs/hld.md#21-future-scope) |
| Work on it with an AI agent | [CLAUDE.md](CLAUDE.md), the working rules |
| Draw the pictures of this page again | `make readme-pictures`, after the data in `frontend/src/data/` has changed |

```text
backend/              Python source, database definitions, tests, gates, scripts
frontend/             the website (static pages) and its plan
docs/                 hld and lld (the design), adr (decisions), runbook, status,
                      plans (not built yet), learning (notes), archive (the original designs)
golden/               test questions and answer keys
fixtures/             saved inputs, such as the SEC's company list
evaluation_results/   the results table and the report
```

</details>

---

A learning project, built with AI coding agents under the direction of its owner. It gives sourced information, not
investment advice.
