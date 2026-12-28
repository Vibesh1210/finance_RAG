# High-level design: a question-answering system for US company filings

## 1. Document control

| | |
|---|---|
| **Purpose** | Explain the whole system: its parts, how a question travels through them, why each choice was made, how it is measured, and what it cannot do |
| **Describes** | The code as it stands on 25 December 2026, on the branch `ui1/showcase-site` |
| **Readers** | Anyone who wants to understand the project. No knowledge of finance or of language models is assumed |
| **Rule** | If this document and the code disagree, the code is right and this document has to be corrected |
| **More detail** | One low-level design (LLD) per component, in [`lld/`](lld/README.md): exact rules, function names and tables |

**How to read it.** Sections 2, 6 and 7 give the picture in ten minutes. Section 8 explains every part, section 9 follows real questions step by step, and section 11 gives the reasons for each technology. Section 12 is about measuring. Section 22 lists the limits. Section 24 explains every term in one line. A box headed **Good practice** names a practice of the field that a choice here follows, what goes wrong without it, and one sentence for an interview.

**How to read the diagrams.** Boxes are parts. Arrows show what is passed from one part to another. Every arrow has a number, and the list below the diagram explains the numbers in order. `◄──►` means a request goes out and an answer comes back.

**Names of project steps.** **M0** was the first working version: loading, search and exact numbers. **R1** is the step that rebuilt the answering side in December 2026. A **gate** is a test script that must pass before a step counts as done. An **ADR** (architecture decision record) is a one-page note about one decision; they are in [`adr/`](adr/README.md).

---

## 2. Summary

The system answers questions about ten large US companies from the reports they file with the **SEC**, the US stock-market regulator. Every answer names the filing it came from. When the sources do not support an answer, the system says so.

It is a **RAG** system, short for retrieval-augmented generation: first find the relevant source, then answer from that source only. A **large language model (LLM)** is a model that reads and writes text, such as Gemma or Gemini. On its own, an LLM answers from memory, cannot name its source, and can invent a figure that looks real. RAG gives it the source to work from.

```text
 LOADING (by hand, before any question)       ANSWERING (for every question)

 ┌──────────────────────────────┐             ┌───────────────────────────────┐
 │         SEC filings          │             │     question + as-of date     │
 └──────────────────────────────┘             └───────────────────────────────┘
                │ 1                                           │ 5
                ▼                                             ▼
 ┌──────────────────────────────┐             ┌───────────────────────────────┐
 │   raw files, kept on disk    │             │             ROUTER            │─ 6 ─► refuse
 └──────────────────────────────┘             └───────────────────────────────┘       or ask
        │ 2              │ 3                       │ 7        │ 8        │ 9
        ▼                ▼                         ▼          ▼          ▼
 ┌─────────────┐  ┌─────────────┐             ┌─────────┐┌─────────┐┌─────────┐
 │    tagged   │  │  text, cut  │             │ NUMBERS ││   TEXT  ││  AGENT  │
 │   numbers   │  │ into chunks,│             │   LANE  ││   LANE  ││   LANE  │
 │   (facts)   │  │   vectors   │             │         ││         ││ (option)│
 └─────────────┘  └─────────────┘             └─────────┘└─────────┘└─────────┘
        │ 4              │ 4                       ▲                     │ 11
        ▼                ▼                         │                     │
 ┌──────────────────────────────┐                  │                     ▼
 │   PostgreSQL with pgvector   │◄─────── 10 ──────┘    ┌─────────────────────────────────┐
 └──────────────────────────────┘                       │ answer, sources, one trace line │
                                                        └─────────────────────────────────┘
```

**How to read this diagram**

1. Filings are downloaded once from the SEC and kept as raw files, so nothing has to be downloaded twice.
2. The SEC also publishes the figures of each filing with a tag, such as "revenue". These tagged figures are loaded as **facts**.
3. The text is cut into **chunks**, passages of a few paragraphs. Each chunk gets a **vector**, a list of numbers that represents its meaning.
4. Both are stored in one database, each row with the moment it became public.
5. A question arrives with an **as-of date**: "answer as if today were this date".
6. The router refuses what is out of scope ("What is Apple's share price?") and asks back when a detail is missing.
7. A question about a reported figure goes to the numbers lane.
8. A question about what a filing says goes to the text lane.
9. A question that needs several steps goes to the agent lane, if that lane is switched on.
10. The lanes read the database. Every read is limited to the as-of date. The agent reads it through the other two lanes.
11. The answer leaves with its sources. One line in a file, the **trace**, records everything that happened. The arrow is drawn once and holds for all lanes.

A **lane** is one complete path from question to answer:

| Lane | Example | How it answers | Default |
|---|---|---|---|
| **Numbers** | "What was Apple's revenue for fiscal year 2025?" | Exact lookup of a tagged figure. No model takes part | On |
| **Text** | "What risks did Apple disclose about its supply chain?" | Searches the filings, then an LLM writes a cited answer, or the best passages are shown | On |
| **Agent** | "How did Apple's gross margin change, and why?" | An LLM plans the steps; our code runs them, using the other two lanes | Off |
| **Graph** (small example) | "Which competitors does Caterpillar name?" | Follows stored links between companies | Off |

**Five ideas carry the design:**

1. **Numbers are looked up, words are searched.** A reported figure comes from a table of facts. No model produces a number or does arithmetic.
2. **Nothing from the future.** Every query is limited to what was public on the as-of date.
3. **Check, then answer.** Text written by a model is a draft. Code compares its figures and citations with the sources before anyone sees it.
4. **"I don't know" is a real answer.** The system can abstain, refuse or ask back.
5. **Every step can be swapped and measured.** Each stage has several versions, and one table shows what each version gained.

**State in one paragraph.** All four lanes, the API, the evaluation and the traces are built. So far the embedder and the reranker have run inside our own process on a laptop. No LLM has been hosted for the project, so by default text questions are answered with passages. Only a handful of answers have been written by an LLM (Gemini), and their quality has not been graded. All scores are provisional, because the answer keys have not yet passed the three checks that confirm them (12.1). A website that shows recorded answers is being built; there is no cloud deployment.

---

## 3. Background: what makes financial questions hard

A general RAG tutorial splits documents, searches them and lets an LLM answer. For company filings that is not enough, because a wrong figure looks exactly like a right one. This section shows the five difficulties that shaped the design.

### 3.1 The documents

| Name | What it is |
|---|---|
| **10-K** | Annual report: business, risks, management's discussion, audited statements |
| **10-Q** | Quarterly report, for the first three quarters only |
| **8-K** | Announcement of an event. The ones used here carry the earnings press release |
| **Tagged facts (XBRL)** | The figures of a filing in machine-readable form, each with a tag, a unit and a period |

### 3.2 What is loaded

| Content | Amount on 24 December 2026 |
|---|---|
| Companies | 10: Apple, Caterpillar, Costco, Deere, Johnson & Johnson, JPMorgan Chase, Microsoft, NVIDIA, Walmart, ExxonMobil |
| Time window | Fiscal years 2024 and 2025 of each company |
| Filings | 389 registered: 350 downloaded and used, 39 known by their dates only |
| Facts | 41,175 |
| Links from an old figure to its restated version | 405 |
| Fiscal-calendar rows | 100: 10 companies, 2 years, 5 periods each |
| Reviewed metrics | 14 metrics in 29 rows |
| Text chunks (standard size) | 7,037 |
| Stock prices | None |
| Press-release figures | 63 read from three companies, none loaded: they wait for a check by a second agent |
| Graph | 106 companies and 129 links, from 7 filings |

Two more chunk sets exist for comparison: `small` with 11,932 chunks, and `parent_child` with 24,674 small chunks inside 4,226 larger passages. Each set is stored twice, once for the laptop's embedder and once for the GPU server's. All have their vectors; the server's also have word weights.

**Why these ten.** They were chosen to be difficult. Their fiscal years end in January, June, September or December, or around the end of August or October. Some count years of 52 or 53 weeks. One is a bank, one split its stock, and one restated its figures.

### 3.3 Five difficulties

The answer to all of them is the same idea: let code do what must be exact, let a model do only the reading and writing, and check what it wrote.

| Difficulty | Real example | How the design answers it |
|---|---|---|
| **A fiscal year is not a calendar year** | Apple's fiscal 2025 ran from 29 September 2024 to 27 September 2025 | Period dates are looked up in a calendar table (8.3) |
| **Figures are revised later** | Johnson & Johnson's revenue for the first half of 2023 was first reported as $50,276 million and later as $42,413 million | Both are kept, with the date each became known (section 10) |
| **Similar names, different figures** | Walmart's fiscal 2025 net sales were $674,538 million, its revenue $680,985 million | They are separate metrics, never exchanged (8.3) |
| **Some quarters are never filed on their own** | There is no 10-Q for a fourth quarter, and cash flow is filed as a total since the start of the year. NVIDIA's fourth quarter of fiscal 2025 is 130,497 − 26,044 − 30,040 − 35,082 = 39,331 (million dollars) | Code calculates the quarter from filed totals, and shows how (8.3) |
| **Words and numbers mislead a language model** | "$416,161" in a table headed "in millions" | Code checks digits and scale (8.4.6) |

Two more traps follow from these:

- **Hindsight.** A question dated 28 April 2024 must not see the report that Caterpillar filed on 1 May 2024 (section 10.4).
- **Figures that do not exist.** JPMorgan is a bank and has no gross profit, so "gross margin" must be declined.

### 3.4 Defects that shaped the numbers lane

The first version, M0, had defects that are worth knowing, because the present rules exist to prevent them. Each was fixed starting from a failing test.

| Defect in M0 | Now |
|---|---|
| Gross margin was shown as "$0 million", without a source | Shown as a percentage, with both inputs cited |
| "Revenue growth" was answered with the revenue itself | Recognised as a calculation, and passed to the agent or declined |
| A year-to-date total could be returned as a quarter | The start of the period is checked as well as its end |
| A comparison without any data was reported as answered | It abstains |
| A calculated fourth quarter cited one filing | It cites all inputs |

---

## 4. Goals, non-goals and failure conditions

### 4.1 Goals

1. Cover the main RAG techniques used in industry, each one built, switchable, and explainable by the owner.
2. Show the effect of each technique in one results table, on the same questions.
3. Answer questions with several steps, through an agent that cannot invent a number.
4. Work with any LLM, or with none.
5. Behave like a real service: an API, a record of every question, models behind an interface, settings outside the code.
6. Never lose the financial guarantees: exact figures, sources, no information from the future.

### 4.2 Techniques covered

| In plain words | Industry name | Section |
|---|---|---|
| Choose the path for each question | Query routing | 8.2 |
| Ask the question in several ways | Multi-query, RAG-fusion | 8.4.1 |
| Search with an imagined answer | HyDE | 8.4.1 |
| Split a comparison into separate searches | Query decomposition | 8.4.1 |
| Search by meaning and by words, then combine | Hybrid search, reciprocal rank fusion | 8.4.2 |
| Let a model weight the important words | Learned sparse retrieval | 8.4.2 |
| Read the best results again with a slower model | Reranking, cross-encoder | 8.4.3 |
| Search small pieces, read large ones | Parent-child (small-to-big) retrieval | 8.4.4 |
| Write only from the sources | Grounded generation | 8.4.5 |
| Check the answer, and refuse if it fails | Guardrails, groundedness check, abstention | 8.4.6 |
| A model that plans and uses tools | Agentic RAG, tool calling | 8.5 |
| A standard plug for tools | MCP | 8.6 |
| Answer from a map of relationships | GraphRAG | 8.7 |
| Grade search and answers | Retrieval evaluation, LLM-as-judge | 12 |
| Record every step | Tracing, observability | 13 |

### 4.3 Non-goals

- Investment advice, price targets or predictions.
- More companies, more years, share prices or live market data.
- Cache, queue, user accounts, streaming answers, live monitoring.
- The highest possible score. A fair comparison between versions comes first.

### 4.4 What would make this a failure even if it works

| Failure | Why it counts |
|---|---|
| The owner cannot explain a stage | Learning is half the purpose |
| A stage exists but has no row in the results table | A technique without a measurement is only a claim. Section 12.5 names the rows that are missing today |
| Scores are quoted without the number of questions or the word "provisional" | It misleads the reader |
| The agent gives fluent answers with wrong numbers | It breaks the central promise |
| Switching on an LLM weakens a guarantee, such as the as-of date | Safety must not depend on a model |
| A result cannot be reproduced from its record | A number nobody can check has no value |

---

## 5. Requirements and constraints

### 5.1 What the system does

**Who it is for.** One person in two roles. As a *trader*: quick figures that are honest about when they became known. As a *researcher*: comparisons between periods and companies, and what the filings say.

| ID | Function | Where |
|---|---|---|
| F1 | Answers a metric question for a company and period with an exact, cited figure | 8.3 |
| F2 | Compares one metric across companies, and warns when values are not comparable | 8.3 |
| F3 | Answers a question about what a filing says, with citations | 8.4 |
| F4 | Answers a question that needs several steps (with an LLM) | 8.5 |
| F5 | Refuses what is out of scope, and asks back when a question is ambiguous | 8.2 |
| F6 | Uses only what was public on the as-of date | 10, 16 |
| F7 | Lets a request choose a configuration by name | 8.9 |
| F8 | Records a full trace for each question | 8.10 |
| F9 | Works without an LLM, in a reduced form | 17 |
| F10 | Offers its tools to other LLM applications | 8.6 |
| F11 | Runs any configuration over a question set and writes a results row | 12 |
| F12 | Answers several periods and several figures named in one question | 8.3 |
| F13 | Calculates fourth quarters, single quarters of cash flow, and gross margins in code | 8.3 |
| F14 | Calculates growth, differences and ratios on request (with an LLM) | 8.5 |
| F15 | Says who competes with or supplies whom, from stored links (small example, off by default) | 8.7 |

### 5.2 Qualities

| Quality | What it means here |
|---|---|
| Correctness | No figure leaves the system unless a source or a calculation by code contains it |
| Traceability | A failed answer can be explained from its trace alone |
| Repeatability | The same configuration and data give the same search results |
| Replaceability | A model can be changed through settings |
| Speed and cost | No limits are set. Time is measured for each stage |

### 5.3 Hard rules

Breaking one of these fails a gate.

| Rule | In plain words | Enforced in |
|---|---|---|
| Fiscal periods are looked up | Dates come from the table `fiscal_calendars`, never from a formula | `fiscal.py`; gate 1 |
| Facts are append-only | A correction is a new row. Old rows are never changed, so history stays intact | A database trigger; gate 1 |
| No arithmetic by an LLM | It may ask for a calculation; code performs it | `query/metrics.py`, `agent/tools.py`, number checks |
| A written number needs a source | A number written by a model must stand in a source it cites | `query/stages/check.py`, `agent/loop.py` |
| Nothing from the future | Nothing newer than the as-of date is read | Every SQL query; gates 3, 5 and R1 |
| When in doubt, decline | A refusal costs less than a wrong number | All lanes |
| Answering cannot write | The answering side can only read the database | The database login `usrag_ro` |
| Polite downloading | The SEC client always identifies itself and stays below the permitted rate of ten requests per second | `ingest/edgar.py`; gate 2 |
| Automatic tests use stored examples only | They never call an outside service, so they give the same result every time | All gates and tests |

> **Good practice.** *Abstention.* Give the system a way to say no, and use it whenever the sources do not carry an answer. Without it, a language model tends to fill the gap with a guess, and a guessed figure looks exactly like a right one. Measure the other side too: how often it refuses a question that it could have answered.
>
> In an interview: "My system may say that it does not know, and I test both the right refusals and the wrong ones."

### 5.4 Environment

| Constraint | Effect on the design |
|---|---|
| Development on a laptop with 8 GB of memory | Only one process may hold a real model at a time |
| Zero cost for software and models | Open models, and no price per call: a Claude Code agent grades answers (11.5) |
| The GPU server is a separate machine, reached only through a tunnel | Every model sits behind an interface, and can run here or there |
| One person builds and reviews | Few moving parts: one database, plain Python, files for records |

### 5.5 Success measures

| Measure | Target |
|---|---|
| Exact numbers right | At least 90% |
| Unanswerable questions declined | 100% |
| Numbers with a source | 100% |
| Text newer than the as-of date | 0 |
| Right section among the ten best (recall@10) | Not below a frozen baseline. None is frozen yet |
| Right lane chosen; quality of written answers | No target. They are recorded |

What has been measured so far is in section 12.5.

---

## 6. System context

This diagram treats the system as one box and shows who talks to it.

```text
┌───────────────────────┐        ┌─────────────────────────┐      ┌────────────────────────┐
│   Person or program   │        │                         │      │     Model servers      │
│    (asks questions)   │◄─ 1 ──►│                         │◄ 4 ─►│embedder, reranker, LLM │
│                       │        │                         │      │(built for, not yet met)│
└───────────────────────┘        │       THIS SYSTEM       │      └────────────────────────┘
                                 │                         │
                                 │    API and MCP server   │
┌───────────────────────┐        │          router         │      ┌────────────────────────┐
│ Other LLM application │        │       numbers lane      │      │         Gemini         │
│    (uses our tools)   │◄─ 2 ──►│        text lane        │◄ 5 ─►│ (can be the LLM, only  │
│                       │        │        agent lane       │      │if the settings say so) │
└───────────────────────┘        │      model gateway      │      └────────────────────────┘
                                 │          traces         │
                                 │    evaluation runner    │
┌───────────────────────┐        │  ingestion and indexing │      ┌────────────────────────┐
│     Project owner     │        │                         │      │       SEC EDGAR        │
│      (loads data,     │◄─ 3 ──►│                         │◄ 6 ──│  (source of filings)   │
│    runs evaluation)   │        │                         │      │                        │
└───────────────────────┘        │                         │      └────────────────────────┘
                                 └─────────────────────────┘
                                        ▲           ▲
                                        │ 7         │ 8
                                        ▼           ▼
             ┌─────────────────────────────┐    ┌─────────────────────────────┐
             │   PostgreSQL 16 + pgvector  │    │     Files on the laptop     │
             │  facts, calendars, chunks,  │    │     raw filings, traces,    │
             │     vectors, graph links    │    │      evaluation results     │
             └─────────────────────────────┘    └─────────────────────────────┘
```

**How to read this diagram**

1. A person or a program sends a question with an as-of date, through the API or directly from Python. An answer with sources comes back.
2. Another LLM application, such as a desktop assistant, uses our tools through the MCP server (8.6).
3. The owner starts downloads, builds chunk sets and runs evaluations with `make` commands. Results come back as files. Written answers are graded by an agent that the owner starts, also through files (12.4).
4. The system can send texts to model servers and receive vectors, scores or written text. The connections are built and tested against stand-ins; no server has been connected so far. Until then the embedder and the reranker run inside our own process.
5. Gemini, Google's hosted model, can be the working LLM if the settings select it. Texts sent there leave our machines.
6. Filings come from EDGAR, the SEC's public archive. This happens only while loading data, never while answering.
7. PostgreSQL holds everything that is searched. Answering only reads from it.
8. Raw filings, traces and evaluation results are ordinary files.

---

## 7. Architecture overview

This diagram opens the box for one question.

