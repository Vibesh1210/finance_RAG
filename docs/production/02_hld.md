# 02 · High-level design, as built

This document explains the whole system: its parts, how a question travels through them, and why it
is built this way. A high-level design (HLD) stops at the level of parts and flows. For function
signatures and exact rules, follow the links to the low-level designs (LLDs) in `lld/`.

It describes the code on branch `r1/target-design` on 24 December 2026. **R1** is the project step
that rebuilt the answering side; its original plan is kept in
[`R1_target_hld.md`](../implementation/current/R1_target_hld.md). Where that plan and this document
differ, this document is right.

**Contents:** 1 The system in one page · 2 The ideas everything rests on · 3 Parts · 4 The router ·
5 The numbers lane · 6 The text lane · 7 The agent lane · 8 The graph example · 9 Models ·
10 Storage and the as-of rule · 11 Configurations and settings · 12 Ways in: API, container, MCP ·
13 Traces · 14 Evaluation · 15 When something fails · 16 Security and compliance · 17 Limits ·
18 Differences from the original designs

---

## 1. The system in one page

The system answers questions about ten US companies from their SEC filings (the reports that listed
companies must publish). Every answer names its source, and uses only what was public on a date the
caller gives. This is **RAG**, retrieval-augmented generation: find the relevant source first, then
answer from it.

There are two halves that share one database. **Ingestion** runs rarely and fills the database.
**Answering** runs for every question and only reads.

```text
 INGESTION (offline)                                ANSWERING (per question)

 SEC filings                                        question + as-of date
     │ 1                                                   │ 4
     ▼                                                     ▼
 download ──► raw files                                 ROUTER
     │ 2                                        ┌──────────┼───────────┐
     ├──► tagged numbers ─► facts               │ 5        │ 6         │ 7
     │                        │                 ▼          ▼           ▼
     └──► text ─► chunks ─► vectors          NUMBERS     TEXT        AGENT
                      │ 3     │ 3             LANE       LANE         LANE
                      ▼       ▼                 ▲ 8        ▲ 8         │ 9
                 ┌───────────────────┐          │          │           │
                 │    PostgreSQL     │──────────┴──────────┘◄──────────┘
                 │   with pgvector   │                 │ 10
                 └───────────────────┘                 ▼
                                             answer + sources + trace
```

| Arrow | What moves along it |
|---|---|
| 1 | Filing documents, and the SEC's file of tagged numbers |
| 2 | The same data, split into numbers and text |
| 3 | Facts, text chunks (pieces of a filing) and their vectors, each with the time it became public |
| 4 | The question and the **as-of date**: "answer as if today were this date" |
| 5 | A question about a reported number |
| 6 | A question about what a filing says |
| 7 | A question that needs several steps (only when the agent is switched on) |
| 8 | Rows from the database, already limited to the as-of date |
| 9 | Calls to the other two lanes, used as tools |
| 10 | The answer, its citations, and a **trace**: a record of everything that happened |

A **lane** is one complete way from question to answer. Besides the three lanes, the router can
refuse a question or ask the user for a missing detail.

**What works without a language model.** An LLM (large language model) is optional. Without one,
the numbers lane works in full, the text lane returns the best passages with their sources, and the
agent is off.

---

## 2. The ideas everything rests on

Financial questions punish the usual RAG mistakes: a wrong digit looks exactly like a right one.
Five ideas guard against that, and each is enforced by code, not by asking a model nicely.

1. **Numbers are looked up, words are searched.** A reported figure comes from a database of
   tagged facts. It is never picked out of text by a model, and no model does arithmetic.
2. **Two clocks.** Every fact and every chunk stores the period it describes and the moment it
   became public. Every query is limited to what was public on the as-of date. Using later
   information by mistake is called **look-ahead**.
3. **Check, then answer.** A sentence written by a model is a draft. Code compares its numbers and
   citations with the sources before anyone sees it. A draft that fails twice is thrown away.
4. **"I don't know" is a real answer.** There are four outcomes: `answered`, `abstained` (tried,
   but the sources do not support an answer), `refused` (out of scope) and `clarify` (a detail is
   missing).
