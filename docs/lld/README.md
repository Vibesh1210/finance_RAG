# LLD · Opening page: how to read the low-level design

The system answers questions about ten US companies from the reports they file with the SEC, the US stock
market regulator. This book describes each part of it in detail, one page per part. This first page
explains what kind of document it is, which page covers which part, and the project's own labels.

## 1. What an LLD is

| | High-level design (HLD) | Low-level design (LLD) |
|---|---|---|
| Question | What are the parts, how do they work together, and why? | How exactly does one part work? |
| Shows | The flow of a question, the main decisions | Functions, tables, settings, message formats, failures |
| Reader | Anybody who wants to understand the system | Somebody who changes or checks one part |
| Changes | Seldom | With every change of the code |
| Here | [The HLD](../hld.md) | These pages |

An example: the HLD says "a figure in a written answer is checked against its source". The LLD says which
function does it, which spellings of a number it understands, and what the user sees when the check fails.

If a page and the code disagree, the code is right, and the page has a mistake to be corrected.

## 2. The parts and their pages

```text
 SEC filings
     │  INGESTION
     ▼
 ┌───────────────────────── DATA MODEL (PostgreSQL) ─────────────────────────┐
 │  facts and fiscal calendars        text chunks with vectors        links  │
 └──────┬──────────────────────────────────┬────────────────────────────┬────┘
        ▼                                  ▼                            ▼
  NUMBERS ENGINE                      RETRIEVAL                   GRAPH EXAMPLE
        ▲                                  │ passages                   ▲
        │                                  ▼                            │
        └────────────── ANSWERING: router, writer, checks ──────────────┘
                          ▲                │ several steps
                          │                ▼
                          │           AGENT LANE ──► uses numbers and retrieval as tools
                          │
              API AND MCP: how other programs ask

 used by all      MODEL GATEWAY: embedder, reranker, LLM
                  CONFIGURATIONS AND TRACING: which version runs, and a record of it
 beside it        TESTING AND EVALUATION: proves the promises, and scores the answers
                  SITE EXPORT: writes real data for the showcase website
```

## 3. Reading order

| Page | It answers |
|---|---|
| [Data model](data_model.md) | What is in each table, and how does "as known on a date" work? |
| [Ingestion](ingestion.md) | How do filings get into the tables? |
| [Numbers engine](numbers_engine.md) | How is an exact figure found or calculated, without a model? |
| [Retrieval](retrieval.md) | How are the right passages of text found? |
| [Model gateway](model_gateway.md) | How are models reached, and what if one is down? |
| [Answering](answering.md) | How is a question routed, answered, checked or declined? |
| [Agent lane](agent_lane.md) | How are questions with several steps answered? |
| [Graph example](graph_example.md) | How are relationships between companies answered? |
| [API and MCP](api_and_mcp.md) | How do other programs use the system? |
| [Configurations and tracing](configurations_and_tracing.md) | How is a technique switched on, and how is an answer explained later? |
| [Testing and evaluation](testing_and_evaluation.md) | How do we know that it works, and how are two versions compared? |
| [Site export](site_export.md) | How does real data get into the showcase website? |

In a hurry? Read Data model, Numbers engine, Retrieval and Answering. They hold the ideas that are special to finance: exact numbers without a
model, no look into the future, and a check of everything a model writes.

Most pages have the same shape: what the part is for, its files, one diagram, its interfaces and rules, how it
fails, the tests that prove it, and its known limits.

## 4. Words used on every page

| Word | Meaning |
|---|---|
| **Lane** | One complete way from a question to an answer. There are four: numbers (a database look-up), text (search, then write), agent (several steps), graph (stored relationships) |
| **Stage** | One step inside the text lane. There are six: rewrite, search, rerank, context, generate, check |
| **Configuration** | A named choice of one version for each stage, such as `with_rerank`. Used to compare techniques |
| **Chunk** | A piece of filing text, the unit that search returns |
| **Chunk set** | All filings cut into chunks in one particular way, with the vectors of one embedder: `standard`, `small`, `parent_child` |
| **As-of date** | The date a question is asked for. Only what was public by the start of that day (UTC) may be used |
| **Accession** | The SEC's ID of one filing, such as `0000320193-25-000079` |
| **Fact** | One tagged number from a filing, with its period and the time it became public |
| **Embedder** | A model that turns text into a vector, a list of numbers that stands for its meaning |
| **Reranker** | A model that reads a question and a passage together and scores how well they fit |
| **LLM** | A large language model. Here it plans and writes. It never calculates |
| **Token** | A piece of a word, the unit in which models count text |
| **Trace** | The full record of one question, step by step |
| **Gate** | A script that proves that a build step still keeps its promises |

## 5. The project's labels

The code and these pages use short labels from the project's plans.

| Label | Meaning |
|---|---|
| **M0** | The first working version: loading, search, numbers, answers |
| **I1** | The step after it that corrected where the sections of a filing begin and end |
| **R1** | The step that built the staged text lane, the agent lane, the API, traces and the evaluation |
| **ADR** | Architecture decision record: a short note on one decision and its reasons ([list](../adr/README.md)) |
| **[human]** | An older mark for a check that only the owner could do. Code and a second agent do these now ([ADR-0032](../adr/ADR-0032-three-checks-no-manual-verification.md)) |
| **design §N** | Section N of the original design, `docs/archive/design_us.md`. History: why something was planned |
| **HLD §N** | In the code: section N of [the HLD](../hld.md). Its section numbers are kept, so that these comments stay right |
| **R1_lld.md §N** | In the code: section N of the contracts written before R1 was built, kept as `docs/archive/R1_lld.md` |
| **U1 to U13** | Thirteen decisions fixed before the first line of code, in the archived plan `execution_plan_us.md` |

These four of the thirteen appear in this book:

| Label | The decision |
|---|---|
| **U7** | A company is identified by its CIK, the SEC's company number. Tickers are names that can change |
| **U8** | Fiscal periods are looked up in a table filled from the filings, never calculated by a formula |
| **U11** | Facts are only added, never changed. A corrected figure is a new row, so the past can still be read as it was known |
| **U13** | Three headline figures may be read from press releases, and code and a second agent check every one before it is used |