```text
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                         WAYS IN                                          │
│         Python: ask()  ·  API: POST /query  ·  MCP server  ·  evaluation runner          │
└──────────────────────────────────────────────────────────────────────────────────────────┘
                                             ▲
                                             │ 1
                                             ▼
┌──────────────────────┐         ┌────────────────────────┐         ┌──────────────────────┐
│    CONFIGURATION     │         │         ROUTER         │         │     TRACE WRITER     │
│which version of each │─── 2 ──►│   decides which lane   │─── 3 ──►│   one line of JSON   │
│ stage is switched on │         │  answers the question  │         │     per question     │
└──────────────────────┘         └───┬───────┬────────┬───┘         └──────────────────────┘
                                     │       │        │
            ┌────────── 4 ───────────┘       │ 5      └────────── 6 ───────────┐
            ▼                                ▼                                 ▼
┌───────────────────────┐        ┌────────────────────────┐        ┌───────────────────────┐
│      NUMBERS LANE     │        │       AGENT LANE       │        │       TEXT LANE       │
│  exact, fixed lookups │◄─ 7 ──►│ an LLM plans; our code │◄─ 8 ──►│  six stages: rewrite, │
│    in tagged facts;   │        │runs the tools, does the│        │search, rerank, context│
│   no model involved   │        │sums, checks the answer │        │    generate, check    │
└───────────────────────┘        └────────────────────────┘        └───────────────────────┘
            ▲                                ▲                          ▲           ▲
            │                                │ 9                        │ 10        │
            │                                ▼                          ▼           │
            │                 ┌────────────────────────────────────────────┐        │
            │                 │               MODEL GATEWAY                │        │
            │                 │       embedder  ·  reranker  ·  LLM        │        │
            │                 └────────────────────────────────────────────┘        │
            │ 12                                    ▲                               │ 13
            │                                       │ 11                            │
            │                                       ▼                               │
            │                 ┌────────────────────────────────────────────┐        │
            │                 │  bge-m3 and the reranker in this process,  │        │
            │                 │     or model servers over HTTP; Gemini     │        │
            │                 └────────────────────────────────────────────┘        │
            ▼                                                                       ▼
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                 PostgreSQL 16 + pgvector                                 │
│                  read-only login; the as-of date is part of every query                  │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

**How to read this diagram**

1. All ways in lead to one function, `ask()`. It receives the question, the as-of date and the name of a configuration, and returns a status, a text and citations. Because there is one entry, the API, the evaluation and the tests all exercise the same code.
2. The configuration tells `ask()` which version of each stage to use.
3. What happens in every part is collected and written as one trace line when the answer is ready, also when an error stops the question.
4. The router passes a question about a reported figure, with the companies it found, to the numbers lane.
5. It passes a question with several steps to the agent lane.
6. It passes a question about a filing's content to the text lane.
7. The agent asks the numbers lane for figures and gets exact values with sources. In the other direction, the numbers lane hands over a question that needs a calculation, once at most.
8. The agent asks the text lane for passages. If the LLM fails during agent work, the question goes to the text lane instead.
9. The agent sends its prompts to the LLM through the gateway.
10. The text lane uses the gateway for vectors, for reranking and for writing.
11. The gateway sends each request to the model that the settings name, in this process or over HTTP. No other code talks to a model.
12. The numbers lane reads facts, calendars and the metric registry.
13. The text lane reads chunks and vectors.

> **Good practice.** *Evaluate the path that users take.* The API and the evaluation should run the same code. A separate script for testing slowly drifts away from the real system, and then its scores describe something that nobody uses.
>
> In an interview: "My evaluation runs the same code as my API, so a score belongs to the product and not to a copy of it."

**The four outcomes.** Every question ends with exactly one status:

| Status | Meaning | Example |
|---|---|---|
| `answered` | An answer with sources | Apple's fiscal 2025 revenue |
| `abstained` | In scope, but the sources do not support an answer | JPMorgan's gross profit: a bank does not report one |
| `refused` | Out of scope | A share price |
| `clarify` | A detail is missing, and the user is asked for it | "Revenue in Q3 2024": fiscal or calendar quarter? |

**Where the code is.** All paths are under `backend/src/us_rag/`.

| Part | Code | LLD |
|---|---|---|
| Entry and router | `query/ask.py`, `query/router.py` | [Answering](lld/answering.md) |
| Numbers lane | `query/numbers.py`, `query/metrics.py` | [Numbers engine](lld/numbers_engine.md) |
| Text lane | `query/stages/` | [Retrieval](lld/retrieval.md), [Answering](lld/answering.md) |
| Agent lane | `agent/` | [Agent lane](lld/agent_lane.md) |
| Graph example | `graph/` | [Graph example](lld/graph_example.md) |
| Model gateway | `models/` | [Model gateway](lld/model_gateway.md) |
| API and MCP server | `serve/` | [API and MCP](lld/api_and_mcp.md) |
| Configurations, settings, traces, prompts | `configurations.py`, `settings.py`, `trace.py`, `prompts/` | [Configurations and tracing](lld/configurations_and_tracing.md) |
| Evaluation | `eval/` | [Testing and evaluation](lld/testing_and_evaluation.md) |
| Loading and indexing | `ingest/` | [Ingestion](lld/ingestion.md) |
| Database | `store/`, `backend/db/migrations/` | [Data model](lld/data_model.md) |

---

## 8. Component design

Each part below answers the same questions: what it is for, how it works, which choice was made and why. Section 11 compares the technologies in more depth.

### 8.1 API

**What it is for.** An **API** is a door for other programs. Ours takes a question over HTTP, the protocol of the web, and returns the answer as JSON, a common text format for data.

| Endpoint | Purpose |
|---|---|
| `POST /query` | Takes a question of at most 2,000 characters, an as-of date and, optionally, a configuration name. Returns the status, lane, text, citations and reason, and the trace if asked for. The exact values behind a figure have no field of their own; they are in the trace |
| `GET /health` | Reports whether the database, the chunk set and the models answer |

**How it works.** The API is thin: it checks the request, calls `ask()` and formats the reply. It holds no logic of its own, so an answer is the same whether it comes through the API or from Python.

- All four outcomes are normal replies (HTTP code 200). A refusal is a correct result, not an error.
- Real errors have their own codes: an unknown configuration (400), a request that is too large (413) or badly formed (422), and a model, database or chunk set that is not available (503).
- An error in the outside world never shows internal addresses, file paths or keys.
- A draft that the check rejected is not included in a returned trace, because it may contain an invented figure.
- It listens on `127.0.0.1:8000`, which means this machine only. It has no login.

**A container image** exists as well: a package with the program and all it needs, about 247 MB. It contains no model, so it reaches the embedder over HTTP. Until a chunk set has been built through a model server, the container answers number questions and reports `not_ready` for text questions.

**Choice.** FastAPI, a Python web framework. See 11.10. Details: LLD, [API and MCP](lld/api_and_mcp.md).

### 8.2 Router

**What it is for.** The router reads the question and picks the lane. It also finds the companies named, which later limits every search to those companies.

**How it works.** By default it uses ordered rules: patterns of words, tried one after the other. The first rule that fits decides.

```text
              question + as-of date
                       │ 1  find the companies named
                       ▼
  ┌─────────────────────────────────────────┐
  │              Out of scope?              │
  │      CUSIP, share price, analysts,      │──── yes ───► REFUSE, with the reason
  │    earnings call, figures by country    │
  └─────────────────────────────────────────┘
                       │ no
                       ▼
  ┌─────────────────────────────────────────┐
  │        A company we do not cover?       │──── yes ───► ASK BACK, or refuse if alone
  │       "Compare Apple and Netflix"       │
  └─────────────────────────────────────────┘
                       │ no
                       ▼
  ┌─────────────────────────────────────────┐
  │              Several steps?             │
  │   why + a figure, growth, difference,   │──── yes ───► AGENT (only if switched on)
  │     two companies compared in words     │
  └─────────────────────────────────────────┘
                       │ no
                       ▼
  ┌─────────────────────────────────────────┐
  │        About what a filing says?        │──── yes ───► TEXT LANE
  │    risk, strategy, describe, disclose   │
  └─────────────────────────────────────────┘
                       │ no
                       ▼
  ┌─────────────────────────────────────────┐
  │     About suppliers or competitors?     │──── yes ───► GRAPH if on, else refuse
  └─────────────────────────────────────────┘
                       │ no
                       ▼
  ┌─────────────────────────────────────────┐
  │       Can it be read in two ways?       │──── yes ───► ASK BACK
  │      "Q3 2024": fiscal or calendar?     │
  └─────────────────────────────────────────┘
                       │ no
                       ▼
  ┌─────────────────────────────────────────┐
  │    Not the company's reported total?    │──── yes ───► TEXT LANE
  │    "iPhone revenue", "excluding ..."    │
  └─────────────────────────────────────────┘
                       │ no
                       ▼
  ┌─────────────────────────────────────────┐
  │         A metric and a company?         │──── yes ───► NUMBERS LANE
  └─────────────────────────────────────────┘
                       │ no
                       ▼
      TEXT LANE (or AGENT, if it is switched on)
```

**How to read this diagram**

- Arrow 1: before any rule, code finds company names and tickers in the question. A ticker such as `CAT` counts only in capitals, so that "cat" stays an animal.
- Arrows `no`: the question then falls from box to box.
- Arrows `yes`: the first box that fits decides, and the arrow to the right shows where the question goes.
- The last arrow: a question that no box recognises goes to the text lane, which can search for anything. With the agent on, it goes to the agent.

The reason for the decision is written to the trace. The drawing leaves out two details: with the graph on, clear relationship questions are recognised before the rule about companies we do not cover; and questions about what was announced or known by a date go to the text lane.

**What counts as simple.** A question is simple when one lane can answer it in one step.

| Question | Class | Lane |
|---|---|---|
| "What was Apple's total net sales for fiscal year 2025?" | Company, metric, period, nothing else | Numbers |
| "Compare Apple's and Microsoft's total revenue for fiscal year 2025." | One metric, one period, two companies | Numbers |
| "What risks did Microsoft disclose related to artificial intelligence?" | What a filing says | Text |
| "What was Apple's iPhone revenue?" | A product, not the company's total | Text |
| "Why did Apple's gross margin change?" | A number and an explanation | Agent, if on |
| "How fast did NVIDIA's revenue grow in fiscal 2025?" | A calculation over two numbers | Agent, if on |
| "How did Apple's revenue compare with Microsoft's in fiscal 2025?" | A figure compared across companies or periods | Agent, if on; otherwise Numbers, which gives both figures and no difference |
| "What was Apple's Q3 2024 revenue?" | Fiscal or calendar quarter? | Asks back |
| "What is Apple's CUSIP number?" | Not stored | Refuses |

**Why the test for several steps comes before the test for ambiguity.** "Why did Apple's margin fall?" names no period. Tested for ambiguity first, it would only earn a question back. The agent can work with it, but has to state the periods it used, or ask for them.

**Why products go to the text lane.** The facts table holds figures for the whole company. Answering "iPhone revenue" with Apple's total would be a wrong answer with a correct source, which is the most dangerous kind.

**Choice: rules, with a model router as an option.** Rules cost nothing, take no time, and every decision can be read. Their weakness is wording that nobody foresaw. The second version, `model`, lets an LLM name the lane. Companies are still found by code, the two guards for number questions still apply, and an unusable reply falls back to the rules. It needs an LLM and has not been measured. See [ADR-0014](adr/ADR-0014-rule-based-router.md). Details: LLD, [Answering](lld/answering.md).

> **Good practice.** *Rules before a model.* Start with the simplest method that can be read and tested, and bring in a model when measurements show where it fails. Starting with the model adds cost and waiting time to every question, and there is no baseline that shows whether it earns them.
>
> In an interview: "My router uses rules. A model router is built as an option, and it has to beat the rules in a measurement before it becomes the default."

### 8.3 Numbers lane

**What it is for.** It answers "What was X's revenue in fiscal 2025?" with the exact figure and its filing. No model takes part at any point.

```text
 question
    │ 1
    ▼
 ┌────────────────────────┐       ┌────────────────────────┐       ┌───────────────────────┐
 │ Account for every word │── 2 ─►│   Look up the dates    │── 3 ─►│   Look up the tag     │
 │ companies, metrics,    │       │   of each period       │       │   for each metric     │
 │ periods, harmless rest │       │   (fiscal_calendars)   │       │   (metric registry)   │
 └────────────────────────┘       └────────────────────────┘       └───────────────────────┘
    │                                                                          │ 4
    │ 7                                                                        ▼
    ▼                             ┌────────────────────────┐       ┌───────────────────────┐
 decline with a reason,           │   Verify, then write   │       │   Read the fact       │
 or hand to the agent    ◄─ 6 ────│   the sentence         │◄─ 5 ──│   known on the date   │
                                  │   (fixed wording)      │       │   (facts)             │
                                  └────────────────────────┘       └───────────────────────┘
                                              │ 8
                                              ▼
                                   exact figure + its filing
```

**How to read this diagram**

1. The question arrives with the as-of date and the companies the router found.
2. Every word is sorted: company, metric, period, or a word known to be harmless. The periods go on to the calendar.
3. The calendar table returns the first and last day of each period. The metrics go on to the registry.
4. The **metric registry** is a list, written by an AI agent from the loaded facts and not yet checked by a second one, that says which SEC tag means "revenue" for which company. The tag, the dates and the as-of date go to the facts table.
5. The matching fact comes back with its filing: the newest version that was public on the as-of date.
6. If no fact fits exactly, the lane declines and says why.
7. If a word is left over that the lane does not know, or the question needs a calculation, the lane declines as well, or hands the question to the agent.
8. The verified figure is put into a fixed sentence by code, for example "$416,161 million", with its source.

**The rules that matter most**

- **Every word must be accounted for.** One unknown word is enough to withhold the plain figure, because that word may change what is asked ("excluding", "adjusted"). A list of *dangerous* words would never be complete. With a list of *harmless* words, a gap costs an answer instead of producing a wrong one.
- **Net sales is not revenue.** Where the tagged facts hold only revenue (Costco, Deere, Caterpillar), a question about net sales is declined.
- **A period is found by its dates, not by its label.** A quarter and the year to date can end on the same day, so the first day is compared too. "The 13 weeks ended June 28, 2025" is recognised as Apple's third quarter of fiscal 2025.
- **A fourth quarter is calculated by code**: NVIDIA's fiscal 2025 revenue of $130,497 million minus $26,044, $30,040 and $35,082 million gives $39,331 million. All four inputs are cited. Earnings per share cannot be subtracted like this, so it is declined.
- **Gross margin is calculated by code** and cites both inputs. JPMorgan has no gross profit, as a bank, and the lane says so.
- **Growth is not calculated here.** With the agent available, the question goes there; otherwise the lane answers that it needs a calculation.
- **A quarter of cash flow is calculated from two filed totals.** Companies report operating cash flow and capital expenditure as totals since the start of the fiscal year. The third quarter is therefore nine months minus six months. The answer says "calculated, not filed", shows both totals and cites both ([ADR-0026](adr/ADR-0026-quarterly-cash-flow-by-subtraction.md)). For Apple's third quarter of fiscal 2025, operating cash flow is $81,754 million minus $53,887 million, which is $27,867 million. If a filing gives the quarter alone, that figure is used. If only one of the two totals was later restated, the lane declines, because the difference would mix two bases.

**Alternative turned down: let an LLM write the database query (text-to-SQL).** It is flexible, but a query that is slightly wrong still returns a figure. Fixed lookups can answer less, and what they answer is right. Details: LLD, [Numbers engine](lld/numbers_engine.md).

> **Good practice.** *Structured questions go to structured data.* A language model predicts likely text; it does not look a figure up. A wrong figure therefore reads as fluently as a right one. Where a table holds the figure, a query that can be repeated should fetch it, and plain RAG over text should not.
>
> In an interview: "A question about a reported figure is a database lookup in my system, with the filing as its source. No model takes part."

### 8.4 Text lane

**What it is for.** It answers from the words of the filings. It works in six stages. Each stage has a fixed input and output, so one version can be exchanged without touching the others.

```text
  question, as-of date, companies
                  │ 1
                  ▼
┌─────────────────────────────────────┐                     ┌──────────────────────────────┐
│              1  REWRITE             │◄──────── 8 ────────►│             LLM              │
│       make better search texts      │                     │    (only if switched on)     │
└─────────────────────────────────────┘                     └──────────────────────────────┘
                  │ 2
                  ▼
┌─────────────────────────────────────┐                     ┌──────────────────────────────┐
│              2  SEARCH              │◄──────── 9 ────────►│   Embedder and PostgreSQL    │
│  by meaning and by words, then fuse │                     │  as-of date in every query   │
└─────────────────────────────────────┘                     └──────────────────────────────┘
                  │ 3
                  ▼
┌─────────────────────────────────────┐                     ┌──────────────────────────────┐
│              3  RERANK              │◄──────── 10 ───────►│           Reranker           │
│  re-read the best 20, reorder them  │                     │    (only if switched on)     │
└─────────────────────────────────────┘                     └──────────────────────────────┘
                  │ 4
                  ▼
┌─────────────────────────────────────┐                     ┌──────────────────────────────┐
│              4  CONTEXT             │◄──────── 11 ───────►│          PostgreSQL          │
│ keep the best 8 that fit the budget │                     │(larger parent passages only) │
└─────────────────────────────────────┘                     └──────────────────────────────┘
                  │ 5
                  ▼
┌─────────────────────────────────────┐                     ┌──────────────────────────────┐
│             5  GENERATE             │◄──────── 12 ───────►│             LLM              │
│    write an answer with citations   │◄─────┐              │  (none: show the passages)   │
└─────────────────────────────────────┘      │              └──────────────────────────────┘
                  │ 6                        │
                  ▼                          │ 14  one retry
┌─────────────────────────────────────┐      │              ┌──────────────────────────────┐
│               6  CHECK              │◄─────│── 13 ───────►│             LLM              │
│    citations and numbers, by code   │──────┘              │    (optional claim check)    │
└─────────────────────────────────────┘                     └──────────────────────────────┘
                  │ 7
                  ▼
      answer, or abstain with the reason
```

**How to read this diagram**

1. The question enters with its as-of date and the companies found by the router.
2. One or more search texts go to the search stage.
3. Up to 20 candidate chunks move on, best first.
4. The same candidates move on, possibly in a better order.
5. The passages chosen for the answer move on: at most 8, within a budget of 6,000 tokens. A **token** is the piece of text a model reads, roughly three quarters of an English word.
6. A draft answer moves on, in which each sentence names its passage with a label such as `[p2]`.
7. The checked answer leaves, with labels replaced by real filings. If the draft failed twice, the lane abstains and gives the reason.
8. The rewrite stage asks the LLM for other wordings, if a version that needs it is on.
9. The search stage gets a vector for the search text, and sends queries to the database.
10. The rerank stage gets one score per candidate, if it is on.
11. The context stage reads larger passages around small chunks, in one version.
12. The generate stage sends the question and the passages, and gets a draft. Without an LLM it presents the passages themselves.
13. The check stage can ask the LLM whether the passages support each claim, in one version.
14. If the check fails, the reasons go back, and the LLM may try once more.

**Versions of each stage.** The first one listed is the default, used by the configuration `today`.

| Stage | Versions |
|---|---|
| 1 Rewrite | `off`, `multi_query`, `multi_query_checked`, `hyde`, `decompose` |
| 2 Search | meaning: `on` or `off`; keyword: `all_words`, `any_words`, `learned_sparse`, `off` |
| 3 Rerank | `off`, `cross_encoder` |
| 4 Context | `top_results`, `parent_expansion`, `dedup` |
| 5 Generate | `written`, `passages` |
| 6 Check | `standard`, `with_groundedness` |

#### 8.4.1 Stage 1: Rewrite

**The problem.** Users and filings use different words. A user asks about "chip shortages"; a filing writes "constraints in the supply of semiconductors".

| Version | What it does | Needs an LLM |
|---|---|---|
| `off` | Searches with the question as it is | No |
| `multi_query` | Also searches with up to three other wordings, written by an LLM | Yes |
| `multi_query_checked` | The same, but code throws away a wording that names a year the question does not | Yes |
| `hyde` | Lets an LLM write an imagined answer, and searches by meaning with that too. An answer often resembles the wanted passage more than a question does. HyDE stands for hypothetical document embeddings | Yes |
| `decompose` | Runs one search for each company named, when there are two or more | No |

The imagined answer is used only as a search text. It is never shown and never counts as a source. The original question is always searched too, except in `decompose`, where one question per company replaces it.

> **Good practice.** *Keep the original question in the search.* A new wording can ask something slightly different, which is called **query drift**. The search then answers the wrong question very well. With the original in the list, a bad rewrite adds noise but cannot replace the question.
>
> In an interview: "Wordings that a model writes are added to the original question and never replace it, so a bad one can do only limited harm."

`decompose` works without an LLM because the router already knows the companies. In a joint search, one company can fill the whole list; separate searches give each company its places.

#### 8.4.2 Stage 2: Search

**The problem.** Find the 20 best chunks out of thousands, for the right companies and never from after the as-of date.

```text
                          ┌──────────────────────────────────────┐
                          │     One search text (or several)     │
                          │       + as-of date + companies       │
                          └──────────────────────────────────────┘
                                 │ 1                      │ 2
                                 ▼                        ▼
    ┌──────────────────────────────────────┐    ┌──────────────────────────────────────┐
    │      SEARCH BY MEANING (dense)       │    │      SEARCH BY WORDS (keyword)       │
    │   bge-m3 vectors, cosine distance    │    │all_words, any_words or learned_sparse│
    │        the 50 nearest chunks         │    │          the 50 best chunks          │
    └──────────────────────────────────────┘    └──────────────────────────────────────┘
                                 │ 3                      │ 4
                                 ▼                        ▼
                          ┌──────────────────────────────────────┐
                          │        RECIPROCAL RANK FUSION        │
                          │  score = sum of 1 / (60 + position)  │
                          └──────────────────────────────────────┘
                                             │ 5
                                             ▼
                          ┌──────────────────────────────────────┐
                          │     One list: the best 20 chunks     │
                          │    with text, filing and section     │
                          └──────────────────────────────────────┘