5. **Every step can be swapped and measured.** Each step of the text lane has several versions. A
   named configuration picks one version of each, so two approaches can be compared on the same
   questions.

---

## 3. Parts

Code paths are under `backend/src/us_rag/`.

| Part | Code | Job | LLD |
|---|---|---|---|
| Entry function | `query/ask.py` | The one way in: question in, answer and trace out | [answering](lld/answering.md) |
| Router | `query/router.py` | Chooses the lane, finds the companies | [answering](lld/answering.md) |
| Numbers lane | `query/numbers.py`, `query/metrics.py` | Exact figures, with sources | [numbers_engine](lld/numbers_engine.md) |
| Text lane | `query/stages/` | Six stages from question to checked answer | [retrieval](lld/retrieval.md) (stages 1 to 4), [answering](lld/answering.md) (5 and 6) |
| Agent lane | `agent/` | Plans several steps and calls the other lanes | [agent_lane](lld/agent_lane.md) |
| Graph example | `graph/` | Who supplies, buys from or competes with whom | [graph_example](lld/graph_example.md) |
| Model gateway | `models/` | The only code that talks to a model | [model_gateway](lld/model_gateway.md) |
| API and MCP server | `serve/` | Ways in for other programs | [api_and_mcp](lld/api_and_mcp.md) |
| Configurations, settings, traces | `configurations.py`, `settings.py`, `trace.py`, `prompts/` | What runs, where, and what happened | [configurations_and_tracing](lld/configurations_and_tracing.md) |
| Evaluation | `eval/` | Runs question sets and writes the results table | [evaluation_harness](lld/evaluation_harness.md) |
| Ingestion | `ingest/` | From the SEC into the database | [ingestion](lld/ingestion.md) |
| Database | `store/`, `backend/db/migrations/` | Tables, the as-of rule, chunk sets | [data_model](lld/data_model.md) |

`frontend/` holds UI proposals and an unfinished learning site. There is no user interface for
asking questions yet.

---

## 4. The router

The router decides which lane a question needs, and it does so with rules by default. Rules are
free, instant and can be read line by line.

It works in this order, and the first match wins:

```text
 question
    │ find the companies by name or ticker
    ▼
 out of scope? ──yes──► REFUSE    CUSIP numbers, share prices, analysts' targets,
    │ no                          earnings calls, figures by country, other companies
    ▼
 a company we ───yes──► CLARIFY   "Compare Apple and Netflix": says which one is missing
 do not cover?
    │ no
    ▼
 several steps? ─yes──► AGENT     only when the configuration has the agent on
    │ no
    ▼
 about words? ───yes──► TEXT      risks, strategy, "what did they say about"
    │ no
    ▼
 about links? ───yes──► GRAPH     refused unless the graph is on
    │ no
    ▼
 ambiguous? ─────yes──► CLARIFY   "Q3 2024": fiscal or calendar?
    │ no
    ▼
 one product or  yes──► TEXT      "iPhone revenue": we hold company totals only
 segment? ───────┘
    │ no
    ▼
 a metric and a  yes──► NUMBERS
 company? ───────┘
    │ no
    ▼
 TEXT (or AGENT, when it is on)
```

The arrows carry the question itself; the only things added are the companies found and the reason
for the choice, which goes into the trace.

- **Products and segments.** The facts table holds whole-company figures. "Apple's iPhone revenue"
  must therefore never be answered with Apple's total, so it goes to the filing text. The same
  happens with any other word that changes what is measured: "adjusted", "excluding", "guidance".
- **With the graph on**, clear relationship questions ("Who are Apple's competitors?") are
  recognised early, before the rule about companies we do not cover.
- **A second version, `model`,** asks an LLM for the lane. Companies are still found by code. A
  reply that cannot be used falls back to the rules. It has not been measured.

---

## 5. The numbers lane

This lane answers "What was X's revenue in fiscal 2025?" with an exact value and its filing. No
model is involved at any point.

```text
 question ──1──► metrics and periods named ──2──► dates of each period
                                                        │ 3
 answer ◄──5── checked value + filing ◄──4── facts public on the as-of date
```

| Arrow | What moves along it |
|---|---|
| 1 | The words of the question; every metric and every period it names is read |
| 2 | Labels such as `Q3 FY2025` |
| 3 | Exact start and end dates, looked up in a calendar table, never calculated |
| 4 | The matching fact, found through the **metric registry** (a reviewed list saying which SEC tag means "revenue" for which company) |
| 5 | The value formatted by code, with its citation |

The rules that matter most:

- **Every word of the question must be accounted for.** Companies, metrics and periods are marked;
  each word left over must be on a short list of harmless words. One unknown word is enough to
  withhold the plain figure. A list of *dangerous* words would never be complete; with a list of
  *harmless* ones, a gap costs an answer instead of giving a wrong one.
- **Net sales is not revenue.** Walmart reports both for fiscal 2025: $674,538 million and $680,985
  million. They are separate metrics. Where only the filing text gives net sales (Costco, Deere,
  Caterpillar), the lane declines.
- **A period given by its last day is looked up.** "The 13 weeks ended June 28, 2025" is Apple's third
  quarter. If no period of the company ends on that day, the lane declines and names the nearest ones.
- **Every metric and period named gets an answer** or a plain reason why it has none. None is left
  out in silence.
- **A fourth quarter is calculated by code** as the year minus three quarters, because companies
  do not file it. It cites all four inputs.
- **Gross margin is calculated by code** and cites both inputs.
- **Growth and other calculations are not done here.** With the agent available, the question goes
  there. With `today`, the lane abstains with the reason `needs_calculation`. If the configuration
  has the agent on but there is no LLM, the text lane shows passages instead.
- **A year-to-date total is never shown as a quarter.** Companies file quarterly cash flow as
  totals since the start of the year, so most quarterly cash-flow questions are declined.
- **A bank has no gross profit.** For JPMorgan the registry says so, and the lane declines.

---

## 6. The text lane

This lane answers from the words of the filings, in six stages. Each stage has a fixed input and
output, so one version can be replaced without touching the others.

```text
 question
    │ 1
    ▼
 1 REWRITE ──2──► 2 SEARCH ──3──► 3 RERANK ──4──► 4 CONTEXT
                                                      │ 5
                                                      ▼
 answer ◄──7── 6 CHECK ◄──────────6────────────── 5 GENERATE
                  │                                   ▲
                  └──8── reasons, one more try ───────┘
```

| Arrow | What moves along it |
|---|---|
| 1 | The question, the as-of date and the companies found by the router |
| 2 | One or more search queries |
| 3 | Up to 20 candidate chunks, best first |
| 4 | The same candidates, possibly in a better order |
| 5 | The passages for the answer: whole chunks, at most 8, within a budget of 6,000 tokens (a token is a piece of a word). With the exact token counts, 17 of the 26 test questions get all 8 |
| 6 | A draft whose sentences carry labels such as `[p2]` |
| 7 | A draft that passed, with labels replaced by real sources |
| 8 | What was wrong with the draft. A second failure ends in `abstained` |

**The versions of each stage.** The first one is the default.

| Stage | Versions | What they do |
|---|---|---|
| 1 Rewrite | `off` | Search with the question as it is |
| | `multi_query` | Also search with up to three paraphrases written by an LLM |
| | `hyde` | Also search with an imagined answer written by an LLM (HyDE: hypothetical document embeddings) |
| | `decompose` | One search per company named, when there are two or more; needs no LLM |
| 2 Search | meaning `on` | Compare vectors: finds text with a similar meaning |
| | keyword `all_words` | Chunks containing every word of the question |
| | keyword `any_words` | Chunks containing some of the words, those with most first |
| | keyword `learned_sparse` | Word weights produced by the embedding model |
| 3 Rerank | `off` | Keep the order |
| | `cross_encoder` | A second model reads question and chunk together and scores the pair |
| 4 Context | `top_results` | The best chunks that fit |
| | `parent_expansion` | Search small chunks, hand on the larger passage around each |
| | `dedup` | Drop a chunk that repeats one already kept |
| 5 Generate | `written` | An LLM writes the answer |
| | `passages` | No LLM; the best passages are the answer |
| 6 Check | `standard` | Code checks citations and numbers |
| | `with_groundedness` | Then an LLM checks that a passage supports each claim |