```

**How to read this diagram**

1. The text goes to the search by meaning. The embedder turns it into a vector, and the database returns the 50 chunks whose vectors are closest.
2. The same text goes to the search by words, which returns the 50 best chunks by matching words.
3. The first ranked list goes to the fusion.
4. The second ranked list goes to the fusion. With several search texts there are more lists, and all are treated alike.
5. The fused list is cut to 20 and leaves with the text, filing and section of each chunk.

**Why two searches.** Search by meaning finds "liquidity risk" when you ask about "running out of cash". It is weak on exact names and codes. Search by words is the opposite. Together they are called **hybrid search**.

**How search by meaning works.** The embedder `bge-m3` turns any text into 1,024 numbers. Texts with similar meaning get similar numbers. Closeness is measured by the angle between two vectors (**cosine distance**).

**The three versions of keyword search**

| Version | Rule | What we saw |
|---|---|---|
| `all_words` | A chunk must contain every important word of the question | Finds anything at all for only 4 of the 26 hand-written questions and 1 of 60 generated ones: a full question rarely fits into one chunk |
| `any_words` | A chunk needs some of the words. Those with the most different words come first | Finds chunks for every question |
| `learned_sparse` | The embedder also gives each word a weight, so that "tariffs" counts more than "company". Chunks are compared by these weights | Finds chunks for every question. The chunk set `standard` has the weights |

> **Good practice.** *Count how often each part contributes.* Our default is called hybrid, and for 59 of 60 questions its word search returned an empty list. No error showed it, because search by meaning always finds something and the answers looked normal. The traces showed it, since they record which search found each chunk.
>
> In an interview: "Our hybrid search was plain vector search in 59 of 60 cases, and nothing failed. Since then I look at the share of questions to which each part contributes, not only at the final score."

**How the lists are combined.** The two searches score on scales that cannot be compared. **Reciprocal rank fusion (RRF)** ignores the scores and uses only positions. A chunk earns 1 / (60 + position) from each list, and the sums decide:

| Chunk | By meaning | By words | Sum |
|---|---|---|---|
| A | 1st: 1/61 = 0.0164 | not found | 0.0164 |
| B | 3rd: 1/63 = 0.0159 | 2nd: 1/62 = 0.0161 | **0.0320** |

B wins, because two different methods agree on it. The constant 60 keeps the first place from dominating.

**Filters belong inside the query.** The as-of date and the companies are conditions of the SQL query itself, in every search.

> **Good practice.** *Filter in the search, not afterwards.* Filtering the finished list, called **post-filtering**, is dangerous, because a future chunk could slip through. It is also wasteful: chunks of the wrong companies can fill the 50 places, and few or none are left when they are removed.
>
> In an interview: "Date and company are conditions of the search itself. So the places go to the right companies, and nothing from the future can enter."

**A trap we met: a vector index and a filter.** The index type **HNSW** links each vector to its neighbours and walks along these links, which is much faster than comparing with every vector. But it applies filters after the walk. Forced to use the index with an Apple-only filter, it returned 0 to 5 of the 50 wanted chunks. Two settings fix this: a wider walk (`ef_search = 200`) and a walk that continues until enough rows are found (`iterative_scan`). With them all 50 came back. At today's size the database usually chooses to compare with every vector anyway, which is exact.

#### 8.4.3 Stage 3: Rerank

**The problem.** Search compares a question and a chunk that were turned into numbers separately. Fine differences get lost.

**How it works.** A **cross-encoder** reads the question and one chunk together, and gives the pair a score. This is more careful and much slower, so it is applied only to the 20 candidates that search already found. All 20 are returned in the new order. It always scores against the original question, not a rewritten one.

> **Good practice.** *Retrieve, then rerank.* The first search is fast and should miss nothing; the slow model then only has to sort a short list. Reading every chunk with the slow model would take far too long. And a reranker cannot rescue a chunk that the first search missed, so look at the first search before you blame the reranker.
>
> In an interview: "I search wide with a cheap method and rerank narrow with an expensive one: first recall, then precision."

**A detail that matters.** A pair longer than 2,048 tokens is an error, never cut in silence. A cut chunk would be judged on its first part only, and nobody would notice.

**Choice.** `bge-reranker-v2-m3`, off by default. On the laptop it is very slow: in the measured run it took 45 seconds for the middle question. Section 12.5 shows what it gained.

#### 8.4.4 Stage 4: Context

**The problem.** An LLM reads a limited amount, and unhelpful text distracts it. This stage decides what it gets to see: its **context**.

| Version | What it does |
|---|---|
| `top_results` | Takes chunks in order, while they fit: at most 8, at most 6,000 tokens. A chunk that does not fit is skipped, never cut |
| `parent_expansion` | Searches small chunks of 200 tokens, then hands on the parent passage of 1,000 tokens around each. If two small chunks share a parent, it is used once |
| `dedup` | Leaves out a chunk that repeats one already chosen |

**Why chunks are never cut.** M0 kept only the first 1,500 characters of each passage. The sentence with the answer could be in the missing part.

> **Good practice.** *A token budget for the context.* Hand over a few good passages within a fixed size, not everything that the model can read. More text costs more and takes longer. Models also tend to overlook facts in the middle of a long input, an effect known as **lost in the middle**.
>
> In an interview: "I give the writer at most eight passages, and I measure whether the answering sentence is among them."

**Why `dedup` also looks at the numbers.** Two years of the same table share nearly all their words and differ in the figures. A chunk is therefore dropped only if at least 80% of its word sequences **and** every one of its numbers occur in a chosen chunk of the same company. By words alone, 20,539 pairs of chunks would count as repeats; with the condition on numbers it is 4,545.

#### 8.4.5 Stage 5: Generate

**What it does.** The LLM receives the question, the numbered passages and strict instructions: use only these passages, name the passage after each statement, write at most six sentences, and reply `NOT_IN_SOURCES` if the answer is not there.

**Citations are the writer's own.** The LLM writes labels such as `[p2]`, and code replaces them by the real filing and section.

> **Good practice.** *Cite by label, and let code write the source.* A model that types a filing number itself can invent one, and an invented number looks real. A label is either on the list of supplied passages or it is not, and code can tell.
>
> In an interview: "The model never types a filing number. It points at a passage, and code turns that into the filing and section."

**Without an LLM,** or with the version `passages`, the three best passages are shown with their sources, and the reason says so. This is less convenient, and still honest.

#### 8.4.6 Stage 6: Check

**The problem.** Instructions to an LLM are requests. A check by code is a guarantee, within limits that should be known.

| The check (`standard`) makes sure that | Example of what it stops |
|---|---|
| The draft is complete | A reply cut off at the length limit |
| Every citation points to a supplied passage | `[p9]` when there were 8 passages |
| Every figure stands in a passage that the answer cites, with the same digits | An invented percentage |
| The scale is the same: "million" needs "million" beside the figure or in the note of its table | "$416,161 billion" from a table in millions |
| Quantities in words are checked too | "about five billion" |
| The currency is the same | Euros from a table in dollars |

On failure, the LLM gets the reasons and one more try. If it fails again, the lane abstains. A wrong draft is never shown.

**What it cannot see.** The code does not know what a figure refers to, which of the cited passages it comes from, or whether something rose or fell. "Net income was 416,161 million" passes if a cited passage contains that figure, although it is revenue. For this there is a second version, `with_groundedness`: after the code check has passed, an LLM is asked whether the passages support each claim. It can only make the result stricter. If it fails to reply, the code check stands and the answer is marked `groundedness_not_checked`.

**How often is the check itself wrong?** Two tests were made with sentences and tables from the loaded filings. When 24,093 sentences were checked against the passage they came from, 3 were wrongly rejected. Scale words are harder: many chunks were cut from a table without its note "(in millions)". At first a correct scale word was rejected in 27.8% of the cases for the `standard` chunks and 52.1% for the `small` ones. Since the check looks above the chunk, as described next, it is 2.8% and 2.9%. A wrong scale word was accepted in 0.5% of the cases, measured before that change.

> **Good practice.** *Test the guard in both directions.* A check can fail in two ways: it stops a right answer (a **false reject**), or it lets a wrong one through (a **false accept**). If only the second is counted, a check that refuses nearly everything looks perfect.
>
> In an interview: "I measured my number check on text that I knew to be right as well as on wrong scale words, and I quote both rates."

**Looking for the note above the chunk.** If a cited passage holds the figure without a scale, the check reads the text above it in the same section of the same filing. It accepts "million" if the note of the same table says so, or if the section states one scale for all its amounts. The search ends where the table can no longer be the same one. Rows that count things, such as employees or stores, are never read as money. One gap is known: a percentage in a table of money can pass as an amount, so a cell of 40 percent could support "$40 million".

Details of stages 1 to 4: LLD, [Retrieval](lld/retrieval.md). Of 5 and 6: LLD, [Answering](lld/answering.md).

### 8.5 Agent lane

**What it is for.** Some questions need several steps: "How did Apple's gross margin change, and why?" needs two figures, a subtraction and a search. An **agent** is an LLM that chooses the next step itself, looks at the result, and goes on until it can answer.

**It is off by default.** It runs only if the configuration switches it on, the setting `AGENT_ENABLED` allows it, and an LLM is available.

```text
    question (from the router or the numbers lane)
                 │ 1
                 ▼
   ┌──────────────────────────────┐                    ┌─────────────────────────────────┐
   │    AGENT LOOP (our code)     │──────── 2 ────────►│               LLM               │
┌──┤ counts the steps, holds the  │                    │  reads the question and results │
│  │  as-of date and all results  │◄─────── 3 ─────────│ replies with ONE action, as JSON│
│  └──────────────────────────────┘                    └─────────────────────────────────┘
│           │ 4          ▲
│           ▼            │ 5
│  ┌──────────────────────────────┐                    ┌─────────────────────────────────┐
│  │    FIVE TOOLS (our code)     │                    │      NUMBERS LANE'S ENGINE      │
│  │        lookup_metric         │◄─────── 6 ────────►│ exact values with their filings │
│  │          get_series          │                    └─────────────────────────────────┘
│  │       compare_metrics        │                    ┌─────────────────────────────────┐
│  │        search_filings        │◄─────── 7 ────────►│     TEXT LANE, stages 1 to 4    │
│  │          calculate           │                    │   passages with their filings   │
│  └──────────────────────────────┘                    └─────────────────────────────────┘
│ 8
│  ┌──────────────────────────────────────────────────┐
│  │              FINAL CHECK (our code)              │
└─►│  every figure must match a source cited in the   │── 9 ──► answer, or abstain
   │     same sentence; every citation must exist     │         after one more try
   └──────────────────────────────────────────────────┘
```

**How to read this diagram**

1. The question comes from the router, or from the numbers lane when it finds that a calculation is needed.
2. Our code sends the LLM the question, the list of tools and all results so far.
3. The LLM replies with one action, written as a small JSON object, for example `{"action": "get_series", ...}`.
4. Our code checks the action, adds the as-of date and runs the tool.
5. The result comes back with a short name: `r1`, `r2` for figures, `p1`, `p2` for passages. Steps 2 to 5 repeat.
6. Tools for figures use the same engine as the numbers lane.
7. The search tool uses stages 1 to 4 of the text lane, with the versions of the present configuration.
8. When the LLM replies `finish`, its text goes to the final check.
9. If every figure and citation holds, the answer leaves. If not, the LLM gets one more try, and then the lane abstains.

**The five tools**

| Tool | Returns |
|---|---|
| `lookup_metric` | One figure for one company and period |
| `get_series` | One metric over the last 2 to 5 periods |
| `compare_metrics` | One metric for several companies |
| `search_filings` | Passages from the text lane |
| `calculate` | Difference, percent change, ratio or growth rate of two earlier results |

Two more replies are possible: `finish` with the answer, and `clarify` with a question to the user.

**The guards**

- **The LLM cannot calculate, and cannot supply a number for a calculation.** `calculate` accepts only names of results, such as `r1` and `r2`.
- **It cannot move the date.** Code adds the as-of date. An action that names a date itself is refused.
- **It is bounded.** Six replies by default. An unreadable reply costs one of them. A call that was already made is not run again.
- **It cannot mistake a total for a part.** For questions about a product or segment, the tools for figures are withheld, because they return company totals.
- **It cannot exchange similar metrics.** If the question says net sales, a lookup of revenue is refused, unless the company's filing has one line for both.
- **Every figure must match a source cited in the same sentence.** Exact results may be rounded, correctly and to at least two significant digits: "$130.5 billion" for 130,497 million. Figures quoted from a passage must match exactly. "Fell" beside a calculated rise is refused.
- **A cited calculation stands for its inputs.** "Grew 114.2%, from $60.92 billion to $130.50 billion [r3]" is accepted, because `r3` was calculated from exactly these two. The same holds for a quarter of cash flow and its two filed totals, if the sentence says which is the running total.
- **The company, period and metric must fit.** If the sentence says "Microsoft" and the figure is Apple's, the draft is refused; the same holds for the wrong year or the wrong metric. The check compares what the sentence names with what the result is about. It reads patterns of words, not meaning: a sentence that names no company gives it nothing to compare.
- **A question back to the user holds no figures** except years and periods. A figure there would look confirmed by us.

> **Good practice.** *Bound the agent.* Give it few tools, check each argument in code, and limit its steps. An agent without limits can run in circles and spend money, or feed an invented number into a correct calculation, and the final text shows neither.
>
> In an interview: "The model chooses the next step. Code owns the date, the numbers and the number of steps."

**What has been tried.** The loop is tested with scripted replies. It has met a real LLM, Gemini, in a few trials. In the first, the calculated growth of NVIDIA's revenue, 114.2%, was right, and our own check refused the answer twice. The rule about calculations above is the correction. With it, the same question was answered, with sources, in three steps and 4.7 seconds. That was before the rule about company, period and metric and the newest version of the instructions; no real LLM has met those two. There is no results row for the agent.

**Choice: our own loop and our own JSON format,** instead of a framework or the tool-calling feature of a provider. See 11.12. Details: LLD, [Agent lane](lld/agent_lane.md).

### 8.6 Tools and MCP server

**MCP**, the Model Context Protocol, is a common standard for offering tools to LLM applications, like one plug that fits many devices. Our MCP server offers the same five tools to any application that speaks it.

- The as-of date is a required input of every tool, so nobody gets today's knowledge by accident.
- Every tool only reads.
- Results are not remembered between calls. `calculate` therefore takes two complete lookups instead of names such as `r1`.
- Each call leaves a trace.
- It runs as a program on the same machine and talks over standard input and output, without a network port.

> **Good practice.** *No default for a critical input.* If forgetting an input would give a wrong answer without any sign, make the input required. A tool that quietly used today's date would answer questions about the past with hindsight, and no error would show it.
>
> In an interview: "The as-of date has no default in my tools. Forgetting it gives an error, not a wrong answer."

**Why it is useful.** Each new client of the API needs its own code. An MCP application can use the tools at once. Nothing inside the system depends on it. Details: LLD, [API and MCP](lld/api_and_mcp.md).

### 8.7 GraphRAG example

**The idea.** A **graph** stores things as points and relationships as lines between them. It suits questions about connections: who competes with whom, who supplies whom. This is a small example, off by default.

```text
 BUILD, by hand, with an LLM
 passage of a filing ─1─► LLM proposes links ─2─► code checks each quote ─3─► graph tables
                                                                                   │
 ANSWER, without an LLM                                                            │ 4
 question ─────5────► companies and relation ─────► follow the links ◄─────────────┘
                                                            │ 6
                                                            ▼
                                             names + quoted sentences + filings
```

**How to read this diagram**

1. A passage that seems to name other companies goes to an LLM, once, while building.
2. The LLM proposes links: two names, a relation, and the sentence that states it.
3. Code keeps a link only if that sentence stands in the passage word for word, names the company and contains no figures.
4. When a question is asked, only links public on the as-of date are visible.
5. Code finds the companies and the relation in the question. No LLM is used.
6. The names leave with the quoted sentences and their filings.

**What it holds.** 129 links between 106 companies, from 11 passages of 7 filings: 115 competitor links and 14 supplier links.

**What we learned.** Four questions of the main question set, F29 to F32, were written for a graph. They cannot be answered, because the filings do not name those suppliers and customers. A graph is only as good as what its documents state. Four other questions, which the links can answer, form a small set of their own.

**Choice: two PostgreSQL tables instead of a graph database** such as Neo4j. With 129 links, a second system would add work and no benefit. Details: LLD, [Graph example](lld/graph_example.md).

### 8.8 Model gateway

**What it is for.** All contact with models goes through one place. The rest of the code asks for "a vector" or "a text" and does not know which model answers, or where it runs.

```text
┌──────────────────────────┐    ┌──────────────────────────┐    ┌──────────────────────────┐
│       Search stage       │    │       Rerank stage       │    │Rewrite, generate, check, │
│    and index building    │    │                          │    │   agent, model router,   │
│                          │    │                          │    │     graph extraction     │
└──────────────────────────┘    └──────────────────────────┘    └──────────────────────────┘
             ▲                               ▲                               ▲
             │ 1                             │ 2                             │ 3
             ▼                               ▼                               ▼
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                      MODEL GATEWAY                                       │
│                                                                                          │
│   Embedder interface             Reranker interface             LLM interface            │
│   - in this process              - in this process              - OpenAI-compatible      │
│   - HTTP server                  - HTTP server                  - Gemini                 │
│   - stand-in for tests           - stand-in for tests           - stand-in for tests     │
└──────────────────────────────────────────────────────────────────────────────────────────┘
             ▲                               ▲                      ▲               ▲
             │ 4                             │ 5                    │ 6             │ 7
             ▼                               ▼                      ▼               ▼
┌──────────────────────────┐    ┌─────────────────────────┐  ┌─────────────┐ ┌─────────────┐
│          bge-m3          │    │    bge-reranker-v2-m3   │  │  LLM server │ │  Gemini API │
│   this process today;    │    │   this process today;   │  │ (not hosted │ │   (Google)  │
│      or a server         │    │      or a server        │  │     yet)    │ │             │
└──────────────────────────┘    └─────────────────────────┘  └─────────────┘ └─────────────┘
```

**How to read this diagram**

1. The search stage and the index builder send texts and get vectors, and word weights if asked.
2. The rerank stage sends the question with a list of passages and gets one score for each.
3. Everything that needs written text sends a prompt and gets a reply with its token counts.
4. The settings decide where the embedder runs. By default it is this process.
5. The same holds for the reranker. By default there is none; it is switched on by the settings and a configuration.
6. An LLM on a server is reached in the format OpenAI made common. Most server programs understand it. No server has been connected so far.
7. Gemini is reached through Google's interface. It becomes the working LLM only if the settings say so. The judge does not pass through the gateway: it is an agent that works on files (12.4).

**The rules**

- **Stand-ins.** For tests each interface has a stand-in: a small program that returns predictable results. All automatic tests run without a real model.
- **An embedder has an identity**: its name, how it runs and its input limit. Every chunk set records it. Vectors from two identities are never compared, because closeness between them means nothing.
- **Every failure has a type**: unreachable, too slow, quota used up, or an unusable reply. The caller decides what to do (section 17). A request is not repeated in silence.
- **Too long is an error.** Our own server refuses a long text instead of cutting it.
- **One real model process at a time** on the laptop with 8 GB. A lock file stops a second one.
- **A Gemini key alone never makes Gemini the working LLM.** That would send texts to an outside service without anyone having chosen it.

> **Good practice.** *One gateway for all models.* Models change often, so one place in the code should know their names, addresses and formats. If calls are spread through the code, each change means a hunt through many files, and most tests need a real model.
>
> In an interview: "I change a model in the settings, not in the code, and my automatic tests run on stand-ins behind the same interface."

**Our own model server.** `make serve-models` offers the embedder and the reranker over HTTP, for a machine with a graphics processor. It also delivers the word weights for `learned_sparse`, which common server programs do not all offer. It runs on the GPU server since 28 December 2026 and passes our checks there; no result has been measured with it yet. Details: LLD, [Model gateway](lld/model_gateway.md).

### 8.9 Configuration

**What it is for.** To compare two techniques, the system must be able to run both ways, and everything else must stay the same.

```text
 configurations.yaml                                  .env.dev and .env
 "today", "with_rerank", ...                          addresses, model names, limits
        │ 1                                                  │ 2
        ▼                                                    ▼
 ┌───────────────────────────┐                    ┌───────────────────────────┐
 │ WHICH version of each     │                    │ WHERE things are, and how │
 │ stage runs (configuration)│                    │ strong the machine is     │
 └───────────────────────────┘                    └───────────────────────────┘
        │ 3                                                  │ 4
        └───────────────────────► ask() ◄────────────────────┘
                                    │ 5
                                    ▼
                    trace: the full configuration, the model
                    names and the code version of this answer
```

**How to read this diagram**

1. A **configuration** is a named choice of one version for each stage. All of them stand in one file that is kept with the code.
2. **Settings** say where the database and models are, and hold keys and limits. They stand in files that are never committed.
3. `ask()` takes the versions from the configuration.
4. It takes addresses and limits from the settings.
5. The trace records both, without the keys, so any answer can be explained later.

**Why two things?** Settings differ from machine to machine. Configurations must not: "with_rerank" has to mean the same everywhere, or results cannot be compared.

**The rule that makes comparison possible.** Every configuration names its parent and changes **exactly one thing**. A test enforces this. If a score moves, there is one possible cause.

| Configuration | Based on | The one change |
|---|---|---|
| `today` | – | The baseline: hybrid search with `all_words`, no rewriting, no reranking |
| `meaning_only` | `today` | Keyword search off |
| `keyword_any_words` | `today` | Keyword version `any_words` |
| `keyword_learned_sparse` | `today` | Keyword version `learned_sparse` |
| `with_rerank` | `today` | Reranker on |
| `rerank_50` | `with_rerank` | The reranker reads 50 chunks instead of 20 |
| `rerank_50_any_words` | `rerank_50` | Keyword version `any_words` |
| `with_multi_query` | `today` | Several wordings |
| `multi_query_checked` | `with_multi_query` | Wordings with an invented year are thrown away |
| `with_hyde` | `today` | Imagined answer |
| `with_decompose` | `today` | One search per company |
| `small_chunks` | `today` | Chunks of 400 tokens |
| `child_chunks` | `today` | Chunks of 200 tokens |
| `parent_child` | `child_chunks` | The larger passage around each small chunk |
| `with_dedup` | `today` | Repeats left out |
| `passages_only` | `today` | No written answer |
| `with_groundedness` | `today` | LLM check of each claim |
| `with_model_router` | `today` | An LLM chooses the lane |
| `with_agent` | `today` | Agent lane on |
| `with_graph` | `today` | Graph lane on |

**A worked example.** `parent_child` differs from `today` in two ways: smaller chunks, and larger passages handed on. Compared directly, nobody could say which one mattered. The step in between, `child_chunks`, separates them.

> **Good practice.** *Ablation study.* This is the usual name for adding or removing one part at a time and measuring after each step. If two things change together, a gain cannot be credited to either, and one of them may hide the harm that the other does.
>
> In an interview: "Each configuration differs from its parent in exactly one setting, and a test enforces that."

**Contradictions stop the start.** A URL for a model server together with a setting that says "no server" is an error, not a silent guess. Details: LLD, [Configurations and tracing](lld/configurations_and_tracing.md).

### 8.10 Tracing

**What it is for.** When an answer is wrong, one must be able to see where it went wrong. A **trace** is one line of JSON per question with everything that happened.

| Part of a trace | Content |
|---|---|
| Request | Question, as-of date, full configuration |
| Setup | Model names, code version, chunk set |
| Routing | Lane, companies, reason, and whether the lane was changed |
| Each stage | Input, output, time taken |
| Exact figures | Name of the fixed lookup with its arguments, value, filing |
| LLM calls | Purpose, tokens in and out, time |
| Checks | What was checked and what failed |
| Agent | Each action with its result |
| End | Status, reason, fallbacks used, total time |

Keys are never recorded. Traces go to `traces/`, one file per day. Those of an evaluation go to the folder of its run.

> **Good practice.** *Trace from the first day.* Record inputs, versions and the result of each stage while the question is being answered. Later it is too late: ask again, and the data, the model or its wording may have changed, so the failure cannot be explained.
>
> In an interview: "For any answer I can show what was searched, found, kept, written and checked, and with which versions."

### 8.11 Storage

One PostgreSQL 16 database holds filings, facts, chunks, vectors and the graph. The extension **pgvector** adds a column type for vectors and the search by closeness. Section 10 describes the data, section 11.1 the choice.

### 8.12 Indexing pipeline

**What it is for.** It turns stored filings into a searchable **chunk set**: all filings, cut in one particular way, with a vector for each piece.

| Set | Chunk size (overlap) in tokens | Chunks loaded |
|---|---|---|
| `standard` | About 800 (at least about 100) | 7,037; 710.5 tokens on average, 1,632 at most |
| `small` | 400 (50) | 11,932 |
| `parent_child` | 200 (25), inside parents of 1,000 | 24,674 in 4,226 parents |

**Why these sizes.** A small chunk matches a question precisely, but may lose the context. A large chunk keeps the context, but its vector mixes several topics. Three sizes make the trade-off visible. The parent size of 1,000 is close to a standard chunk, so the comparison is fair, and six of them fit the budget. The **overlap** repeats the end of one chunk at the start of the next, so that a sentence at the border is not lost.

**Why `standard` says "about".** It dates from M0, which estimated tokens as characters divided by four. Its overlap repeats whole paragraphs until at least 100 of these estimated tokens are reached, so it is often longer. The two newer sets count exactly, and their overlap is never longer than the number in the table.

> **Good practice.** *Cut along the structure of the document.* Chunks that stay inside one section keep to one topic and can be cited by section. Text that is cut blindly after every so many characters mixes topics, and a sentence can fall apart between two chunks, so that no chunk holds the answer.
>
> In an interview: "I cut within sections and let neighbouring chunks overlap, and I count how many answering sentences were cut apart."

```text
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│   Raw filing (HTML)    │       │   Section extraction   │       │ Section audit (gate 2) │
│       in blobs/        │── 1 ─►│   Items 1, 1A, 7, 7A   │── 2 ─►│  finds wrong section   │
│nothing downloaded again│       │  and their 10-Q parts  │       │       boundaries       │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
                                             │ 3
                                             ▼
              ┌──────────────────────────────────────────────────────────────┐
              │               CHUNKER, one rule per chunk set                │
              │       standard ~800 (overlap 100+)  ·  small 400 (50)        │
              │   parent_child: children 200 (25) inside parents of 1,000    │
              └──────────────────────────────────────────────────────────────┘
                            │ 4                                │ 5
                            ▼                                  ▼
      ┌────────────────────────────────────┐    ┌────────────────────────────────────┐
      │              EMBEDDER              │    │        DETAILS OF THE CHUNK        │
      │ one vector (1,024 numbers) a chunk │    │ text, filing, section, public time │
      └────────────────────────────────────┘    └────────────────────────────────────┘
                            │ 6                                │ 7
                            ▼                                  ▼
              ┌──────────────────────────────────────────────────────────────┐
              │             PostgreSQL: one table per chunk set              │
              │  registered with the identity of the embedder that built it  │
              └──────────────────────────────────────────────────────────────┘
```

**How to read this diagram**

1. The raw filing is read from disk. Code finds the headings and takes out the wanted sections.
2. An audit looks for wrong section boundaries. It is part of gate 2 and reports problems; it does not stand in the way of the text.
3. The sections go to the chunker, which cuts them by the rule of the chosen set.
4. The text of each chunk goes to the embedder.
5. The details of the chunk are kept beside it.
6. The vector is stored with the chunk.
7. The details are stored too, above all the moment the filing became public.

**The rules.** A chunk never crosses from one section into another. Of the annual report, four parts are used: business (Item 1), risks (1A), management's discussion (7) and market risk (7A). Of quarterly reports, the matching parts; of an 8-K, the press release. The notes to the financial statements are left out ([ADR-0023](adr/ADR-0023-i1-section-boundaries-item8-deferred.md)). Building saves as it goes, so it can be stopped and continued. Details: LLD, [Ingestion](lld/ingestion.md).

---

## 9. Sequence diagrams

A sequence diagram shows the same parts in time. Each part has a vertical line. Time runs downwards. An arrow is a call or its reply. A small loop on one line is work a part does by itself.

### 9.1 A number question

**Question:** "What was Apple's revenue for fiscal year 2025?" No model is used.

```text
 ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐
 │   Client  │  │  API and  │  │   Router  │  │  Numbers  │  │ PostgreSQL│  │ Trace file│
 │           │  │   ask()   │  │           │  │    lane   │  │           │  │           │
 └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
       │              │              │              │              │              │
       │question, date│              │              │              │              │
       │───── 1 ─────►│              │              │              │              │
       │              │              │              │              │              │
       │              │ which lane?  │              │              │              │
       │              │───── 2 ─────►│              │              │              │
       │              │              │              │              │              │
       │              │              │  look up names and tickers  │              │
       │              │              │───────────── 3 ────────────►│              │
       │              │              │              │              │              │
       │              │ numbers lane │              │              │              │
       │              │◄──── 4 ──────│              │              │              │
       │              │              │              │              │              │
       │              │  question, companies, date  │              │              │
       │              │───────────── 5 ────────────►│              │              │
       │              │              │              │              │              │
       │              │              │              ├─┐ 6  account for every word │
       │              │              │              │◄┘            │              │
       │              │              │              │              │              │
       │              │              │              │ FY2025 dates │              │
       │              │              │              │───── 7 ─────►│              │
       │              │              │              │              │              │
       │              │              │              │ metric's tag │              │
       │              │              │              │───── 8 ─────►│              │
       │              │              │              │              │              │
       │              │              │              │facts by date │              │
       │              │              │              │───── 9 ─────►│              │
       │              │              │              │              │              │
       │              │              │              │value, filing │              │
       │              │              │              │◄──── 10 ─────│              │
       │              │              │              │              │              │
       │              │              │              ├─┐ 11  verify, write the sentence
       │              │              │              │◄┘            │              │
       │              │              │              │              │              │
       │              │   answer, citation, value   │              │              │
       │              │◄──────────── 12 ────────────│              │              │
       │              │              │              │              │              │
       │              │ one JSON line: lane, reason, lookup, value, citation, time│
       │              │──────────────────────────── 13 ──────────────────────────►│
       │              │              │              │              │              │
       │text, sources │              │              │              │              │
       │◄──── 14 ─────│              │              │              │              │
       │              │              │              │              │              │
```

**Walk through the arrows**

1. A client sends the question and the as-of date.
2. `ask()` hands the question to the router.
3. The router reads the table of company names and tickers.
4. It finds Apple and a metric, and names the numbers lane.
5. `ask()` calls the numbers lane with the question, the companies and the date.
6. The lane sorts every word: Apple (company), revenue (metric), fiscal year 2025 (period), and harmless words. Nothing is left over.
7. It looks up fiscal 2025 of Apple: 29 September 2024 to 27 September 2025.
8. It looks up which tag Apple uses for revenue.
9. It asks for facts with that tag and those dates that were public on the as-of date.
10. The exact value comes back with the number of its filing.
11. The lane verifies the result and fills the fixed sentence.
12. The answer goes back to `ask()`.
13. The trace is written as one line.
14. The client gets "$416,161 million" with its source.

### 9.2 A text question through all six stages

**Question:** "What risks did Apple disclose about its supply chain?" The drawing switches on two optional stages, to show every part. The default `today` skips arrows 2, 3, 9 and 10.

```text
 ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐
 │   ask()   │  │ Text lane │  │    LLM    │  │  Embedder │  │ PostgreSQL│  │  Reranker │
 └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
       │              │              │              │              │              │
       │question, date│              │              │              │              │
       │───── 1 ─────►│              │              │              │              │
       │              │              │              │              │              │
┄┄ stage 1, rewrite (here: multi_query; needs an LLM) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │ask: rephrase │              │              │              │
       │              │───── 2 ─────►│              │              │              │
       │              │              │              │              │              │
       │              │   up to 3    │              │              │              │
       │              │◄──── 3 ──────│              │              │              │
       │              │              │              │              │              │
┄┄ stage 2, search ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │    each wording, as text    │              │              │
       │              │───────────── 4 ────────────►│              │              │
       │              │              │              │              │              │
       │              │    one vector per wording   │              │              │
       │              │◄──────────── 5 ─────────────│              │              │
       │              │              │              │              │              │
       │              │  search by meaning and words, date in SQL  │              │
       │              │──────────────────── 6 ────────────────────►│              │
       │              │              │              │              │              │
       │              │   two ranked lists per wording, 50 each    │              │
       │              │◄─────────────────── 7 ─────────────────────│              │
       │              │              │              │              │              │
       │              ├─┐ 8  fuse, keep 20          │              │              │
       │              │◄┘            │              │              │              │
       │              │              │              │              │              │
┄┄ stage 3, rerank (here: cross_encoder) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │          the question with each of the 20 chunks          │
       │              │──────────────────────────── 9 ───────────────────────────►│
       │              │              │              │              │              │
       │              │                    20 relevance scores                    │
       │              │◄─────────────────────────── 10 ───────────────────────────│
       │              │              │              │              │              │
┄┄ stage 4, context ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              ├─┐ 11  best 8 that fit 6,000 tokens         │              │
       │              │◄┘            │              │              │              │
       │              │              │              │              │              │
┄┄ stage 5, generate ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │send p1 to p8 │              │              │              │
       │              │───── 12 ────►│              │              │              │
       │              │              │              │              │              │
       │              │ draft, [p2]  │              │              │              │
       │              │◄──── 13 ─────│              │              │              │
       │              │              │              │              │              │
┄┄ stage 6, check (on failure: 12 and 13 once more, then abstain) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              ├─┐ 14  check citations and numbers          │              │
       │              │◄┘            │              │              │              │
       │              │              │              │              │              │
       │ cited answer │              │              │              │              │
       │◄──── 15 ─────│              │              │              │              │
       │              │              │              │              │              │
```

**Walk through the arrows**

1. The text lane gets the question, the date and the company.
2. Stage 1 asks the LLM for other wordings.
3. Up to three come back. The original question stays in the list.
4. Stage 2 sends each wording to the embedder.
5. One vector comes back for each.
6. For each wording the database is searched twice, by meaning and by words. Date and company are conditions of the query.
7. Each search returns up to 50 chunks in order.
8. The lists are fused by position, and the best 20 stay.
9. Stage 3 sends the original question with each of the 20 chunks to the reranker.
10. The scores come back, and the 20 are put in the new order.
11. Stage 4 takes the best 8 that fit the budget.
12. Stage 5 sends the question with the passages, labelled `p1` to `p8`.
13. A draft comes back, with labels after its statements.
14. Stage 6 compares citations, figures and scale words with the passages. If something is wrong, arrows 12 and 13 happen once more, with the reasons.
15. The labels are replaced by filings and sections, and the answer leaves.

### 9.3 An agent question

**Question:** "How did Apple's gross margin change in fiscal 2025, and why?" This needs an LLM and the agent switched on. The actions shown are an example; the LLM chooses them.

```text
 ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐
 │   ask()   │  │ Agent loop│  │    LLM    │  │   Tools   │  │  Numbers  │  │ Text lane │
 │           │  │           │  │           │  │           │  │   engine  │  │           │
 └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
       │              │              │              │              │              │
       │question, date│              │              │              │              │
       │───── 1 ─────►│              │              │              │              │
       │              │              │              │              │              │
┄┄ loop: at most 6 LLM replies (AGENT_MAX_STEPS) ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │tools, results│              │              │              │
       │              │───── 2 ─────►│              │              │              │
       │              │              │              │              │              │
       │              │  get margin  │              │              │              │
       │              │◄──── 3 ──────│              │              │              │
       │              │              │              │              │              │
       │              │  run it; code adds the date │              │              │
       │              │───────────── 4 ────────────►│              │              │
       │              │              │              │              │              │
       │              │              │              │margin, 2 yrs │              │
       │              │              │              │───── 5 ─────►│              │
       │              │              │              │              │              │
       │              │              │              │values, source│              │
       │              │              │              │◄──── 6 ──────│              │
       │              │              │              │              │              │
       │              │   r1 = FY2024, r2 = FY2025  │              │              │
       │              │◄──────────── 7 ─────────────│              │              │
       │              │              │              │              │              │
┄┄ 2 and 3 come again before each of the next actions ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │ calculate difference, r1, r2│              │              │
       │              │───────────── 8 ────────────►│              │              │
       │              │              │              │              │              │
       │              │     r3, with its formula    │              │              │
       │              │◄──────────── 9 ─────────────│              │              │
       │              │              │              │              │              │
       │              │   search_filings: reasons   │              │              │
       │              │───────────── 10 ───────────►│              │              │
       │              │              │              │              │              │
       │              │              │              │      run stages 1 to 4      │
       │              │              │              │───────────── 11 ───────────►│
       │              │              │              │              │              │
       │              │              │              │      passages, sources      │
       │              │              │              │◄──────────── 12 ────────────│
       │              │              │              │              │              │
       │              │      passages p1 to p8      │              │              │
       │              │◄──────────── 13 ────────────│              │              │
       │              │              │              │              │              │
┄┄ end of the loop ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
       │              │              │              │              │              │
       │              │finish + draft│              │              │              │
       │              │◄──── 14 ─────│              │              │              │
       │              │              │              │              │              │
       │              ├─┐ 15  check each figure     │              │              │
       │              │◄┘            │              │              │              │
       │              │              │              │              │              │
       │answer, steps │              │              │              │              │
       │◄──── 16 ─────│              │              │              │              │
       │              │              │              │              │              │