**How two search lists become one.** Meaning search and keyword search give scores that cannot be
compared. Reciprocal rank fusion (RRF) uses only positions: a chunk earns 1 / (60 + position) from
each list, and the sums decide the order.

**What the check guarantees, and what it does not.** Every number in the answer must stand in a
passage that the answer cites, with the same digits. If the answer says "million", the passage must
say so too, beside the number or in the note of its table. Quantities in words ("five billion") are
checked in the same way. Every citation must point to a supplied passage. The check does **not** see
what a figure refers to, which of the cited passages it comes from, or whether it rose or fell: "Net
income was 416,161 million" passes, although that figure is revenue. Those need the optional LLM check, or a careful reader.

---

## 7. The agent lane

Some questions need several steps: "How fast did NVIDIA's revenue grow, and why?" In this lane an
LLM chooses the steps and our code carries them out. It is off by default.

```text
              ┌──────────────2── one action ──────────────┐
              │                                           ▼
 question ─1─► LLM                                     OUR CODE ──3──► numbers lane
              ▲                                           │            text search
              │                                           │            exact arithmetic
              └──────4── results with IDs: r1, p1 ────────┘
              │
              └──5── "finish" ──► CHECK ──6──► answer
```

| Arrow | What moves along it |
|---|---|
| 1 | The question, the list of tools and the companies covered |
| 2 | One small JSON object, for example "look up revenue, NVDA, FY2025" |
| 3 | The call, with the as-of date added by code. The LLM cannot set or change it |
| 4 | Results. A number is `r1`, `r2`; a passage is `p1`, `p2` |
| 5 | A final text that cites those IDs |
| 6 | The text with real sources, if every number in it matches a source cited in the same sentence |

- **The LLM never calculates.** It asks for "percent change from r1 to r2" and gets the result.
  It cannot type a number into a calculation, only result IDs.
- **It is bounded.** Six steps by default. Then it stops and says what it found.
- **A question about one product or segment gets no metric tools,** because those return company
  totals. The agent must use the filing text for such a figure.
- **Its final text is checked by the same number reader as the text lane.** A figure must match a source
  cited in the same sentence. Exact results may be rounded, correctly and to at least two significant
  digits ("$130.5 billion"); numbers taken from a passage may not. "Fell" beside a calculated rise is
  refused.
- **A question back to the user holds no figures,** only years and periods. Anything else is replaced by
  a fixed question.
- **A cited calculation stands for its inputs.** "Grew 114.2%, from $60.92 billion to $130.50 billion [r3]"
  is accepted, because `r3` was calculated from exactly those two figures.
- **It has met a real LLM once,** in a trial of two questions. Our check refused a correct answer; the rule
  above is the correction. It has not been tried live since, and no results row exists.
- **It cannot swap metrics.** If the question says net sales, a look-up of revenue is refused, unless the
  company's filing has one line for both.
- **We wrote the loop ourselves,** in plain Python with our own JSON format, so that every line can
  be explained and any LLM that writes JSON will do.

---

## 8. The graph example

A graph stores companies as points and relationships as lines between them. This small example
answers "Which competitors does Caterpillar name?" by following stored links. It is off by default.

```text
 filing passage ─1─► LLM proposes links ─2─► code checks the quote ─3─► nodes and links
                                                                             │ 4
 answer with quotes ◄──────────5── follow links public on the date ◄─────────┘
```

| Arrow | What moves along it |
|---|---|
| 1 | A passage that seems to name other companies |
| 2 | Proposed links: a relation, names, and the sentence that states it |
| 3 | Only links whose sentence stands in the passage word for word and names the company |
| 4 | Links already public on the as-of date |
| 5 | Names, the quoted sentences and their filings, put together by code without an LLM |

It holds 139 links between 117 companies, taken from 11 passages of 7 filings: 125 competitor links
and 14 supplier links. A quote containing money or percentages is rejected, so the graph holds no
figures. **It cannot answer the question bank's four graph questions** (F29 to F32), because the
filings do not name those suppliers and customers. That is the finding of this example: a graph is
only as good as what the documents state. Four other questions that the links can answer form a draft
question set of their own (`relationships`); `with_graph` names all
expected companies there (provisional; the questions were chosen to fit the links).