```

**Walk through the arrows**

1. The agent loop gets the question and the date.
2. It sends the LLM the question, the tools and the results so far (none yet).
3. The LLM asks for Apple's gross margin over two years.
4. Our code checks the request, adds the as-of date and runs the tool.
5. The tool asks the numbers engine.
6. Two percentages come back, each with its formula and filings.
7. They are stored as `r1` and `r2`. The LLM now sees them.
8. The LLM asked for the difference of `r1` and `r2`. It named results, not figures. Our code runs the calculation.
9. The result is stored as `r3`.
10. The LLM asked for passages about the reasons.
11. The search tool runs stages 1 to 4 of the text lane.
12. Passages come back with their sources.
13. They are stored as `p1` to `p8`.
14. The LLM replies `finish`, with a text that cites `[r3]` and `[p2]`.
15. Our code checks each figure against the sources cited in the same sentence, and that company, period and metric fit.
16. The answer leaves, with its sources and the list of steps. This example takes four replies of the LLM: three actions and `finish`. The limit is six.

### 9.4 A text question without an LLM

This is what happens today by default.

```text
 ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
 │    ask()     │  │    Router    │  │  Text lane   │  │   Embedder   │  │  PostgreSQL  │
 └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘
         │                 │                 │                 │                 │
         │     question    │                 │                 │                 │
         │─────── 1 ──────►│                 │                 │                 │
         │                 │                 │                 │                 │
         │    text lane    │                 │                 │                 │
         │◄────── 2 ───────│                 │                 │                 │
         │                 │                 │                 │                 │
         │   question, as-of date, company   │                 │                 │
         │──────────────── 3 ───────────────►│                 │                 │
         │                 │                 │                 │                 │
         │                 │                 ├─┐ 4             │                 │
         │                 │                 │ │ search with   │                 │
         │                 │                 │ │ the question  │                 │
         │                 │                 │ │ as it is      │                 │
         │                 │                 │◄┘               │                 │
         │                 │                 │                 │                 │
         │                 │                 │   question as   │                 │
         │                 │                 │       text      │                 │
         │                 │                 │─────── 5 ──────►│                 │
         │                 │                 │                 │                 │
         │                 │                 │    one vector   │                 │
         │                 │                 │◄────── 6 ───────│                 │
         │                 │                 │                 │                 │
         │                 │                 │  both searches, as-of date inside │
         │                 │                 │              the SQL              │
         │                 │                 │──────────────── 7 ───────────────►│
         │                 │                 │                 │                 │
         │                 │                 │          two ranked lists         │
         │                 │                 │◄─────────────── 8 ────────────────│
         │                 │                 │                 │                 │
         │                 │                 ├─┐ 9             │                 │
         │                 │                 │ │ fuse, choose  │                 │
         │                 │                 │ │ the passages  │                 │
         │                 │                 │◄┘               │                 │
         │                 │                 │                 │                 │
         │   best 3 passages, reason no_llm  │                 │                 │
         │◄─────────────── 10 ───────────────│                 │                 │
         │                 │                 │                 │                 │
```

**Walk through the arrows**

1. `ask()` hands the question to the router.
2. The router names the text lane. It uses rules, so it needs no LLM.
3. The text lane gets the question.
4. No rewriting takes place.
5. The question goes to the embedder. This one model is always needed for text questions.
6. A vector comes back.
7. The database is searched by meaning and by words.
8. Two ranked lists come back.
9. They are fused and the passages are chosen.
10. The best three passages are the answer, each with its filing. The reason `no_llm` says why nothing was written.

### 9.5 Indexing filings into a chunk set

```text
 ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
 │  make index  │  │  Raw files   │  │   Chunker    │  │   Embedder   │  │  PostgreSQL  │
 │              │  │   (blobs/)   │  │              │  │              │  │              │
 └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘
         │                 │                 │                 │                 │
         │    register the set: name, chunking rule, identity of the embedder    │
         │────────────────────────────────── 1 ─────────────────────────────────►│
         │                 │                 │                 │                 │
         │                 which filings are not in this set yet?                │
         │────────────────────────────────── 2 ─────────────────────────────────►│
         │                 │                 │                 │                 │
         │               filings, with the time each became public               │
         │◄───────────────────────────────── 3 ──────────────────────────────────│
         │                 │                 │                 │                 │
┄┄ step one: cut. Repeated for each filing, saved after each ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
         │                 │                 │                 │                 │
         │   read filing   │                 │                 │                 │
         │─────── 4 ──────►│                 │                 │                 │
         │                 │                 │                 │                 │
         │       HTML      │                 │                 │                 │
         │◄────── 5 ───────│                 │                 │                 │
         │                 │                 │                 │                 │
         │      sections, chunking rule      │                 │                 │
         │──────────────── 6 ───────────────►│                 │                 │
         │                 │                 │                 │                 │
         │     chunks, exact token counts    │                 │                 │
         │◄─────────────── 7 ────────────────│                 │                 │
         │                 │                 │                 │                 │
         │             store the chunks with the filing's public time            │
         │────────────────────────────────── 8 ─────────────────────────────────►│
         │                 │                 │                 │                 │
┄┄ step two: embed. Repeated for every 16 chunks, saved after each ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
         │                 │                 │                 │                 │
         │                  texts of 16 chunks                 │                 │
         │───────────────────────── 9 ────────────────────────►│                 │
         │                 │                 │                 │                 │
         │                      16 vectors                     │                 │
         │◄──────────────────────── 10 ────────────────────────│                 │
         │                 │                 │                 │                 │
         │                           store the vectors                           │
         │────────────────────────────────── 11 ────────────────────────────────►│
         │                 │                 │                 │                 │
┄┄ when no chunk is missing a vector ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
         │                 │                 │                 │                 │
         │              mark the set complete, with its chunk count              │
         │────────────────────────────────── 12 ────────────────────────────────►│
         │                 │                 │                 │                 │
```

**Walk through the arrows**

1. The set is registered with its name, its cutting rule and the identity of the embedder.
2. The program asks which filings are still missing. After a stop, it continues here.
3. The missing filings come back with the time each became public.
4. For each filing the raw file is read.
5. Its HTML comes back, and code takes out the sections.
6. The sections go to the chunker.
7. Chunks come back with exact token counts.
8. They are stored with the public time of their filing. Without it, the as-of rule could not work.
9. In the second step, chunks go to the embedder in groups of 16.
10. The vectors come back.
11. They are stored. After an interruption at most one group is lost.
12. Only when no vector is missing is the set marked complete. Search refuses an incomplete set.

### 9.6 One evaluation run

```text
 ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
 │    Runner    │  │Configuration,│  │   ask() or   │  │Models, chunk │  │ Result files │
 │              │  │  questions   │  │search_only() │  │     set      │  │              │
 └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘  └───────┬──────┘
         │                 │                 │                 │                 │
         │  load this row  │                 │                 │                 │
         │─────── 1 ──────►│                 │                 │                 │
         │                 │                 │                 │                 │
         │    versions,    │                 │                 │                 │
         │ questions, keys │                 │                 │                 │
         │◄────── 2 ───────│                 │                 │                 │
         │                 │                 │                 │                 │
         │       is everything here that this row needs?       │                 │
         │───────────────────────── 3 ────────────────────────►│                 │
         │                 │                 │                 │                 │
         │       yes, or the row is written as "not run"       │                 │
         │◄──────────────────────── 4 ─────────────────────────│                 │
         │                 │                 │                 │                 │
┄┄ repeated for each question ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
         │                 │                 │                 │                 │
         │ question, as-of date, strict mode │                 │                 │
         │──────────────── 5 ───────────────►│                 │                 │
         │                 │                 │                 │                 │
         │ answer or passages, and the trace │                 │                 │
         │◄─────────────── 6 ────────────────│                 │                 │
         │                 │                 │                 │                 │
         │            append the trace and the scores of this question           │
         │────────────────────────────────── 7 ─────────────────────────────────►│
         │                 │                 │                 │                 │
┄┄ after the last question ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
         │                 │                 │                 │                 │
         ├─┐ 8             │                 │                 │                 │
         │ │ average,      │                 │                 │                 │
         │ │ compare with  │                 │                 │                 │
         │ │ parent        │                 │                 │                 │
         │◄┘               │                 │                 │                 │
         │                 │                 │                 │                 │
         │                      add one row to results.jsonl                     │
         │────────────────────────────────── 9 ─────────────────────────────────►│
         │                 │                 │                 │                 │
         │                  write report.md again from all rows                  │
         │────────────────────────────────── 10 ────────────────────────────────►│
         │                 │                 │                 │                 │
```

**Walk through the arrows**

1. The runner loads the configuration and the question set.
2. It gets the versions to run, the questions and the answer keys.
3. Before the first question it checks that the models answer and the chunk set is complete.
4. If not, the row says "not run" with the reason. It never gets invented or partial scores.
5. Each question goes through the same function as a user's question, in **strict** mode: a fallback is an error, so a row cannot measure something else than its name says.
6. The answer and the trace come back.
7. Trace and scores are saved at once, so a stopped run can be resumed.
8. After the last question the scores are averaged and compared with the parent, question by question.
9. One row is added to the results.
10. The report is written again from all rows.

> **Good practice.** *No silent fallback in a measurement.* In daily use a smaller answer is better than none. In a test, a fallback puts the score of one system under the name of another. The row then looks valid, and a wrong decision follows from it.
>
> In an interview: "In my evaluation a fallback is an error. If the reranker is missing, its row says 'not run' and never shows the scores without it."

---

## 10. Data design

### 10.1 What is stored

```text
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│  companies, tickers,   │── 1 ─►│       documents        │── 2 ─►│         facts          │
│      name_aliases      │       │   one row per filing   │       │  exact tagged numbers  │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
            │                                │
            │ 3                              │ 4
            ▼                                ▼
┌────────────────────────┐       ┌────────────────────────┐       ┌────────────────────────┐
│   fiscal_calendars,    │       │      chunk tables      │── 5 ─►│    parent_passages     │
│    metric_mappings     │       │   one per chunk set    │       │   (set parent_child)   │
└────────────────────────┘       └────────────────────────┘       └────────────────────────┘
                                             ▲
                                             │ 6
                                             │
┌────────────────────────┐       ┌────────────────────────┐
│      graph_nodes,      │       │       chunk_sets       │
│      graph_links       │       │      the register      │
└────────────────────────┘       └────────────────────────┘

┄┄ files, outside the database ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄

┌─────────────────────────────────────┐              ┌─────────────────────────────────────┐
│               traces/               │───── 7 ─────►│         evaluation_results/         │
│    one line of JSON per question    │              │    runs, results.jsonl, report.md   │
└─────────────────────────────────────┘              └─────────────────────────────────────┘
```

**How to read this diagram.** Boxes above the dashed line are database tables. An arrow means "one row here has many rows there", except where the list says otherwise.

1. A company has many filings.
2. A filing has many facts.
3. A company has its fiscal calendar, and its own entries in the metric registry where it uses a different tag.
4. A filing is cut into many chunks, once per chunk set.
5. Many small chunks point to one parent passage, in the set `parent_child`.
6. The register names every chunk set with its table, state and embedder.
7. Scores are computed from traces. An evaluation run writes its own trace file, beside its scores.

The two graph tables stand alone. Each link names its filing. Tables for share prices exist and are empty.

> **Good practice.** *Append-only data.* Store a correction as a new row and keep the old one. If the old figure is overwritten, nobody can explain last year's answer any more, and a test about the past quietly uses the corrected figure.
>
> In an interview: "I never change a stored fact. I add a row that replaces it, and the old row still answers questions about the past."

### 10.2 Chunk sets

Each set has its own table and its own vector index. A shared index would find neighbours from the wrong set and then discard them. The register stores the pair of set name and embedder identity, so the same set can exist for two embedders side by side.

> **Good practice.** *An index belongs to one embedder.* Vectors of two models cannot be compared, even if they have the same length. If the model changes and the index is not rebuilt, the search still returns results, only meaningless ones, and no error appears.
>
> In an interview: "I store the identity of the embedder with the index. A new embedder gets a new index beside the old one, so the two can be compared before a switch."

### 10.3 Answer keys never use chunk IDs

An answer key names the filing, the section and a short quote, never a chunk.

> **Good practice.** *Store the key as a quote, not as a chunk ID.* A set of "question + expected chunk IDs" breaks as soon as the chunk size changes, because the text is cut elsewhere and the IDs change. The sentence that holds the answer stays the same. Code checks which chunk contains it, so one question set scores every chunk size fairly.
>
> In an interview: "My answer keys are sentences, not chunk numbers, so I can change the chunking and keep the same questions."

### 10.4 Two clocks: the as-of rule

Every fact and every chunk carries two times: the period it describes, and the moment it became public. The technical word is **bitemporal**.

```text
 what the figure describes:   Johnson & Johnson's revenue, first half of 2023

 when it became known
 ──────●───────────────────────────────●──────────────────────────────────────► time
   July 2023                       July 2024
   $50,276 million                 $42,413 million, restated
       │                               │
       └────────── 1 ─────────────┐    └───────── 2 ─────────────┐
                                  ▼                              ▼
                       asked as of 1 Jan 2024         asked as of 1 Jan 2025
                       answer: $50,276 million        answer: $42,413 million
```

**How to read this diagram.** The upper line says what the figure is about. The time line shows when each version became known.

1. Asked as of 1 January 2024, only the first figure was public. That is the right answer for that date, although it was revised later.
2. Asked as of 1 January 2025, the restated figure was public and replaces the first one.

**The rule in one sentence:** a row is visible if it was public by the as-of date, and if nothing that replaces it was public by then.

**How it is kept.** Facts are never changed. A correction is a new row, linked to the old one; the database itself refuses an update. A date counts from its first moment in universal time (UTC), so a filing published during that day is not yet visible.

**Why it matters.** Using later information by mistake is called **look-ahead**. It makes a system look better in tests than it could ever have been, because it answers with hindsight. The evaluation counts such leaks, and the number must be 0.

> **Good practice.** *Point-in-time data.* Finance calls the mistake **look-ahead bias**; in machine learning it is a form of **data leakage**. The dates of the periods do not protect you: a figure about 2023 may have been published in 2024. You also need the moment when it became public.
>
> In an interview: "Every row carries the moment it became public, every query filters on it, and my evaluation counts leaks."

### 10.5 Where records are kept

Traces and evaluation results are plain files. The answering side logs in to the database with a role that can only read, and writing traces into the database would break that.

Raw filings stay on disk, so every table can be built again without the SEC. Details: LLD, [Data model](lld/data_model.md).

> **Good practice.** *Keep the raw source.* Store what was downloaded unchanged, and derive everything else from it. A better parser or another chunk size then needs only a rebuild. Without the raw files it needs a new download, and the source may have changed since.
>
> In an interview: "I keep the raw files, so every table can be rebuilt from them."

---

## 11. Technology choices

For each main choice: what was chosen, why, what was turned down, and what would change the decision. Statements about products that are not used here come from their public pages, read on 23 December 2026, and for the models in 11.2 to 11.4 on 28 December 2026. None of them was tested in this project, so the tables explain a decision and do not prove a winner.

The general knowledge behind the three models is in the learning note [How the models of a RAG system are chosen](learning/how_the_models_of_a_rag_system_are_chosen.md): how each kind works, the families that exist, and interview questions with answers. Sections 11.2 to 11.4 hold only what counts here.

### 11.1 Database: PostgreSQL with pgvector

| | |
|---|---|
| **Choice** | PostgreSQL 16 with the extension pgvector, as the only database |
| **Why** | Facts, filing dates and vectors must agree with each other. In one database, one query combines closeness, date and company |
| **Turned down** | Separate vector databases and search engines, see the table |
| **What would change it** | Filtered search too slow with many companies, vectors that no longer fit in memory, or keyword search that stays too weak |

| | pgvector | Qdrant | Milvus | Pinecone | OpenSearch |
|---|---|---|---|---|---|
| **A second system to run?** | No | Yes | Yes | Yes, run by the provider | Yes |
| **Date and company filters** | In SQL. With an HNSW index they act after the index walk, which needs care (8.4.2) | During the walk | Yes | On stored details | During the search |
| **Keyword search** | PostgreSQL text search, and sparse vectors | BM25 and sparse vectors | BM25 and sparse vectors | BM25 and sparse vectors | BM25 |
| **Built for** | One server; millions of vectors by our estimate | Several servers | Billions of vectors, by its own claim | Scaling by the provider | Several servers |
| **Cost** | None beyond the database | Free software, plus a server | Free software, plus a server | Free start, then a monthly minimum | Free software, plus a server |

The others are stronger at keyword search and at very large scale. We would pay for that on every filing: each one would have to be written to two systems and kept equal, and one mistake there could break the as-of rule. With 7,037 chunks there is almost nothing to gain.

> **Good practice.** *One truth, one store.* Writing each item to two systems is known as the **dual-write problem**: one write can succeed while the other fails, and the two then disagree without an error. Add a second store when a measured need outweighs that risk, not because tutorials use one.
>
> In an interview: "At this size, one database holds text, vectors and dates together. I know which signs would make me move to a separate vector database."

**The index: HNSW or IVFFlat.** **IVFFlat** sorts vectors into groups and searches the nearest groups. **HNSW** links each vector to its neighbours. By pgvector's documentation, HNSW balances speed and accuracy better, and IVFFlat builds faster and needs less memory. Our data is small, so building time does not matter. HNSW it is.

### 11.2 Embedder: bge-m3

| | |
|---|---|
| **Choice** | `BAAI/bge-m3`, 1,024 numbers per vector |
| **Family** | **BGE**, the embedders and rerankers of BAAI, the Beijing Academy of Artificial Intelligence. It is built on XLM-RoBERTa large, a model made for reading texts in 100 languages, not for writing. Licence: MIT |
| **Why** | Open and free; runs on our own machine; reads long texts (its page states 8,192 tokens; we use at most 2,048); gives word weights as well as vectors, which `learned_sparse` needs (8.4.2); wants no special words before a question |
| **What we do not use** | Its many languages: our filings are in English. Its third kind of output, one vector for every token, would need far more storage |
| **What would change it** | Evidence that searches fail because of the embedder itself, after chunk size, keywords and reranking have been dealt with |

| Option | Strength | Why not |
|---|---|---|
| `Qwen/Qwen3-Embedding-0.6B` | Open; 32,000-token input; also 1,024 numbers, so the database column would fit | Its page describes no word weights, and recommends an instruction before each question. The best candidate for a later comparison, because it is built differently: on a model made for writing |
| `Snowflake/snowflake-arctic-embed-l-v2.0` | Open; 8,192-token input; 1,024 numbers | No word weights on its page. It grew from the same base model as `bge-m3`, so a comparison would teach us less |
| `google/embeddinggemma-2` | Open and much smaller; 8,192-token input | 768 numbers, so the database column would have to change; needs fixed words before each question and chunk; no word weights on its page |
| `intfloat/e5-large-v2` | Open; well known | Reads at most 512 tokens. A standard chunk has 710 on average, so much of it would be ignored |
| Models trained on financial texts: `voyage-finance-2`, `FinLang/finance-embeddings-investopedia` | Made for our field | The first is a paid outside service. The second reads only 512 tokens and is for research only |
| OpenAI `text-embedding-3-large`, or another paid service | Nothing to run | Costs money per text, and every question would leave our machine |

**What decided it.** Three needs: an input longer than our longest chunk, word weights from the same model, and no price per text. In this table, no other option meets all three by its page.

**What a change would cost.** All 7,037 chunks would need new vectors, because vectors of two models cannot be compared. Each chunk set records the identity of its embedder, so that this cannot happen by accident (8.8).

**Why the input limit is 2,048.** On the 8 GB laptop, very long inputs once used up the memory ([ADR-0011](adr/ADR-0011-embedding-memory-bounded.md)). The longest chunk has 1,632 tokens, so nothing is cut.

> **Good practice.** *Compare chunk length with the model's input limit.* Every embedder has a longest input, and some programs cut longer text without a warning. The end of each long chunk is then missing from the index, and the search simply never finds it.
>
> In an interview: "I know the length of my longest chunk in tokens. Text that is too long is an error, not a silent cut."

### 11.3 Reranker: bge-reranker-v2-m3

| | |
|---|---|
| **Choice** | `BAAI/bge-reranker-v2-m3`, off by default |
| **Family** | **BGE** again: it is `bge-m3`, trained further by BAAI to read a question and a passage together (a cross-encoder, 8.4.3). Licence: Apache 2.0 |
| **Why** | Open and free; of medium size, 568 million parameters; reads our longest chunk together with the question. We allow 2,048 tokens for a pair, and its settings file allows 8,192 |
| **What would change it** | A gain too small for the time it takes. Section 12.5 has the first measurement |

| Option | Strength | Why not |
|---|---|---|
| `cross-encoder/ms-marco-MiniLM-L6-v2` | Very small, 23 million parameters, so very fast | Reads at most 512 tokens, question included. A standard chunk has 710 on average, so it would judge many chunks by their first part. English only, trained on web searches |
| `Alibaba-NLP/gte-reranker-modernbert-base`, `cross-encoder/ettin-reranker-150m-v1` | A quarter of the size of ours, and still about 8,000 tokens of input; Apache 2.0 | English only, which is enough for our filings. Nothing speaks against them except that they were not tried. The first to test if time decides |
| `Qwen/Qwen3-Reranker-0.6B` | 32,000-token input; takes an instruction; by its page it now loads like any other cross-encoder | About the same size as ours, so we expect no gain in time, and we do not need the longer input |
| `jinaai/jina-reranker-v3.5` | Reads many passages together and can compare them | Its licence excludes business use |
| Cohere Rerank, Voyage Rerank | Nothing to run | Outside services, paid by use |
| The LLM as ranker | No further model | Slower, and less repeatable. And no result has been measured with our own LLM yet |

**The family is not a reason.** Embedder and reranker never exchange vectors; the reranker reads plain text. So the two could come from different publishers, and each can be replaced alone.

> **Good practice.** *Set the length limit yourself.* The example on the model's own page cuts each pair at 512 tokens. Copied without a second look, it would have judged many of our chunks by their first part, and no error would have shown it.
>
> In an interview: "Example code has defaults for the example. I check the input limit against my own chunks."

### 11.4 Working LLM: Gemma, on our own server

| | |
|---|---|
| **Choice** | Gemma, an open model, on the owner's own server. [The steps for that server](GPU/README.md#71-choose-the-size) install a Gemma 4, in the size that fits its memory. **The server runs Gemma 3 12B now** (`gemma-3-12b-it`, served by vLLM, connected on 28 December 2026). It passes our checks; no answer has been measured with it yet. Any server with an OpenAI-style interface works, and Gemini can be selected in the settings |
| **Family** | **Gemma**, the open models of Google. The newest generation is Gemma 4, in five sizes from about 2 to 31 billion parameters. Its licence is Apache 2.0, and it can be downloaded without an account; Gemma 3 has Google's own terms and asks for one |
| **Why** | No daily limit and no price per call, which matters for an agent that calls the model several times per question. Filing texts stay on our machines. By its page, Gemma 4 supports system instructions and function calling (asking a program to run a function) |
| **Tasks** | Writes answers, rewrites questions, runs the agent, can choose the lane |
| **What it must do well here** | Write only from the passages; keep to our JSON format; read the agent's long prompts. It never calculates: every number comes from SQL or code |
| **What would change it** | A model that cannot keep to the JSON format, or whose drafts fail the check too often |

| Option | Strength | Why not first |
|---|---|---|
| Qwen, for example `Qwen3.5-9B` or `Qwen3.8-27B` | Open, Apache 2.0; its publisher stresses tool use | The first to try if Gemma struggles with the action format |
| Ministral 3, in 3B, 8B and 14B | Open, Apache 2.0; its page names function calling and JSON output; the 14B fits into 24 GB of graphics memory by its page | A close alternative; no clear advantage on paper |
| Mistral Small 4 | The same strengths, in a larger model | 119 billion parameters: too large for one common graphics card |
| `gpt-oss-20b`, by OpenAI | Open, Apache 2.0; runs within 16 GB by its page | Needs a message format of its own, called harmony. One more thing that can break our action format |
| Llama 3.1 8B | 128,000-token input | Its own licence; an older model, from 2024; no clear advantage on paper |
| Gemini, free tier | Nothing to run | Its daily limit is small, and texts go to an outside service |

**What decides the size** is the memory of the graphics card. It has to hold the weights, the notes that the model keeps for every running request (the **KV cache**), and the embedder and the reranker if they share the card. The note linked at the start of this section shows the arithmetic.

This is a practical preference, not the result of a test.

### 11.5 Judge: a Claude Code agent

| | |
|---|---|
| **Choice** | An agent in Claude Code, Anthropic's coding assistant. It grades written answers from files, with a fixed brief. Such agents also write the test questions |
| **Why** | A model tends to be lenient with its own writing, so the judge should be a different model from the writer. Gemma comes from Google and Claude from Anthropic, so they do not share a publisher. There is no price per call and no limit of about 20 calls a day |
| **Limitation** | An agent cannot be pinned like a call to a fixed model, so it is less repeatable. A person has to start it. The same family writes the questions and grades the answers. The safeguards: tasks that do not say which version wrote an answer, a measured agreement of the grader with itself, and a test with planted mistakes (12.4) |
| **What would change it** | A failed test, poor agreement with itself, a writer from Anthropic, or the need to grade without a person who starts it |

Turned down: Gemini, the first choice (same publisher as Gemma, and its free quota ended after about 21 calls); the writer judging itself (no independence); a self-hosted Qwen or Mistral (good independence, needs more hardware, the best alternative); a paid model (costs); people only (best, but too slow for many configurations). The full record: [ADR-0031](adr/ADR-0031-claude-code-as-judge-and-question-writer.md).

> **Good practice.** *A judge from another model family.* Models tend to rate their own writing higher, which is called **self-preference bias**. A judge that is the writer, or a close relative of it, may also share its blind spots, so both miss the same mistake.
>
> In an interview: "The writer and the judge come from different publishers, and the judge itself is tested before its scores count."

### 11.6 Combining lists: reciprocal rank fusion

| | |
|---|---|
| **Choice** | RRF with the constant 60 and the best 50 of each list |
| **Why** | It uses positions only. Nothing has to be scaled or tuned, and it takes any number of lists |
| **Turned down** | **Weighted score fusion**: bring both scores to one scale and add them with weights. It can do better, but the weights must be tuned. Tuning on 26 questions would fit those questions and nothing else |
| **What would change it** | A question set large enough to tune on one half and test on the other |

> **Good practice.** *Join lists by rank, not by score.* A cosine distance and a word score live on different scales. Added up, the one with the larger numbers wins for no good reason. Positions need no common scale. Weights that are tuned on a few questions fit only those questions, which is called **overfitting**.
>
> In an interview: "I use reciprocal rank fusion because it needs no tuning, and I do not have enough questions to tune weights honestly."

### 11.7 Keyword search

| Option | Decision | Reason |
|---|---|---|
| All words required | Kept as the baseline | It is what M0 had, so every gain is visible |
| Any of the words | Built | Small change, no new software |
| Word weights from bge-m3 | Built and measured (12.5) | Gives important words more weight |
| BM25 through a PostgreSQL extension | Turned down | **BM25** is the standard formula of search engines: rare words count more, long texts less. The extensions are expected not to be allowed on Amazon's managed PostgreSQL |
| A separate search engine | Turned down | A second system to keep equal |

PostgreSQL's own ranking does not weigh how rare a word is in the whole collection. That is its main weakness against BM25.

> **Good practice.** *Keep a word search beside the vectors.* Vectors are weak on names, codes and rare terms, and word search is weak when the wording differs. A system with vectors only does well on full sentences in a demonstration, and then fails on a product name.
>
> In an interview: "I use hybrid search, and I keep a row with search by meaning alone, so I can show what the word search adds."

### 11.8 Models behind an interface, here or over HTTP

| | |
|---|---|
| **Choice** | Every model can run in our process or on a server. A setting decides |
| **Why** | The laptop has too little memory for three models. A server can be shared, replaced and scaled by itself. Running in the process stays possible, so the project works without a server |
| **Price** | Network delay, and more ways to fail (section 17) |
| **State** | In-process use is proven. The HTTP side is tested only against stand-ins |

### 11.9 Plain Python instead of a framework

| | |
|---|---|
| **Choice** | Plain Python with small interfaces |
| **Why** | Every line can be explained. The date filter and the checks stand exactly where they are needed |
| **Turned down** | **LangChain** and **LlamaIndex**: many ready parts and fast prototypes, but they hide the steps this project exists to teach, and they change often |
| **What would change it** | A need for many outside connections that a framework already has |

### 11.10 API: FastAPI

It checks incoming data by itself, writes its own documentation page, and is common in Python projects. **Flask** is simpler but checks less. **Django** brings far more than two endpoints need.

### 11.11 Traces: lines of JSON in files

No extra service, readable with any tool, and the evaluation reads the same record. **Langfuse** (screens for LLM traces) and **OpenTelemetry** (a standard for sending traces to monitoring systems) are useful when several people look at traces or a service runs all day. Both add a system to run.

### 11.12 Agent: our own JSON format

| | |
|---|---|
| **Choice** | The LLM replies with one JSON object per step, which our code reads |
| **Why** | The tool-calling feature of a provider depends on the model and on the server. Our format works with any LLM that can write JSON, and it can be tested with scripted replies |
| **Turned down** | **Built-in tool calling**: usually more reliable where it is well supported. **An agent framework**: hides the loop and the checks |
| **What would change it** | A chosen model that breaks the format too often. A server that forces valid JSON would be a useful addition |

### 11.13 MCP for sharing tools

One connection serves many LLM applications. The alternatives are an API only, which needs new code for each client, or the plug-in format of one vendor. MCP is optional here: nothing depends on it.

### 11.14 Chunk sizes

| Option | Decision | Reason |
|---|---|---|
| Cut within sections, 800, 400 and 200 tokens | Built | Shows the trade-off between precision and context |
| Fixed size, ignoring sections | Turned down | Mixes unrelated topics, and a citation could not name a section |
| Semantic chunking: cut where the meaning changes | Turned down | More work, harder to repeat exactly |
| Whole sections | Turned down | Far too long for a precise search |

> **Good practice.** *Search small, read large.* This is parent-child retrieval, also called **small-to-big**. A small piece matches a question precisely but lacks context; a large one has context but matches vaguely. One size for both jobs is a compromise, and no size is best for all documents.
>
> In an interview: "The unit I search and the unit the model reads need not be the same. I measure chunk sizes on my own documents instead of copying a number."

### 11.15 Software that serves the models

A **model server** is a program that loads a model and answers requests over the network.

| For | Option | Remark |
|---|---|---|
| Embedder and reranker | **Our own small server** (`make serve-models`) | Built. It uses the same code as in-process, so the vectors come from the same calculation, and it delivers word weights. It runs on the GPU server since 28 December 2026 and passes our checks |
| | vLLM | Serves many models; our client's request format fits its description. Word weights would need extra code |
| | Text Embeddings Inference | Made for this task. Its documentation shows word weights only for another kind of model, and it cuts long input silently unless told otherwise |
| | Infinity | Not examined closely |
| LLM | vLLM | Built for many requests at once; can force valid JSON |
| | llama.cpp server | Runs compressed models on small machines |
| | Ollama | Easy to install |

For the LLM, no server is chosen. The requirements are an OpenAI-style interface and an error for input that is too long. Silent cutting would damage results without any sign.

---

## 12. Evaluation

"It looks good" is not a measurement. This section explains how a change is judged, and what has been measured so far.

```text
┌──────────────────────────┐    ┌──────────────────────────┐    ┌──────────────────────────┐
│      Question sets       │    │      Configuration       │    │     Planted mistakes     │
│     with answer keys     │    │  which version of each   │    │ answers with known grade │
│         (drafts)         │    │        stage runs        │    │      (not used yet)      │
└──────────────────────────┘    └──────────────────────────┘    └──────────────────────────┘
             │ 1                             │ 2                             │
             ▼                               ▼                               │
┌──────────────────────────────────────────────────────────┐                 │
│                    EVALUATION RUNNER                     │                 │ 5
│asks every question through the real pipeline, strict mode│                 │
└──────────────────────────────────────────────────────────┘                 │
             │ 3                             │ 4                             │
             ▼                               ▼                               ▼
┌──────────────────────────┐    ┌──────────────────────────────────────────────────────────┐
│      Scores by code      │    │               Judge (a Claude Code agent)                │
│  search, exact numbers,  │    │      are the claims of a written answer supported?       │
│  outcomes, leaks, times  │    │              built; has graded nothing yet               │
└──────────────────────────┘    └──────────────────────────────────────────────────────────┘
             │ 6                                             │ 7
             ▼                                               ▼
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                     RESULTS TABLE: results.jsonl, shown as report.md                     │
│         one row per configuration, compared with its parent question by question         │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

**How to read this diagram**

1. A question set goes to the runner: questions, as-of dates and answer keys.
2. A configuration says which versions to run.
3. Everything that can be scored exactly is scored by code.
4. Written answers and their passages go to the judge, in files that do not name the configuration.
5. Answers in which code has planted a mistake show whether the judge can be trusted.
6. The exact scores become part of the row.
7. Grades of the judge join the row, marked as those of an untested judge until it has passed that test.

### 12.1 Question sets

| Set | Questions | What it tests | State of its answer key |
|---|---|---|---|
| `golden_text` | 40. For 26 of them search can be scored, with 38 quotes | Finding the right text; refusing; asking back | Draft |
| `golden_numbers` | 20 | Exact figures | Draft |
| `multi_step` | 14 | The agent | Draft |
| `relationships` | 4 | The graph example | Draft |
| Route labels | 74 | The router | Draft |
| `execution_v0` | 25 lookups | The numbers engine, directly | Draft |
| `generated` | 120, in two halves of 60: settings are chosen on `generated_tuning` and quoted from `generated_final` | Search, with more questions | Passed checks 1 and 2; the owner's sample is open |

**Draft means:** the keys were written by an AI and have not been checked yet. A key counts as confirmed after **three checks**:

| # | Check | Who does it | State of the set afterwards |
|---|---|---|---|
| 1 | The key agrees with the source. A quote stands word for word in the filing; a figure is a stored fact that was public on the question's date | Code | `source_checked` |
| 2 | The key answers the question, read beside the passage | A second agent, which did not write the key | `agent_checked` |
| 3 | A random sample of about 25 keys looks right | The owner | `confirmed` |