---

## 9. Models

Up to four models have a role, and only the first is needed for text questions.

| Role | Model | Job | State |
|---|---|---|---|
| Embedder | bge-m3 | Turns text into vectors (lists of 1,024 numbers), so that similar meanings lie close together | Works in this process |
| Reranker | bge-reranker-v2-m3 | Scores a question and a chunk read together | Works in this process |
| Working LLM | Gemma planned, size not chosen | Writes, rewrites, plans | Not hosted yet |
| Judge | Gemini | Grades written answers during evaluation | Client works; no answers to grade yet |

All model calls go through one **gateway** (`models/`). The rest of the code does not know whether
a model runs in the same process or on a server. The plan is to run the first three on a GPU server
and reach them over HTTP. The HTTP clients are built and tested against a fake server, but **have
not met a real one**.

```text
                     ┌─ in this process ─► bge-m3, bge-reranker-v2-m3   (works today)
 our code ─1─► GATEWAY
                     ├─ HTTP ─2─► embedder :8001, reranker :8002, LLM :8003   (not tried for real)
                     └─ Google's service ─2─► Gemini   (judge; or LLM, if chosen)
```

Arrows: 1 texts or a prompt, always through the same interface; 2 the same content, sent to another
program. The settings decide which branch is used.

Whether a model answers is checked when someone asks `GET /health` and before each evaluation run.
Starting the API does not check it.

Three rules shape this part:

- **An embedder has an identity**, made of its name, how it runs and its input limit. Vectors from
  two identities are never compared.
- **Only one process may hold a real model** on the laptop, which has 8 GB of memory. A lock file
  makes a second one wait.
- **A Gemini key alone never makes Gemini the working LLM,** because that would send filing text to
  an outside service without anyone choosing it.

Learned word weights (`learned_sparse`) come only from the embedder in this process. The HTTP
embedder does not offer them yet.

---

## 10. Storage and the as-of rule

One PostgreSQL 16 database holds everything, including the vectors, through the extension pgvector.
One store means that the date filter, the company filter and the vector search are one query.

| Content | Table |
|---|---|
| Filings, with the exact time each became public | `documents` |
| Tagged numbers, append-only | `facts` |
| Fiscal periods of each company | `fiscal_calendars` |
| Which tag means which metric | `metric_mappings` |
| Pieces of text with vectors | `chunks`, and one table per further chunk set |
| The list of chunk sets | `chunk_sets` |
| Larger passages around small chunks | `parent_passages` |
| The graph | `graph_nodes`, `graph_links` |

**Chunk sets.** A chunk set is all filings cut in one particular way. Three are defined:

| Set | Chunk size | State on 24 December 2026 |
|---|---|---|
| `standard` | About 800 tokens | Complete: 7,037 chunks, 710.5 tokens on average |
| `small` | 400 tokens | Complete: 11,932 chunks |
| `parent_child` | 200 tokens, inside parents of 1,000 | Complete: 24,674 chunks inside 4,226 parents |

Each set is registered under its name **and** the identity of the embedder that made its vectors.
Search refuses a set that is unfinished or was made by another embedder. No set has learned word
weights yet, so `learned_sparse` cannot run.

**The as-of rule.** A row is visible on a date only if it was public by then, and, for a fact, if
no later correction was public yet. Example: Johnson & Johnson's revenue for the first half of 2023
is $50,276 million on 1 January 2024, and $42,413 million a year later, after a restatement. The
filter is part of every SQL query, so a later chunk is never found and then removed; it is never
found at all.

Raw files stay on disk in `blobs/`, so everything can be rebuilt.

---

## 11. Configurations and settings

Two kinds of choice are kept apart, because they change for different reasons.

| | Configuration | Setting |
|---|---|---|
| Question it answers | Which version of each step runs? | Where are things, and how strong is this machine? |
| File | `configurations.yaml` | `.env.dev` |
| Same on laptop and cloud? | Yes | No |
| Example | `rerank: cross_encoder` | `RERANK_URL=http://localhost:8002` |

There are 17 configurations. Every one except the baseline is a parent plus **exactly one change**,
and a test enforces that. If a result differs, there is only one possible cause.