One wrong key sends the set back, and a set that is changed becomes a draft again. A score is **provisional** exactly as long as its set is not confirmed. A confirmed set is "written and checked by AI agents, spot-checked by a person". It is not "confirmed by a person", because no person reads every key. The rule is [ADR-0032](adr/ADR-0032-three-checks-no-manual-verification.md); the commands are in the [runbook](runbook.md#check-the-answer-keys-of-a-set).

> **Good practice.** *Let someone else check.* Whoever writes a key does not check it. An author reads what they meant and not what stands there, so checking one's own work finds little. Code first removes what can be decided exactly, and the second reader spends its attention on meaning.
>
> In an interview: "Code checks every quote, a second agent checks every key, and a person checks a random sample. My program refuses the check if writer and checker are the same agent."

**What does a sample of 25 prove?** Suppose the owner reads 25 keys and finds none wrong. That does not show that all keys are right. If 3 of 40 keys were wrong, a sample of 25 would miss all three in about 5 of 100 draws. So one can say with 95% confidence: at most 2 of 40 keys are wrong. For a set of 120 the same sample allows "at most 12", and for a very large set "at most about 11 in 100".

> **Good practice.** *Acceptance sampling.* A person reads a random part and the size of the sample says how much that proves. Without it, either nobody checks, or somebody has to read everything and never finishes. The sample must be drawn by chance: keys chosen by the person who wrote them look better than the rest.
>
> In an interview: "I found 0 wrong in 25 random keys of 40. That does not mean 0 wrong; it means at most 2 wrong keys, with 95% confidence."

**Bigger question set by machine.** The program for the set `generated` is built and has not been run. Claude Code agents write the questions; the program hands them the work in files and checks what comes back. It works in six steps:

1. **Sample.** Code picks passages at random, spread over companies and kinds of filing.
2. **Write.** An agent writes one question for each passage and copies the sentence that answers it.
3. **Date.** Code sets the as-of date to the day after the filing became public.
4. **Filter.** Code rejects a question whose quote is not in the passage or has fewer than five words, which gives away its answer, or which repeats another. At most 12 questions per company are kept.
5. **Freeze.** The set is saved and not changed again. Rejected questions are kept with their reason.
6. **Check.** The frozen set goes through the three checks above, like every other set.

Machine-written questions borrow words from the passage, so they are easier than real ones. They are reported separately and serve to compare versions, not to claim quality.

> **Good practice.** *Freeze the question set.* Fix questions and keys before a comparison, give the set a version, and keep the rejected questions with their reasons. If questions are repaired after a bad score, the set slowly bends towards the system, and old and new scores can no longer be compared.
>
> In an interview: "A generated set is frozen before I compare anything with it. A correction means a new set, and both systems run again."

### 12.2 Comparing question by question

With 26 questions, one question moves a score by about 0.04. An average alone can therefore mislead. Every row is compared with its parent question by question: won, lost or tied.

**The sign test.** Suppose a change did nothing. Then each question that differs would be won or lost like the toss of a coin. The test asks how likely such an uneven result would be by luck:

| Won – lost | Chance of a split at least this uneven | Verdict |
|---|---|---|
| 5 – 0 | 6.25% | Within noise |
| 6 – 0 | 3.1% | Counts as a difference |
| 5 – 2 | 45% | Within noise |

The limit is 5%. Ties say nothing and are left out. With many rows, about one in twenty passes by luck alone, so a winner has to be confirmed on another question set.

> **Good practice.** *Paired comparison.* Both versions answer the same questions, and only those with a different result count. Two averages hide how little lies behind them: a recall of 0.73 against 0.67 looks like progress and can be two questions that went well by luck.
>
> In an interview: "I count wins and losses question by question and run a sign test before I call a change an improvement."

### 12.3 Metrics

| Metric | Question it answers | Scored by |
|---|---|---|
| **Recall@10** | What share of the right sections is among the ten best? | Code |
| **MRR** (mean reciprocal rank) | How high does the first right section stand? | Code |
| **nDCG@10** | Are the right sections near the top? | Code |
| **Answer in top 5 / top 10** | Does one of the first 5 or 10 chunks contain the answering sentence? | Code |
| **Answer in passages used** | Does the text handed to the writer contain it? | Code |
| **Split answers** | How many answering sentences were cut apart? | Code |
| **Look-ahead leaks** | Was anything newer than the as-of date used? Must be 0 | Code |
| **Exact number** | Is the figure exactly right? | Code |
| **Outcome** | Did it answer, refuse or ask back when it should? | Code |
| **Right lane** | Did the router choose correctly? | Code |
| **Faithfulness** | What share of the claims do the passages support? | Judge |
| **Relevance** | Does the answer address the question? | Judge |
| **Time, tokens, cost** | What did it take? | Trace |

**p50** is the middle value of all times. **p95** is the value that 95% of the questions stay under; it shows the slow cases that an average hides.

**Sections and sentences.** Scoring by section is coarse: a chunk from the right section counts, even without the answer in it. Scoring by quoted sentence is stricter. Only the second kind can compare chunk sizes fairly.

**A worked example.** The figures here are made up to show the method. The key has two right sections, A and B, each with one quoted sentence. Search returns:

| Position | Chunk | Right section? | Contains the sentence? |
|---|---|---|---|
| 1, 2 | Other sections | No | No |
| 3 | From section A | **Yes** | No |
| 4, 5 | Other sections | No | No |
| 6 | From section A, another chunk | Counted already | **Yes** |
| 7 to 10 | Other sections | No | No |

| Score | Working | Value |
|---|---|---|
| Recall@10 | 1 of 2 right sections found | 0.50 |
| Reciprocal rank | First right section at position 3 | 1/3 = 0.33 |
| Answer in top 5 | Neither sentence | 0.00 |
| Answer in top 10 | One of two sentences | 0.50 |

Position 3 looks like a success, and the answer is not in it. A writer who saw only the first five chunks could not answer.

> **Good practice.** *Score the search by itself first.* It needs questions, keys and code, but no LLM, so it is cheap and repeatable. If only the final answer is graded, a wrong answer does not tell whether the search missed the text or the writer misused it.
>
> In an interview: "I evaluate retrieval and generation separately. I look at retrieval first, because the writer cannot use a passage that it never received."

### 12.4 The judge and its calibration

An **LLM-as-judge** grades the answers of another model. Here it is a Claude Code agent (11.5). It splits an answer into claims and decides for each whether a passage supports it. It never grades figures; code does that exactly.

**Grading by files.** No program calls the agent. One command writes the tasks, the owner lets fresh agents work on them, and a second command checks the replies and saves the grades. Two rules keep it honest:

- **Blind grading.** A task holds a question, its passages and the answer. It never says which configuration or model wrote the answer, so the grader cannot favour one.
- **Self-agreement.** One task in ten is given twice, without telling the grader. How often both grades are the same shows how far the judge can be repeated.

A judge can be wrong, so it must be tested first. This is **calibration**: comparing the judge with grades that are known to be right. Nobody grades by hand for it. Code makes answers whose right grade is known in advance:

```text
 good answers ─1─┬──────────────────────────────────┐
                 │                                  ▼ 3
                 └─2─► copies with one mistake ─► shuffled, blind ─4─► JUDGE ─5─► how many mistakes caught?
                                                                                  how many good answers failed?
```

1. Good answers are built from the quotes of the answer keys, or taken from a finished run.
2. Code puts one mistake into a copy: a changed figure, a claim that no passage states, another company or year, a citation to the wrong passage, or the answer to another question. There are 10 of each kind.
3. The 50 copies are mixed with 20 good answers. Two copies of the same answer are never in one file.
4. The judge grades them as normal tasks. Nothing says that it is a test.
5. Code compares the grades with the truth.

The judge counts as **tested** if it catches at least 45 of the 50 mistakes, at least 8 of 10 of each kind, and fails at most 2 of the 20 good answers. The reasons for these limits are in [ADR-0032](adr/ADR-0032-three-checks-no-manual-verification.md). The result also gives **Cohen's kappa**: the agreement with the known grades after taking away what chance alone would give. 1 is perfect, 0 is no better than chance.

The test has a limit of its own. It proves that the judge catches the mistakes we thought of. It says nothing about those we did not.

> **Good practice.** *Test the judge before you trust it.* A judge that nobody has tested gives precise numbers of unknown worth. Plant mistakes, so that the truth is known, and always count both errors: mistakes that slip through and good answers that are failed. A judge that fails everything catches every mistake and is useless.
>
> In an interview: "I planted 50 mistakes of five kinds among 20 good answers. My judge's scores count only if it finds 45 of them and fails at most 2 of the good ones."

**State:** the program is built. No judge has been tested and no answer has been graded. There are therefore no scores for the quality of written answers.

### 12.5 Results so far

The full record is [`evaluation_results/report.md`](../evaluation_results/report.md). All scores below are **provisional**.

**Search only, on two question sets.** Measured on 28 December 2026 with the models on the GPU server. In each cell the first figure is for the 60
questions of the tuning half of `generated`, the second for the 26 questions of `golden_text`. Every row had 0 look-ahead leaks.

| Configuration | Recall@10 | MRR | Answer in top 10 | Answer in passages used | Time p50 |
|---|---|---|---|---|---|
| `today` | 0.85 / 0.69 | 0.56 / 0.37 | 0.60 / 0.33 | 0.58 / 0.33 | 0.2 s |
| `meaning_only` | 0.85 / 0.69 | 0.56 / 0.31 | 0.60 / 0.31 | 0.58 / 0.31 | 0.2 s |
| `keyword_any_words` | 0.90 / 0.69 | 0.57 / 0.39 | 0.58 / 0.35 | 0.53 / 0.35 | 0.2 s |
| `keyword_learned_sparse` | 0.88 / 0.73 | 0.57 / 0.38 | 0.57 / 0.40 | 0.52 / 0.37 | 0.2 s |
| `with_decompose` | 0.85 / 0.69 | 0.56 / 0.44 | 0.60 / 0.35 | 0.58 / 0.35 | 0.2 s |
| `with_multi_query` | 0.90 / 0.54 | 0.54 / 0.34 | 0.55 / 0.29 | 0.52 / 0.29 | 5.7 s |
| `multi_query_checked` | 0.92 / 0.63 | 0.55 / 0.39 | 0.57 / 0.31 | 0.53 / 0.31 | 6.1 s |
| `with_hyde` | 0.92 / 0.75 | 0.63 / 0.48 | 0.60 / 0.35 | 0.60 / 0.31 | 5.5 s |
| `with_rerank` | 0.88 / 0.75 | 0.58 / 0.44 | 0.60 / 0.38 | 0.55 / 0.38 | 1.5 s |
| `rerank_50` | 0.92 / 0.83 | 0.62 / 0.45 | 0.67 / 0.46 | 0.58 / 0.37 | 3.1 s |
| `rerank_50_any_words` | 0.92 / 0.87 | 0.61 / 0.45 | 0.65 / 0.46 | 0.58 / 0.37 | 3.0 s |
| `with_dedup` | 0.85 / 0.69 | 0.56 / 0.37 | 0.60 / 0.33 | 0.58 / 0.33 | 0.2 s |
| `small_chunks` | 0.88 / 0.71 | 0.55 / 0.41 | 0.60 / 0.38 | 0.55 / 0.38 | 0.2 s |
| `child_chunks` | 0.88 / 0.63 | 0.56 / 0.34 | 0.50 / 0.23 | 0.48 / 0.21 | 0.2 s |
| `parent_child` | 0.88 / 0.63 | 0.56 / 0.34 | 0.50 / 0.23 | 0.62 / 0.37 | 0.2 s |

What was expected, what came out and why is told on the cards of [The experiments](experiments.md).

**How to read it**

- **The best row is `rerank_50`:** the reranker reads 50 chunks instead of 20. Against `today`, with both sets counted together, Recall@10 won 10 and lost 2, and MRR
  won 36 and lost 19. That is more than luck usually gives, and the final half has not confirmed it yet.
- **An invented answer (`with_hyde`) puts the right section higher:** MRR won 35 and lost 14. It does not bring the answering sentence into the top 10 more often (4 won, 4 lost).
- **Several wordings (`with_multi_query`) did harm on the hand-written set:** Recall@10 won 0 and lost 5. The LLM had added fiscal years that were not in the question. With a check by code (`multi_query_checked`) three of the five questions got their section back, and it still does not beat `today`.
- **The better word searches find more sections and no more answers.** The way the two lists are combined pushes out a chunk that only one search ranks high.
- **Smaller chunks (`small_chunks`) do not win.** On 23 December they won 11 and lost 2 in MRR on `golden_text`. On the 60 new questions it was 23 won and 20 lost, so the claim is withdrawn. They bring the answer to the writer as often as
  `today` with half the text, about 2,850 tokens instead of 5,400.
- **Parent-child does what it should:** with the same search as `child_chunks`, the answering sentence reached the writer more often on 12 questions and less often on none. Against `today` it is level (12 won, 9 lost).
- **Finding the section is easier than finding the sentence:** 0.85 against 0.60 on the generated set, 0.69 against 0.33 on the hand-written one.
- **More answers in the top 10 are not yet more answers for the writer.** Only 8 chunks reach it, and `rerank_50` brings the answer there no more often than `today`: 9 won, 8 lost.
- **The generated questions are easier.** Their writer had just read the passage and borrows its words. That is why both sets are always shown.
- **It depends on the kind of question.** Recall@10 for `today` on `golden_text`: questions about a date 1.00, narrative 0.67, segments 0.50, comparisons between companies 0.50. These groups
  hold only 4 to 8 questions each.

**Whole answers**

| Question set | Configuration | Result |
|---|---|---|
| `golden_numbers`, 20 questions | `today` and `passages_only` | Exact number 0.94 of 18; asked back when it should in 2 of 2; right lane 20 of 20 |
| `golden_text`, 40 questions | `passages_only` | Answered when it should 26 of 26; refused 10 of 10; asked back 4 of 4; right lane 40 of 40 |
| `relationships`, 4 questions | `today`, with Gemini writing | Half of the expected companies named; right lane 0 of 4; all four answers passed the check; 21,658 tokens read, 445 written; 1.94 s for the middle question |
| `relationships`, 4 questions | `with_graph` | All expected companies named; right lane 4 of 4; no tokens; 0.03 s |

- **"Answered" does not mean "right".** For text it says only that passages were shown.
- **The one wrong number** out of 18 is a question whose key is a rounded figure from a press release ($16,200 million); the system calculated $16,215 million.
- **The four relationship questions were chosen to fit the stored links,** so they show that the lane works, not that a graph is better.

**Not measured:** `with_groundedness`, `with_model_router` and `with_agent` have no row. They need whole answers from the LLM and a judge that has passed its test. The
[status page](status.md#not-measured) says what each one waits for, and the plan is in step EV1, the [evaluation experiments](plans/EV1_evaluation_experiments.md).

**What we decided from this.** `today` stays the default until the final half has confirmed a winner. The candidate is `rerank_50`.

> **Good practice.** *Say how sure you are.* Put the number of questions beside each score, and call it provisional until the keys have passed their checks. A bare score invites a decision that 26 questions cannot carry. "Within noise" means "not shown"; it does not mean "no effect".
>
> In an interview: "One configuration looked better on 26 questions. I kept the baseline and had a larger set written, because one question moves the score by 0.04."

### 12.6 What runs where

| Check | Where | Real models? |
|---|---|---|
| Unit and database tests | Laptop and CI | No |
| Gate R1: every lane on stand-in models | Laptop; in CI without the checks that need the loaded data | No |
| Results rows | Laptop | Yes |
| Judge | A Claude Code session that a person starts | Yes, a Claude model |

**CI**, continuous integration, runs the checks automatically for each change that is pushed. Details: LLD, [Testing and evaluation](lld/testing_and_evaluation.md).

---

## 13. Observability

**Observability** means: from the outside, one can see what happened inside. Here it rests on the trace (8.10).

| Question | Where the trace answers it |
|---|---|
| Why did it take this lane? | Routing: the rule that decided |
| Was the right passage found? | Search: the list with positions |
| Was it found and then left out? | Context: what was kept |
| Why did it abstain? | Check: each failure with its reason |
| Why was it slow? | The time of each stage |
| What did the LLM cost? | Tokens in the trace. The evaluation report turns them into money if prices are set |
| Which version was this? | Configuration, models and code version |

**Example.** A text question gets a poor answer. If the right chunk is missing from the 20 candidates, search is at fault. If it is among the 20 but not in the passages, look at the context stage. If it was in the passages, the writer missed it. Without a trace these three cases look the same.

There is no dashboard, no alarm and no live monitoring.

---

## 14. Settings and environments

| | Configuration | Settings |
|---|---|---|
| **Answers the question** | Which version of each stage runs? | Where are things, and how strong is this machine? |
| **File** | `configurations.yaml`, kept with the code | `.env.dev` and `.env`, never committed. `.env.dev.example` lists the names |
| **Same on every machine?** | Yes | No |
| **Example** | `rerank: cross_encoder` | The address of a model server |

**Order.** A real environment variable wins over `.env.dev`, which wins over `.env`. An empty value counts as not set.

**What the settings decide:** the database address, where each model runs and its limits, the LLM and its key, whether the agent may run and for how many steps, the token budget, and time limits.

**A URL is enough.** Giving the address of a model server selects it. Settings that contradict each other stop the program at the start with a clear message.

---

## 15. Deployment view

### 15.1 On the laptop

```text
┌─ LAPTOP (Apple M2, 8 GB of memory) ──────────────────────┐
│ ┌───────────────────────┐     ┌───────────────────────┐  │
│ │  Browser, script, or  │     │   Folders: filings,   │  │
│ │    MCP application    │     │    traces, results    │  │
│ └───────────────────────┘     └───────────────────────┘  │
│             ▲                             ▲              │
│             │ 1                           │ 2            │        ┌──────────────────────┐
│             ▼                             ▼              │        │      Gemini API      │
│ ┌─────────────────────────────────────────────────────┐  │        │   (only if chosen)   │
│ │                  OUR PYTHON PROCESS                 │──┼ 4 ───► └──────────────────────┘
│ │  API on 127.0.0.1:8000, or evaluation, or indexing  │  │
│ │        bge-m3 and the reranker run inside it        │  │        ┌──────────────────────┐
│ └─────────────────────────────────────────────────────┘┄┄┼ 5 ┄┄┄► │    MODEL SERVERS     │
│                            ▲                             │        │ embedder, reranker,  │
│                            │ 3                           │        │ LLM, through a tunnel│
│                            ▼                             │        └──────────────────────┘
│ ┌─────────────────────────────────────────────────────┐  │
│ │           DOCKER: PostgreSQL 16 + pgvector          │  │
│ │            listens on 127.0.0.1:5433 only           │  │
│ └─────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────┘
```

**How to read this diagram.** Solid lines are in use. The dotted line is connected since 28 December 2026. So far it has carried only our checks of the models, so every results row in this document was measured with the embedder and the reranker inside the process.

1. A browser, script or MCP application on the same machine talks to our process.
2. The process reads filings when it builds an index, and writes traces and results.
3. It talks to PostgreSQL, which runs in **Docker**, a tool that runs programs in closed packages. Its port is open to this machine only.
4. Gemini is called if the settings select it as writer.
5. Model servers are reached through an **SSH tunnel**, an encrypted connection that makes a distant port look local. One address can offer both the embedder and the reranker.

The API can also run as a container beside the database. That image holds no model (8.1).

### 15.2 Cloud

**There is no cloud deployment.** The shape of the program prepares for one: a small container, one ordinary PostgreSQL database that can be exported, and models behind addresses. Still open are where the models would run, what that would cost, and new passwords, since the present ones are written in the repository. The steps to take before the system leaves the laptop are in the [runbook](runbook.md#8-before-this-leaves-the-laptop).

---

## 16. Security, safety and time correctness

A **guardrail** is a protection that holds even if another part goes wrong. The table names what enforces each one. "Code" and "database" are guarantees; "prompt" is only a request to a model.

| Risk | Protection | Enforced by |
|---|---|---|
| Information from the future | The as-of date is required and is a condition of every query | Code, tests, gate |
| The agent changes the date | Our code adds the date and refuses an action that names one | Code |
| Invented or miscalculated figures | No arithmetic by an LLM; every figure is compared with a source | Code |
| False citations | Citations must name a supplied passage; filing numbers are written by code | Code |
| Data changed while answering | API, MCP server and evaluation log in with a role that can only read | Database |
| Old facts changed | Updates to facts are refused | Database |
| Harmful queries | An LLM never writes SQL | Code |
| Instructions hidden in a filing | Passages are marked as data. The tools can only read | Prompt, code |
| An agent that never stops | Limits on steps and time | Code |
| Texts sent out unnoticed | A Gemini key alone does not select Gemini as writer | Code |
| Leaked keys | Keys stay out of traces, errors and replies. CI scans for secrets | Code, CI |
| SEC access rules | The client identifies itself and stays below the permitted rate | Code |

**Prompt injection** is text that tries to give a model orders, such as "ignore your instructions". It is unlikely in official filings, but the design does not rely on that. The real protection is that the model has nothing harmful to call.

> **Good practice.** *Least privilege.* Give each part only the rights that its job needs. A rule in a prompt can be talked away by a clever text; a right that does not exist cannot be used.
>
> In an interview: "Even if a planted instruction fooled my model, its tools can only read, and the database login cannot write."

**Not advice.** Written and exact answers end with a sentence saying that this is sourced information for decision support, not investment advice.

**What is not protected.** The API has no login. The database passwords are defaults and stand in the repository. Both are acceptable only because everything listens on this machine alone.

---

## 17. When something fails

The rule is: do less, say so, and never pretend. A **fallback** is a smaller answer that was planned for a failure. Each one is written to the trace.

| What fails | Numbers lane | Text lane | Agent lane | What the user sees |
|---|---|---|---|---|
| No LLM, or it does not answer | Works | Shows the best passages | Its question goes to the text lane | Passages, reason `no_llm` or `agent_unavailable` |
| Reranker | Works | Keeps the order of the search | Same | An answer; the fallback is in the trace |
| Embedder | Works | Cannot search | Exact figures only | For text questions, an error naming the model |
| Chunk set missing or unfinished | Works | Cannot search | Stops when it searches | An error naming the command that builds it |
| Model router | – | – | – | The rules decide instead |
| LLM check of claims | – | The code check stands | – | An answer, reason `groundedness_not_checked` |
| A draft fails the check twice | – | Abstains | Abstains | The reason |
| Agent out of steps | – | – | Abstains | What it had found, reason `step_budget` |
| Database | Stops | Stops | Stops | A service error |

**The system without an LLM.** This is a supported mode, not an emergency. Exact figures are complete, including calculated quarters and margins. Text questions get the three best passages with their sources. Growth and other calculations are declined with the reason `needs_calculation`. The graph lane works too, since it uses no LLM when answering.

**Why not use keyword search alone when the embedder is down?** The default keyword search finds something for only 4 of the 26 test questions. The answers would look normal and be much worse. An honest error is safer.

**Why not switch models automatically?** Two embedders give vectors that cannot be compared. Changing one is a decision, not an emergency measure.

**In evaluation every fallback is an error** (9.6).

> **Good practice.** *Degrade gracefully, and say so.* Plan a smaller answer for each part that can fail, and label it. An unlabelled fallback can be worse than an error: the answers look normal, they are weaker, and nobody searches for the cause.
>
> In an interview: "Without the LLM, my system shows the passages and says why. Without the embedder it reports an error, because the fallback would be too poor to be honest."

---

## 18. Scalability

**Nothing in this section is built.** It is arithmetic from today's numbers, to show where the design would strain. A load test and a scale test that would replace it with measurements are planned in step 5 of the [evaluation experiments, EV1](plans/EV1_evaluation_experiments.md).

### 18.1 Size

| | Today | 500 companies over 10 years (estimate) |
|---|---|---|
| Annual and quarterly reports | 80 | About 20,000 |
| Chunks | 7,037 | About 1.8 million |
| Vectors | About 29 MB | About 7 GB |

The estimate takes 88 chunks per report (7,037 divided by 80) and 4 KB per vector. One well-equipped PostgreSQL server can hold that.

### 18.2 What would strain first, and what would change

| # | Strain | What would change |
|---|---|---|
| 1 | Models on a laptop's processor | Model servers with graphics processors. The interface for this is built |
| 2 | The LLM under many users | More LLM servers side by side |
| 3 | Vector search with a filter over many companies | Split the index by company, so that a search never walks through others |
| 4 | Rules for routing as questions become more varied | The model router, once it is measured |
| 5 | Loading by hand, in one process | A queue and several workers, started by new filings |

The API keeps nothing between two requests, so several copies could run side by side.

> **Good practice.** *Steps that can be repeated safely.* The technical word is **idempotent**: running a step again does not store anything twice. With a queue and several workers, a job can stop halfway or arrive twice. Without this property, each such case leaves gaps or duplicates that somebody has to clean up by hand.
>
> In an interview: "My indexing job can be stopped at any time and continues where it was, and search refuses an unfinished set. So it could move to a queue."

---

## 19. How the build differs from the original designs

The project had two designs before this document. This table records where the build departs from them, because older notes still mention the earlier ideas.

**From the R1 design of 23 December 2026**

| Topic | Designed | Built | Reason |
|---|---|---|---|
| Later rows of the results table | Based on the reranker row | Based on `today` | The reranker is by far the slowest stage; every row would wait for it |
| Parent-child | Compared with small chunks | A step in between, `child_chunks` | Otherwise two things change at once |
| Models | On a GPU server | In our process for every result so far; over HTTP since 28 December 2026 | The server was not reachable before |
| Server software | A public program | Our own small server as well | Word weights are not offered by all programs |
| Repeated chunks | Word overlap | Overlap **and** equal numbers | Two years of one table differ only in figures |
| Number check | Digits | Digits, scale, currency, number words | "$416,161 billion" would have passed |
| Numbers lane | Known metric and period | Every word accounted for | Unknown words can change the question |
| Quarterly cash flow | Not mentioned | Calculated from two filed totals | [ADR-0026](adr/ADR-0026-quarterly-cash-flow-by-subtraction.md) |
| Agent's figures | Match any result | Match a source in the same sentence, and fit its company, period and metric | A right figure beside the wrong name misleads |
| Agent on product questions | Not mentioned | No metric tools | They return company totals |
| Models tested | At the start | On `GET /health` and before each evaluation | Exact figures work without any model |
| Trace of an exact figure | The SQL text | Name of the fixed lookup and its arguments | Enough to repeat it |
| Graph questions F29 to F32 | Answerable | Not answerable | The filings do not name those companies |

**From the first design (M0)**

| Topic | Designed | Built | Decision |
|---|---|---|---|
| Router | LLM | Rules, with an LLM as an option | [ADR-0014](adr/ADR-0014-rule-based-router.md) |
| Segment figures | From tagged data | From the text of the filings | [ADR-0013](adr/ADR-0013-segment-sql-deferred.md) |
| Notes to the financial statements | Searchable | Left out | [ADR-0023](adr/ADR-0023-i1-section-boundaries-item8-deferred.md) |
| Share prices | Loaded | Tables empty | No access key for the data source |
| Figures from press releases | Loaded as preliminary | 63 rows wait for a check by a second agent | [ADR-0005](adr/ADR-0005-append-only-write-once-supersession.md) |

**An older entry point.** The function `answer()` from M0 still exists, because gate 5 uses it. It writes no trace. If an LLM writes its text, the same code check applies as in the text lane, without a second try. New code uses `ask()`.

---

## 20. Build and test approach

### 20.1 The parts of a test

| Kind | What it proves |
|---|---|
| Unit tests | One function does what it should. They need no database and no model |
| Database tests | The queries are right, above all the as-of rule |
| Gates | A whole step still works. Gates 0 to 5 belong to M0, gate R1 to the answering side |
| Evaluation | How *good* the answers are. A gate says "it works"; only evaluation says "it helps" |

### 20.2 How quality is protected

- **Test first.** A defect is first shown by a failing test, then fixed.
- **Attacks are tests.** Gate R1 tries to break the promises: a document from the future, an invented figure, a figure in words, a false citation, an agent that never finishes, an unreadable reply, a model that does not answer in time.
- **Stand-ins make failures repeatable.** A fake LLM can lie on command. A real one cannot be relied on to do so.
- **Independent review.** Work written by one agent is checked by another.

> **Good practice.** *Test doubles.* This is the general name for stand-ins. A test with a real model is slow, can change from day to day, and seldom shows the failure you fear. A stand-in proves that the machinery works. It says nothing about quality, which only an evaluation can show.
>
> In an interview: "My tests use a fake model that lies on command. So I can check on every run that an invented figure is stopped."

### 20.3 State of the gates

Gates 0, 1, 4, 5 and R1 are fully green. Gates 2 and 3 are red only on open items: in gate 2, figures that a second agent has not checked yet and a missing key for share prices; in gate 3, a search baseline that is frozen once `golden_text` is confirmed (12.1). The counts of the last run are on the [status page](status.md#what-is-built-and-what-shows-that-it-works).

### 20.4 What may never be cut

The as-of filter, the checks of figures and citations, the trace, the mode without an LLM, and the baseline row. Without them nothing else can be trusted or measured.

---

## 21. Future scope

**None of this is built.** This section is the one list of ideas for later. Each item says what it is, why it is not built now, and what would bring it in. Two items are planned by now: **UI1** is the step for a website, **EV1** the step for the evaluation experiments.

To bring another one in, write an ADR (a record of one decision) and give it a place in the [order of the steps](status.md#the-steps). The original ideas behind many of them are in the first design, `archive/design_us.md`; "design §N" below points there.

### 21.1 Gaps in what is built

| Topic | What it is | Why not now | What would bring it in |
|---|---|---|---|
| Hosted LLM | Written answers and the agent, without a daily limit | The server is connected since 28 December 2026. No answer has been measured with it yet | The index built with the server's embedder, then the answer experiments of [EV1](plans/EV1_evaluation_experiments.md). They also fill five missing results rows |
| Larger, confirmed question set | Differences that 26 questions cannot show | It has not been written yet. Claude Code agents write and check it; the owner spot-checks about 25 keys | **Planned: [EV1](plans/EV1_evaluation_experiments.md),** step 1. Before any change of the default |
| Exact segment figures | Tagged figures of business units, from the tags inside each filing (design §3.2) | A new, error-prone loading step, whose results need checks of their own ([ADR-0013](adr/ADR-0013-segment-sql-deferred.md)) | Segment questions need exact values, not passages |
| Share prices | Answers from daily prices, corrected for splits (design §3.5). The tables and the loader exist | No key for Tiingo, a free price service | The key is there |
| Press-release figures for all ten companies | Today 63 figures from three companies wait for a second agent's check | Gemini's free quota ran out | Questions about first-announced figures matter |
| "Reported then" beside "reported now" | One answer that shows the first and the restated value (design §4.2) | The database holds both, but no answer shows them together | A test question asks for it |
| Notes to the financial statements | Accounting policies, lawsuits, debt terms | About 2,500 more chunks, fragile extraction, and no test question needs them ([ADR-0023](adr/ADR-0023-i1-section-boundaries-item8-deferred.md)) | Such questions are added |
| Tables read as tables | Keep rows and columns when cutting text. Today a table is stored as plain text | Tagged numbers cover the main figures | Table questions fail in the text lane, or need details that are not tagged |
| Management's prepared remarks | Comments published on companies' own sites | Few and uneven sources | Answers lack management's view |

### 21.2 Larger additions

| Topic | What it is | Why not now | What would bring it in |
|---|---|---|---|
| A web page | A site with recorded answers; live questions on the owner's laptop only | Built, not published yet | **Planned: [UI1](../frontend/docs/showcase_site_plan.md).** A public page for live questions: when other people should use the system |
| Cloud deployment | The same parts on rented machines | Where the models run, and at what cost, is open | The cloud step, from 26 December 2026, with its own ADR |
| Login and permissions | Who may ask what | It runs on one laptop for one person | Before anyone else can reach it |
| Answer cache | Keep earlier answers. The key must hold the question, the as-of date, the configuration and the version of the data | Nothing is slow or repeated enough | Questions repeat, or waiting becomes a problem |
| Automatic loading | Pick up new filings by itself, with queues and schedules | The collection is fixed to two fiscal years | The data must stay current |
| Live monitoring | Dashboards, alarms, ratings by users; or alerts about new filings | Dropped in favour of evaluation ([ADR-0025](adr/ADR-0025-staged-text-lane-and-agent-lane.md)) | A service runs all day |
| Trace export | Send traces to a tool such as Langfuse or OpenTelemetry | One person reads them, and a file is enough | Several people need them |
| Streaming answers | Show the text while it is written | It conflicts with checking an answer before it is shown | Waiting becomes a problem |
| Follow-up questions | "And for Costco?" works as a second question | It adds state to every part | The system is used in conversation, or a user interface needs it |
| News | Selected news sources, with the time each item became public | Licences, and little to learn from it | A question type needs news |
| Training the embedder | Adjust it to filings, and switch indexes safely | A specialised task of its own | Search stops improving by other means |
| A larger graph | More relationships, more companies, merged names, perhaps a graph database | The small example comes first | It proves useful on more questions |
| Vector index for a large collection | Split by company, smaller vectors, tuned filters | About 7,000 chunks do not need it | Hundreds of companies |
| Operations for real users | Detecting missing filings, comparing facts with the source, a practised backup and restore | A learning project on one laptop | Anyone depends on it |

### 21.3 Data left out by choice

| Topic | Why it is left out | What would bring it in |
|---|---|---|
| Transcripts of earnings calls | No official source; sellers restrict their use | At least five test questions need them |
| Prices in real time or within the day | Licensed and expensive | – |
| CUSIP and ISIN numbers (identifiers of securities) | Licensed | – |
| Figures by country or region | Not loaded | Segment questions need them |
| Proxy statements (form DEF 14A) | Not in the first version | Questions about pay or governance appear |
| More than the ten companies | A fixed list, chosen to be difficult | A deliberate decision to grow |

---

## 22. Known limits, risks and open questions

### 22.1 Limits of the content

| Limit | Consequence |
|---|---|
| Ten companies, two fiscal years | Everything else is refused; growth over many years cannot be answered |
| Company totals only | Figures for products and segments come from text, not from facts |
| Net sales of Costco, Deere and Caterpillar are not held as facts | Declined; revenue is not given in their place |
| Notes to the financial statements are not searchable | Questions about accounting details may find nothing |
| No share prices, analysts' estimates or calls | Refused |
| Press-release figures are not loaded | Figures as first announced come from text only |

### 22.2 Limits of the behaviour

| Limit | Consequence |
|---|---|
| The numbers lane declines when it meets an unknown word | Some fair questions get passages or a refusal |
| The default keyword search demands every word | It finds something for 4 of the 26 hand-written text questions and 1 of 60 generated ones. In practice the default is a search by meaning alone |
| The code check does not see what a figure refers to | A right figure with a wrong label can pass in the text lane: "net income was $416,161 million" is accepted, although that is revenue. A second check by an LLM, `with_groundedness`, is built and not measured. Full list: LLD, [Answering](lld/answering.md#4-checking-stagescheckpy) |
| The agent's check reads patterns of words | An unusual sentence can be refused wrongly, or pass wrongly, for example two figures swapped in a "respectively" list. Full list: LLD, [Agent lane](lld/agent_lane.md#still-not-caught) |
| Growth of a product or segment cannot be calculated | The agent may only repeat a rate that a filing states |
| A table's scale note can be out of reach | A correct "million" is refused in about 3 of 100 cases |
| A percentage in a table of money looks like an amount | "$40 million" can pass for a cell of 40 percent |
| Questions that need a figure and an explanation | Without the agent, only the text lane runs |

### 22.3 Limits of the evidence

| Limit | Consequence |
|---|---|
| No question set has passed all three checks (12.1). `golden_text` and `generated` have passed the first two; the owner's sample is open | All scores are provisional |
| Keys are written and checked by AI agents; a person reads only a sample | A mistake that writer and checker both tend to make can remain. 0 wrong of 25 still allows about 2 wrong keys of 40 |
| 26 hand-written and 60 generated questions for search; 60 more are kept back for the final check | Most differences cannot be told from luck |
| No answer has been graded | Nothing is known about the quality of written answers |
| The judge is an agent, not a pinned model | Two gradings of one answer can differ. Self-agreement and the test with planted mistakes measure it (12.4) |
| One model family writes the questions and grades the answers | Its habits can shape both. Answer keys are quotes that code checks and of which a person reads a sample |
| The judge is tested only with mistakes that we thought of | It may miss a kind that nobody planted |
| The agent met a real LLM in a few trials only | One question answered; its behaviour is hardly known |
| The models run on a GPU server, the rest on a laptop, with a tunnel between them | Times include the way through the tunnel. In a data centre they would be shorter |

### 22.4 Limits of operation

One machine, no login, no cache, no queue, no public website yet, no cloud deployment. The database passwords are defaults written in the repository (section 16).

Defects that somebody has to correct, and things that wait for somebody, are on the [status page](status.md#open-defects).

### 22.5 Open questions

**Which search becomes the default?** The candidates are in 12.5. The tuning half chooses one, and the final half has to confirm it (step EV1).

> **Good practice.** *Hold out a test set.* Choose a setting on one part of the questions and confirm it on a part that played no role in the choice. The best of many settings owes part of its lead to luck on the questions it was chosen with. Our generated set is split into a tuning half and a final half of 60 questions each ([ADR-0033](adr/ADR-0033-tuning-and-final-half.md)).
>
> In an interview: "I would choose settings on a tuning half and quote only the score of the final half, which had no say in the choice."

Which LLM is used, where the models run in a cloud, and whether fiscal 2023 is loaded are decisions of the owner. They are listed with the [open points on the status page](status.md#waiting-for-the-owner).

---

## 23. Decision summary

| # | Decision | Main reason |
|---|---|---|
| 1 | Figures from tagged facts, never from a model | A wrong figure looks like a right one |
| 2 | An as-of date is always required | Prevents hindsight |
| 3 | One database for facts, text and vectors | One query, one truth |
| 4 | Six stages that can be exchanged | Each technique can be explained and measured |
| 5 | One change per configuration | A difference has one cause |
| 6 | Rules choose the lane by default | Free, fast, readable |
| 7 | Every draft is checked by code; two failures mean no answer | Instructions to a model are only requests |
| 8 | The agent uses tools, and never calculates | Several steps without invented figures |
| 9 | The LLM is optional | Exact figures and passages always work |
| 10 | All models behind one gateway | Replaceable by a setting |
| 11 | Plain Python and an own action format | Every line can be explained |
| 12 | Answer keys by quote | Fair to every chunk size |
| 13 | One trace per question | Every failure can be explained |
| 14 | A judge different from the writer, tested with planted mistakes | A model forgives its own mistakes, and an untested judge proves nothing |

The reasons in full are in section 11, in [ADR-0025](adr/ADR-0025-staged-text-lane-and-agent-lane.md) and, for the judge, in [ADR-0031](adr/ADR-0031-claude-code-as-judge-and-question-writer.md) and [ADR-0032](adr/ADR-0032-three-checks-no-manual-verification.md).

---

## 24. Glossary

### Finance and data

| Term | Meaning |
|---|---|
| **10-K, 10-Q, 8-K** | Annual report, quarterly report, announcement of an event |
| **Accession number** | The SEC's ID of one filing, such as `0000320193-25-000079` |
| **Append-only** | Rows are added and never changed; a correction is a new row |
| **As-of date** | The date whose knowledge is used; nothing published later may appear |
| **Bitemporal** | Storing two times: the period described, and the moment of becoming known |
| **CIK** | The SEC's permanent number of a company. A ticker, such as AAPL, can change |
| **EDGAR, SEC** | The public archive of filings; the US stock-market regulator that runs it |
| **Exhibit 99.1** | The press release attached to an 8-K |
| **Fact** | One tagged figure from a filing |
| **Fiscal year** | A company's own accounting year, which may end in any month |
| **Look-ahead** | The mistake of using information from after the as-of date |
| **MD&A** | Management's discussion and analysis: where a company explains its results |
| **Preliminary figure** | A figure from a press release, before the formal report |
| **Restatement** | An official revision of an earlier figure |
| **Segment** | A part of a company that is reported separately, such as a product group |
| **Supersession** | The link from an old row to the new row that replaces it |
| **Year to date** | From the start of the fiscal year until a given day |
| **XBRL** | The format in which figures are tagged for computers |

### Search

| Term | Meaning |
|---|---|
| **BM25** | The standard formula for ranking by words |
| **Chunk, chunk set** | A piece of text used for search; all filings cut in one way |
| **Cosine distance** | How far apart the directions of two vectors are |
| **Cross-encoder, reranker** | A model that reads question and passage together and scores them |
| **Embedder, embedding, vector** | The model that turns text into numbers; the numbers it produces |
| **GraphRAG** | Answering from a map of things and their relationships |
| **HNSW** | An index that finds similar vectors without comparing with all |
| **Hybrid search** | Search by meaning and by words together |
| **HyDE** | Searching with an imagined answer |
| **Overlap** | Text repeated at the start of the next chunk, so that a sentence on the border is not cut apart |
| **Parent-child retrieval** | Searching small pieces and reading the larger passage around them |
| **pgvector** | The PostgreSQL extension for vectors |
| **RAG** | Retrieval-augmented generation: find the source, then answer from it |
| **RRF** | Reciprocal rank fusion: combining lists by position |
| **Sparse vector** | Weights for the words of a text; zero for all others |

### Models and agents

| Term | Meaning |
|---|---|
| **Agent** | An LLM that chooses the next step itself, using tools |
| **Function calling** | An LLM asks a program, in a fixed format, to run a function |
| **Gateway** | The one place in the code that talks to models |
| **Grounded** | Supported by the supplied sources |
| **KV cache** | The notes an LLM keeps in graphics memory for each running request; it grows with the length of the text |
| **LLM** | Large language model |
| **MCP** | Model Context Protocol: a standard for offering tools to LLM applications |
| **Parameters** | The learned numbers inside a model; their count shows how large it is |
| **Prompt** | The text sent to an LLM: instructions, question and sources |
| **Prompt injection** | Text that tries to give a model unwanted orders |
| **Stand-in** | A fake model with predictable replies, for tests |
| **Token** | The unit a model reads, roughly three quarters of an English word |

### Evaluation

| Term | Meaning |
|---|---|
| **Acceptance sampling** | Reading a random part, and saying how much that proves about the whole |
| **Baseline** | The plain version that others are compared with |
| **Blind grading** | Grading without knowing which version wrote the answer |
| **Calibration** | Testing the judge against grades that are known to be right |
| **Cohen's kappa** | Agreement of two graders after taking away what chance alone would give |
| **Faithfulness** | The share of claims that the sources support |
| **Frozen** | Not changed any more, said of a question set or a baseline |
| **Golden set** | Questions with known answers |
| **Judge, LLM-as-judge** | An LLM that grades the answers of another one |
| **MRR, nDCG, Recall@10** | Scores for search, explained in 12.3 |
| **p50, p95** | The middle value; the value that 95% of cases stay under |
| **Planted mistake** | A mistake that code puts into a good answer, to see whether the judge finds it |
| **Provisional** | Measured with a question set whose answer keys have not passed the three checks described in 12.1 |
| **Self-agreement** | How often a grader gives the same answer the same grade twice |
| **Sign test** | How likely a won-lost split is by luck |

### Project

| Term | Meaning |
|---|---|
| **Abstain, refuse, clarify** | No support in the sources; out of scope; a detail is missing |
| **ADR** | A short record of one decision |
| **CI** | Checks that run automatically for each pushed change |
| **Configuration** | A named choice of one version for each stage |
| **EV1, UI1** | Two planned steps: the evaluation experiments, and the showcase website |
| **Fallback** | A smaller answer, planned for a failure |
| **Gate** | A script that proves that a step still works |
| **[human]** | An older mark for a task that only the owner could do. Code and a second agent do these checks now (ADR-0032) |
| **HLD, LLD** | High-level design (this document); low-level design (one per part) |
| **L1 to L5** | Learning steps of an older plan; most of them were built inside R1 |
| **Lane** | One complete path from question to answer |
| **M0, R1** | The first working version; the step that rebuilt the answering side |
| **Migration** | A script that changes the shape of the database, applied once |
| **Runbook** | Instructions for running and repairing the system |
| **SSH tunnel** | An encrypted connection that makes a distant port look local |
| **Strict mode** | Evaluation mode in which every fallback is an error |
| **Trace** | The record of everything that happened for one question |