The baseline is called `today`. It means "the same **search** as before R1", not "the same system".
Some R1 behaviour applies in every configuration: product questions go to the text, the numbers lane
is fixed, passages are whole instead of cut at 1,500 characters, written answers are always checked,
and a Gemini key no longer switches writing on.

`today` stays the default until measurements justify something else.

---

## 12. Ways in

| Way in | For | Start |
|---|---|---|
| Python: `ask(conn, question, as_of=…)` | Tests, evaluation, scripts | |
| HTTP API: `POST /query`, `GET /health` | Other programs | `make serve` |
| Container | The same API, packaged | `docker compose --profile api up -d --build --wait` |
| MCP server: five tools | Other LLM applications. MCP (Model Context Protocol) is a standard way to offer them tools | `make mcp` |

- `as_of` is required everywhere. There is no default date, because a silent default would hide
  look-ahead.
- All four outcomes, refusals included, are HTTP 200. A missing model, chunk set or database is
  503 and says which.
- The API has no login. It listens on this machine only.
- A trace returned by the API leaves out every text that a model wrote and no check accepted. The file on
  disk keeps it.
- The container has no embedding model inside. Until a chunk set is built through the HTTP
  embedder, it answers number questions, and text questions get 503 `not_ready`.
- The older function `answer()` in `query/generate.py` is still there, because gate 5 (the check of
  the first working version) uses it. New code uses `ask()`.

---

## 13. Traces

Every question asked through `ask()`, and every call to the MCP server, leaves one line of JSON in `traces/`. It records the
configuration, the code version, the models, the lane and the reason for it, the input and output
of each stage, every LLM call, every check and every fallback, with times.

With it, "why did it say that?" is answered by reading, not by guessing or running again. Search
scores can also be computed from it. Keys are never recorded; questions are, so the folder is not
committed.

---

## 14. Evaluation

Evaluation runs a set of questions with known answers through a configuration and adds one row to a
results table. Each row is compared with its parent, question by question.

```text
 question set ─1─► runner ─2─► ask() or search only ─3─► scores ─4─► results table ─5─► report
```

Arrows: 1 questions with their as-of dates; 2 one question and one configuration; 3 the answer and
its trace; 4 averages with the number of questions behind them; 5 a page for the reader.

**What is measured so far:** 11 of the 17 configurations, on at least one question set. In search, with
26 questions, Recall@10 (the share of right sections among the ten best) is 0.67 for `today` and between
0.62 and 0.73 for the others, all within noise. **One difference passes the significance test:** with
smaller chunks (`small_chunks`) the first right section stands higher in the list (MRR 0.49 against 0.40;
11 questions won, 2 lost). About one row in twenty passes by luck, so this needs confirming on another
question set. Still smaller chunks alone (`child_chunks`, 200 tokens) score lower everywhere, within noise;
handing over the larger passage around them (`parent_child`) puts the answer sentence before the writer
more often (0.40 against 0.27, within noise). All scores are **provisional**, because the owner has not confirmed the answer keys. The
quality of written answers is not measured. Details:
[03_evaluation_and_testing.md](03_evaluation_and_testing.md).

---

## 15. When something fails

The rule is: do less, say so, and never pretend. A **fallback** is a planned lesser answer, and each
one is written into the trace.

| What is down | What the user gets |
|---|---|
| The LLM that checks claims (`with_groundedness`) | The code check alone, reason `groundedness_not_checked` |
| Working LLM | Numbers in full; text questions answered with passages, reason `no_llm` |
| Reranker | The order from search, noted in the trace |
| Model router | The rules |
| LLM while the agent works | The text lane, reason `agent_unavailable` |
| Embedder | An error for text questions, naming the model. Numbers still work |
| Chunk set missing or unfinished | An error with the command that builds it |
| Database | An error |

There is no switch to keyword-only search when the embedder is down. The answers would look normal
and be worse.

During evaluation the system runs in **strict** mode: every fallback is an error. Otherwise a row
could silently measure something else than its name says.

---

## 16. Security and compliance

- **Not investment advice.** Every answered response ends with that statement.
- **Look-ahead, reviewed on 24 December 2026.** No leak was found. Every search statement carries the
  date filter in its SQL, and no way was found for the agent, the API or the MCP server to move the
  date.
- **Read-only answering.** The API and the evaluation use a database role that cannot write.
- **Default passwords: fine on a laptop, not beyond it.** The read-only role's password is written in
  a migration, in `db.py` and in `docker-compose.yml`; the owner's is in `docker-compose.yml` and
  `db.py`. The database port is published to this machine only (`127.0.0.1`). What to change before the system
  leaves the laptop is in the [runbook](04_runbook.md#8-before-this-leaves-the-laptop).
- **Filing text is data, not instructions.** Every prompt says so, passages are marked as quoted
  material, and an LLM reply is never run as code. The as-of date and the arithmetic stay outside
  the LLM's reach whatever a filing says.
- **Keys** live in `.env` and `.env.dev`, which are never committed. They are left out of traces,
  errors and API replies. API messages also hide addresses and file paths.
- **SEC fair access.** The download client stays below the SEC's ten requests per second and always
  identifies itself.
- **Licences.** CUSIP and ISIN identifiers are not stored.

---

## 17. Limits

| Limit | Consequence |
|---|---|
| Two fiscal years, ten companies | Growth over several years cannot be answered |
| Company totals only | Product and segment figures come from text, not from tagged facts |
| Quarterly cash flow is not derived | Most such questions are declined |
| Many chunks lack their table's "(in millions)" note | A correct "$416,161 million" can be rejected; the bare figure passes |
| `all_words` keyword search is strict | It finds rows for 4 of the 26 text questions |
| A question with a word that the numbers lane does not know gets no plain figure | Some fair questions get passages instead, or a refusal |
| Net sales of Costco, Deere and Caterpillar are not held as facts | Declined; total revenue is not given in their place |
| Hybrid questions, needing number and text | Only the text lane runs, unless the agent is on |
| Financial-statement notes are not loaded | Questions about accounting details may find nothing |
| No prices, no analyst estimates, no call transcripts | Refused |
| One machine, no login, no cache, no queue | Not ready for many users |

---

## 18. Differences from the original designs

The first design (`docs/implementation/archive/design_us.md`) and the R1 design are kept as records
of intent.

**From the R1 target design**

| Area | Planned | Built | Why |
|---|---|---|---|
| Later rows of the results table | Built on the reranker row | All built on `today` | The reranker is the slowest step; every row would wait for it |
| Parent-child comparison | Against small chunks | An extra row, `child_chunks` | Otherwise two things change at once |
| Models | On a GPU server | In this process so far; HTTP clients ready | The server was not reachable |
| Dropping repeated chunks | By word overlap | Overlap of at least 80% **and** every number also in the kept chunk | Two years of the same table look alike but hold different figures. Overlap alone would have dropped 20,539 pairs; the rule drops 4,545 |
| Number check | The digits must match | Digits and scale word must match; a reply cut off by the length limit fails | "$416,161 billion" against a table in millions passed before |
| Model servers checked | When the program starts | On `GET /health` and before each evaluation run | Exact numbers still work without any model |
| Agent's figures | Match any result | Match a source cited in the same sentence | A right number beside the wrong source misleads |
| Trace of an exact number | With the SQL query used | The result, and the name of the fixed lookup with its arguments | The SQL never depends on the question, so the name is enough to run it again |
| Agent on product questions | Not foreseen | Metric tools withheld | They hold company totals only |
| Graph questions F29 to F32 | Expected to be answerable | Not answerable from the filings | The filings do not name those companies |
| Cost of LLM calls | In the trace | Tokens in the trace, cost in the report | Prices change |

**From the first design**

| Area | Planned | Built | Decision |
|---|---|---|---|
| Router | LLM | Rules by default; LLM as an option | ADR-0014 |
| Segment figures | From tagged data | From filing text | ADR-0013 |
| Financial-statement notes | Indexed | Left out | ADR-0023 |
| Prices | Loaded | Tables empty | No Tiingo key |
| Press-release figures | Loaded as preliminary | 63 rows wait for a human check | ADR-0005 |

An ADR (architecture decision record) is a short note with one decision and its reasons; see
[adr/](adr/README.md).
