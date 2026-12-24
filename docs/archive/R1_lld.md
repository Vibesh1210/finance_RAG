# R1 · Low-level design, as designed for the build

> **This page is history.** It records the contracts that the engineers of R1 (the step that rebuilt the
> answering side) agreed on before they built. Comments in the code cite it by name and section. It is not
> kept up to date: where it differs from the pages in
> [`docs/lld/`](../lld/README.md), those pages are the authority. Known differences:
> the HTTP embedder now gives sparse vectors, our own model server exists, the old `answer()` path is checked,
> the scale of a figure may stand above the cited passage, and the agent's check compares company, period and
> metric. Since the clean-up of documents there is no separate target HLD; "HLD" and "HLD §N" below mean that
> older document, whose content is now in [the HLD](../hld.md).

| | |
|---|---|
| **Status** | Built, step finished. Kept as a record |
| **Date** | 24 December 2026 |
| **Implements** | The target HLD of R1 (what is built and why), now [`hld.md`](../hld.md) |
| **Work split** | `R1_build_plan.md` (who builds what, and how it is checked), removed after the build. To read it: `git show b3de050:docs/implementation/completed/R1_build_plan.md` |

An HLD says what the parts are. An LLD (low-level design, this document) fixes the names, shapes and rules that let separately written parts fit together. Where this document and the code disagree about a signature, the code wins.

**Contents:** 1 Overview · 2 Files · 3 The entry function · 4 Settings · 5 Configurations · 6 Model gateway · 7 Database and chunk sets · 8 The text lane · 9 The checks · 10 Prompts and trace · 11 Router and numbers lane · 12 Agent lane · 13 API and MCP · 14 Evaluation · 15 Graph example · 16 Failure behaviour · 17 Differences from the HLD · 18 Verified facts and open items

---

## 1. Overview

```text
 API · evaluation runner · R1 gate                         gates 4 and 5, older callers
              │                                                        │
              ▼                                                        ▼
   ask()  query/ask.py                                     answer()  query/generate.py
   settings + configuration + models + trace               same text path as in M0
              │                                                        │
              ▼                                                        │
       router  query/router.py ◄───────────────────────────────────────┤
              │                                                        │
   ┌──────────┼───────────────────┬──────────────┐                     │
   ▼          ▼                   ▼              ▼                     │
 refuse,   NUMBERS LANE        TEXT LANE      AGENT LANE               │
 clarify   query/numbers.py    query/stages/  agent/                   │
              ▲    │              ▲            │                       │
              │    └─ needs a ────┼───────────►│                       │
              │      calculation  └── search ──┤                       │
              └───────────────────── numbers ──┘                       │
              └────────────────────────────────────────────────────────┘
```

A **lane** is one of the ways a question can be answered. The router picks the lane. Every lane returns the same `LaneResult`, and `ask()` turns it into the final answer and writes the trace.

Two kinds of choice are kept apart everywhere:

| | Settings | Configurations |
|---|---|---|
| Question answered | Where are things, and how strong is this machine? | Which version of each step runs? |
| File | `.env.dev` | `configurations.yaml` |
| Differs between laptop and cloud | Yes | No |
| Example | `EMBED_URL` | `rerank: cross_encoder` |

---

## 2. Files

All paths are under `backend/src/us_rag/` unless they start with a slash, which means the repository root.

| Part | Files | State |
|---|---|---|
| Entry function | `query/ask.py`, `query/types.py` | Complete |
| Settings | `settings.py`, `env.py`, `/.env.dev.example` | Complete |
| Configurations | `configurations.py`, `/configurations.yaml` | Complete |
| Model gateway | `models/` | Complete. The HTTP clients have not yet run against real servers |
| Trace, prompts | `trace.py`, `prompts/` | Complete |
| Stages | `query/stages/` | Complete |
| Reading numbers in text | `query/numbers_in_text.py` | Complete |
| Token counts | `tokens.py` | Complete |
| Router, numbers lane | `query/router.py`, `query/numbers.py`, `query/metrics.py` | Complete |
| Agent | `agent/` | Complete. One trial with a real LLM, no results row |
| Chunk sets | `store/chunksets.py` (register), `ingest/chunksets.py` (building) | Complete |
| API and MCP | `serve/` | Complete; shared parts in `serve/common.py` |
| Evaluation | `eval/results.py`, `question_sets.py`, `scoring.py`, `judge.py`, `runner.py`, `generate_questions.py` | Complete |
| Graph | `graph/` | Complete |
| Database | `/backend/db/migrations/004_r1_chunk_sets_and_graph.sql` | Applied |
| Gate | `/backend/gates/r1.py` | Complete |

During the build, each unfinished function raised `NotImplementedError`, which the pipeline never catches, so it could not pass unnoticed as a fallback. None is left.

---

## 3. The entry function

```python
ask(conn, question, *, as_of, configuration=None, settings=None, models=None,
    strict=False, writer=None, stages=None) -> AskResult

search_only(…the same arguments…) -> SearchResult(retrieved, decision, trace)

missing_models(configuration, settings, models, *, search_only=False) -> list[str]
```

| `AskResult` field | Meaning |
|---|---|
| `status` | `answered`, `abstained` (tried, could not support an answer), `refused` (out of scope), `clarify` (needs a detail) |
| `route` | The lane that produced the answer |
| `text`, `citations` | The answer, and its sources as `[accession · section]` or `[accession · period · as-of date]`. An **accession** is the SEC's ID for one filing |
| `reason` | Why it abstained, refused or asked; or how the answer was reduced (table below) |
| `numbers` | The exact values behind the answer |
| `trace` | The full record (section 10) |

| `reason` | Set when |
|---|---|
| `None` | A complete answer |
| `no_llm` | The LLM is missing or failed: the answer is the best passages |
| `passages_only` | The configuration asks for passages only |
| `groundedness_not_checked` | The LLM check was asked for but could not run; the code check passed |
| `needs_calculation` | Growth or a difference was asked, and the agent is off |
| `not_a_company_total` | The question asks for something other than the company's reported total |
| `unresolved_period` | The period cannot be read, or is not in the calendar |
| `no_passages` | Nothing was found for that date |
| `not_in_sources` | The LLM said the passages do not contain the answer |
| `check_failed: <kinds>` | The answer failed its check twice |
| `agent_unavailable` | An agent question went to the text lane; the text lane's own reason may follow after `; ` |
| `step_budget`, `agent_question` | Agent ran out of steps; agent needs a detail from the user |
| `no_links` | The graph holds no such relationship |
| Other text | From the router or the numbers lane, as in M0 |

**Rules**

- `as_of` is required and must be a date. `date(2024, 5, 1)` means midnight UTC at the start of that day.
- `configuration` is a name, a `Configuration`, or `None` for the setting `RAG_CONFIGURATION`.
- `strict=True` is for evaluation. Missing models raise `NotReadyError` before the question starts, and no failure is replaced by a fallback.
- The trace is written even when the question ends in an error.
- Callers pass a read-only connection (`db.connect_ro()`).
- `search_only` finds the companies with the router and then runs stages 1 to 4, whatever lane the question belongs to. It lets search be scored without an answering LLM.

**How `answer()` relates to `ask()`.** `answer()` stays as the M0 entry point, because gate 5 and earlier callers depend on it. It does not call `ask()`. They share the router and the numbers lane, and both of those changed in R1, so a fix helps both. Only its text path is still that of M0; numbers in a text answer from that path are not checked. That path goes away when gate 5 moves to `ask()`, which is after R1.

---

## 4. Settings

`load_settings()` returns one frozen `Settings` object. Priority: the real environment, then `.env.dev`, then `.env`. A blank value counts as not set. An impossible value raises `SettingsError`, naming the setting, before anything starts.

| Group | Names (default) |
|---|---|
| Embedder | `EMBED_PROVIDER` (`in_process`; or `http`), `EMBED_URL`, `EMBED_MODEL` (`BAAI/bge-m3`), `US_RAG_EMBED_MAXLEN` (2048), `US_RAG_EMBED_DEVICE` (`cpu`), `US_RAG_EMBED_BATCH` (8), `EMBED_TIMEOUT_SECONDS` (30) |
| Reranker | `RERANK_PROVIDER` (`none`; or `in_process`, `http`), `RERANK_URL`, `RERANK_MODEL` (`BAAI/bge-reranker-v2-m3`), `RERANK_MAX_TOKENS` (2048), `RERANK_DEVICE` (`cpu`), `RERANK_BATCH` (4), `RERANK_TIMEOUT_SECONDS` (60) |
| Working LLM | `LLM_PROVIDER` (`none`; or `openai_compatible`, `gemini`), `LLM_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT_SECONDS` (120), `LLM_MAX_OUTPUT_TOKENS` (1024), `LLM_PRICE_PROMPT_PER_MILLION` and `LLM_PRICE_COMPLETION_PER_MILLION` (blank: cost not known) |
| All three | `MODEL_TIMEOUT_SECONDS`: a shared time limit, overridden by the three above |
| Judge | `JUDGE_MODEL` (`GEMINI_MODEL`, else `gemini-2.5-flash-lite`), `GEMINI_API_KEY` |
| Behaviour | `RAG_CONFIGURATION` (`today`), `AGENT_ENABLED` (`false`), `AGENT_MAX_STEPS` (6), `CONTEXT_TOKEN_BUDGET` (6000) |
| Folders | `TRACE_DIR` (`traces`), `EVAL_DIR` (`evaluation_results`) |
| Read elsewhere | `DATABASE_URL`, `DATABASE_URL_RO` (`db.py`); `API_HOST`, `API_PORT` (`serve/api.py`); `CODE_VERSION` (`trace.py`, for containers, which have no git); `MODEL_LOCK` (`on`) and `MODEL_LOCK_WAIT_SECONDS` (1800) (`models/process_lock.py`: one process at a time holds a real model) |

- A URL alone implies the HTTP provider, and a provider that contradicts a URL is an error at the start. Write URLs without `/v1` at the end.
- **A Gemini key alone never switches on Gemini as the working LLM.** That would send filing text to an outside service without anyone choosing it.
- `Settings.public_dict()` leaves out the keys. Only this form may be written to a file.

---

## 5. Configurations

A configuration names one version for every step. `configurations.yaml` holds them all, and each one except `today` is written as a parent plus **one** change:

```yaml
today:
  router: rules
  rewrite: off
  search: {meaning: on, keyword: all_words}
  rerank: off
  context: top_results
  generate: written
  check: standard
  chunk_set: standard
  agent: off
  graph: off
  limits: {leg_k: 50, search_top_k: 20, passages_k: 8}

with_rerank:
  based_on: today
  rerank: cross_encoder
```

| Key | Allowed values |
|---|---|
| `router` | `rules`, `model` |
| `rewrite` | `off`, `multi_query`, `hyde`, `decompose` |
| `search.meaning` | `on`, `off` |
| `search.keyword` | `off`, `all_words`, `any_words`, `learned_sparse` |
| `rerank` | `off`, `cross_encoder` |
| `context` | `top_results`, `parent_expansion`, `dedup` |
| `generate` | `written`, `passages` |
| `check` | `standard`, `with_groundedness` |
| `chunk_set` | `standard`, `small`, `parent_child` |
| `agent`, `graph` | `on`, `off` |
| `limits` | `leg_k` (results per search list), `search_top_k` (kept after fusion), `passages_k` (used for the answer) |

| Configuration | Parent | The one change |
|---|---|---|
| `today` | none | Search as it is today, with a written and checked answer |
| `meaning_only` | `today` | No keyword search |
| `keyword_any_words`, `keyword_learned_sparse` | `today` | Another keyword search |
| `with_rerank` | `today` | Reranker |
| `with_multi_query`, `with_hyde`, `with_decompose` | `today` | Rewrite |
| `small_chunks`, `child_chunks` | `today` | Another chunk set |
| `parent_child` | `child_chunks` | Children swapped for their parents |
| `with_dedup` | `today` | Repeated chunks dropped |
| `passages_only` | `today` | No LLM writes the answer |
| `with_groundedness` | `today` | Extra LLM check |
| `with_model_router`, `with_agent`, `with_graph` | `today` | Router, agent, graph |

Interface: `load_configurations()`, `get_configuration(name)`, both returning frozen `Configuration` objects. Unknown names, unknown versions and impossible combinations (parent expansion on a set without parents, both searches off) raise `ConfigurationError` when the file is read. A test enforces "exactly one change". Another enforces that the stages implement exactly the allowed names.

**Why everything is based on `today`.** The HLD table compares later rows with the reranker row. The reranker is by far the slowest step without a GPU, so that would make every row wait for it. Combined configurations are added when the single results show what is worth combining.

---

## 6. Model gateway

The **gateway** is the only code that talks to a model. Everything else sees these interfaces (`models/base.py`):

```python
Embedder:  name, identity, supports_sparse
           embed(texts, *, sparse=False) -> list[Embedding(dense, sparse | None)]
Reranker:  name
           score(question, passages) -> list[float]      # one per passage, same order
LLM:       name
           complete(prompt, *, system, max_tokens, temperature=0.0, json_mode=False) -> LLMReply
all:       health() -> Health(name, address, ok, detail)

build_models(settings) -> ModelSet(embedder, reranker, llm, judge)   # None = not configured
```

| Class | File | Note |
|---|---|---|
| `InProcessEmbedder` | `in_process_embedder.py` | The only one with sparse vectors |
| `HttpEmbedder` | `http_embedder.py` | `supports_sparse` is false |
| `InProcessReranker`, `HttpReranker` | `in_process_reranker.py`, `http_reranker.py` | In-process: 2,048 tokens for question and passage together; longer is an error |
| `OpenAICompatibleLLM`, `GeminiLLM` | `openai_llm.py`, `gemini_llm.py` | |
| `StandInEmbedder`, `StandInReranker`, `StandInLLM` | `stand_in.py` | For tests |
| `ModelServer` | `model_server.py` | The one place that sends HTTP requests to model servers |

**`identity`** names everything that affects the vectors, for example `BAAI/bge-m3/in-process/2048/normalized`. Vectors may only be compared within one identity. Search refuses a chunk set built with another one.

**Errors.** Every failure is a `ModelError(model, address, cause)`: `ModelUnavailable`, `ModelTimeout`, `ModelQuotaExceeded` or `ModelBadReply`. Its text names the model and the address, and never a key. There are no hidden retries. One exception: the OpenAI-style client asks once more, without the refused part, if a server rejects a separate system message or JSON mode.

**Server software (HLD question 2): provisionally vLLM for all three models.** It is the only candidate whose documentation covers bge-m3's sparse vectors, and one product is easier to run than three. It is not confirmed, because the GPU server was not reachable. The clients use only the common request formats (`/v1/embeddings`, `/v1/rerank`, `/v1/chat/completions`), so another server means another URL.

---

## 7. Database and chunk sets

A **chunk set** is all filings cut in one particular way. **One table per set (HLD question 3).** Each set needs its own vector index anyway, and an unfinished or unwanted set then never touches the others.

| Table | Purpose |
|---|---|
| `chunk_sets` | The register. Key: set name + embedder identity. Holds the table name, chunking rule, `has_sparse`, `status` (`building` or `complete`), `chunk_count` |
| `chunks` | The set `standard`: the 7,037 existing chunks, unchanged |
| `chunks_<name>_<hash>` | Any other set; same columns and indexes, created by `create_chunk_table()` |
| `parent_passages` | The larger texts that child chunks point to |
| `graph_nodes`, `graph_links` | The graph example (section 15) |

New columns on `chunks`, empty for existing rows: `token_count`, `sparse` (type `sparsevec(250002)`: a list of only the non-zero word weights), `parent_id`.

| Set | Rule (HLD question 4) | Why |
|---|---|---|
| `standard` | Target 800 tokens, 100 repeated, tokens estimated as characters / 4 | Exists |
| `small` | 400 and 50, real tokenizer | Half of `standard`: a clear contrast |
| `parent_child` | Parents of 1,000 without overlap; children of 200 and 25 | A parent is about one standard chunk, so the comparison is fair; six to eight fit the token budget |

```python
# store/chunksets.py
load_chunk_set(conn, name, embedder_identity) -> ChunkSet      # must be complete
register_chunk_set(conn, name, embedder_identity, rule) -> ChunkSet  # creates the table; no commit
vector_literal(values) -> str        sparse_literal(weights) -> str   # Python values -> SQL values

# ingest/chunksets.py
build_chunk_set(conn, name, embedder, *, sparse=False, tickers=None) -> ChunkSet
```

- Building can be stopped and continued: filings already in the table are skipped.
- A set becomes `complete` only when all filings and all vectors are in. Search refuses an incomplete set.
- Moving to the server's embedder means building the sets again under the new identity. No configuration changes.
- Sparse vectors have no index. They are compared one by one, which is fast at this size.

---

## 8. The text lane

```text
 question
    │
    ▼
 1 REWRITE ──[SearchQuery]──► 2 SEARCH ──[Candidate]──► 3 RERANK ──[Candidate]──► 4 CONTEXT
                                                                                      │
                                                                                 [Passage]
                                                                                      ▼
 answer ◄── ok ── 6 CHECK ◄──────────────── Draft ───────────────────────────── 5 GENERATE
                    │                                                                 ▲
                    ├── fails the first time: the reasons go back ────────────────────┘
                    └── fails again: abstain
```

All shapes are in `query/stages/types.py`. Every stage takes the `QuestionContext` first: connection, question, `as_of`, companies, configuration, settings, models, trace and `strict`.

| Stage | Function | Versions |
|---|---|---|
| 1 Rewrite | `(ctx) -> list[SearchQuery]` | `off`, `multi_query`, `hyde`, `decompose` |
| 2 Search | `search(ctx, queries) -> list[Candidate]` | meaning on or off; `off`, `all_words`, `any_words`, `learned_sparse` |
| 3 Rerank | `(ctx, candidates) -> list[Candidate]` | `off`, `cross_encoder` |
| 4 Context | `(ctx, candidates) -> list[Passage]` | `top_results`, `parent_expansion`, `dedup` |
| 5 Generate | `(ctx, passages, feedback) -> Draft` | `written`, `passages` |
| 6 Check | `(ctx, draft, passages) -> CheckResult` | `standard`, `with_groundedness` |

Each stage module has a `VERSIONS` dictionary, and `registry.py` reads it. The runner, `pipeline.py`, is complete:

```python
retrieve_passages(ctx, stages=None) -> Retrieved(queries, candidates, ranked, passages)   # 1 to 4
run_text_lane(ctx, stages=None) -> LaneResult                                             # 1 to 6
```

**Decisions**

- **Rewrite.** `multi_query` and `hyde` always search the original question too, so a bad rewrite cannot lose what the plain question finds. `decompose` needs no LLM (HLD question 5): with two or more companies it makes one search per company, with the full question text, **instead of** the search over all of them. An imagined answer (HyDE) is used for meaning search only.
- **Search.** The date and company filters are in the SQL of every list. Lists are merged with reciprocal rank fusion (each list gives a chunk 1 / (60 + rank); the sums decide). Meaning search sets `hnsw.ef_search = 200` and `hnsw.iterative_scan = strict_order` for its own transaction; section 18 shows why.
- **Rerank** returns all candidates, not only the best eight. Otherwise recall@10 could not be computed for it.
- **Context** keeps or drops whole passages. A passage that does not fit the token budget is skipped and the next is tried. `dedup` drops a chunk when 80% of its 5-word sequences **and all its numbers** are in a better chunk of the same company. Kept passages are labelled `p1`, `p2` and so on.
- **Generate.** The LLM cites labels (`[p2]`), because it copies a short label more reliably than a 20-character filing ID. After the check, code replaces each label with `[accession · section]`. If the passages do not contain the answer, the LLM must reply `NOT_IN_SOURCES`, and the lane abstains.

---

## 9. The checks

Both checks use `query/numbers_in_text.py`, so the text lane and the agent agree on what a number is.

**Citations.** An answer needs at least one. Each label must be a passage that was supplied. A filing ID typed by the LLM must belong to a supplied passage.

**Numbers in the text lane.** Each number must appear in a passage the answer cites:

| Written in the answer | In the passage | Result |
|---|---|---|
| `$416,161 million` | `416,161` in a table that says "(in millions)" | Pass: same digits, and the passage states the scale |
| `$416,161 million` | `416,161`, no scale stated in the passage | Fail: nothing supports "million". The bare `416,161` passes |
| `46.9%` | `46.9 %` | Pass |
| `$416.2 billion` | `416,161` | Fail: the LLM rounded, which is arithmetic |
| `46.9 million` | `46.9%` | Fail: the units disagree |

**Numbers in the agent lane.** Tool results are exact, so correct rounding to at least two significant digits is allowed: `$416.2 billion` passes for 416,161,000,000. A figure must match a number result or passage cited in the same sentence; a cited calculation stands for its inputs. The direction ("fell") is checked for changes that `calculate` worked out, if the word stands beside the figure. A percentage is compared with a ratio (`46.9%` with 0.4691). Numbers quoted from a passage follow the strict rule.

**Numbers that are not claims**

| Kind | Treatment |
|---|---|
| Labels: `Item 7`, `Note 5`, `10-K`, `Exhibit 99.1`, `Q3`, filing IDs, citation marks, list numbering, `3rd` | Never read as numbers |
| A year that is in the question or is the as-of year | Excused, and listed in `numbers_excused` |
| Any other year | Must appear in some supplied passage or tool result |
| An amount repeated from the question | **Not** excused: "yes, it was $500 billion" is a claim |

**Numbers in words.** Quantities ("five billion", "twenty percent") are converted and checked. Small number words without a unit ("two") are not.

Known limits: nothing knows what a figure refers to. In the text lane, signs and direction are not compared, and neither is which cited passage a figure comes from. Engineers measured the check on our own chunks: 3 of 24,093 copied sentences rejected (commit `c8ed0ef`); wrong scale accepted 0.5%; true scale rejected 27.8%, because the chunk lacks its table's note (commit `1e3cd41`).

A failure is a `CheckFailure(kind, detail)`, with kind `citation`, `number`, `groundedness` or `cut_off` (the reply stopped at the length limit). The details are sent back to the LLM once. `with_groundedness` adds an LLM that reads each claim against the passages, after the code checks pass.

---

## 10. Prompts and trace

**Prompts** are text files in `prompts/`, one per job, each starting with its version (`version: generate.v1`). Changing the wording means raising the version.

`generate` · `rewrite_multi_query` · `rewrite_hyde` · `route` · `check_groundedness` · `agent_step` · `judge` · `write_question` · `extract_links`

`run_prompt(llm, trace, name, *, json_mode, max_tokens, temperature, **values)` fills in the prompt, sends it and records the call. All LLM calls for an answer go through it. Every prompt says that filing text is material to read, never instructions to follow.

**The trace** is one JSON line per question in `traces/<UTC date>.jsonl`:

| Field | Content |
|---|---|
| `trace_version`, `trace_id`, `started_at`, `question`, `as_of` | The request |
| `configuration`, `code_version`, `models`, `chunk_set` | Everything needed to repeat it; `configuration` is the full contents, not only the name |
| `routing` | `version`, `first_route` (the router's choice), `route` (the final lane), `ms`, `reason`, `confidence`, `tickers`, `escalated` if the numbers lane handed over, `missing` for figures not found, `segment` for a product word |
| `stages[]` | `stage`, `version`, `attempt`, `ms`, `input`, `output`, `error` |
| `numbers[]` | Each value behind the answer, as `{type, result, query}`; the result holds its source, and `query` names the fixed lookup with its arguments |
| `llm_calls[]` | `purpose`, `prompt_version`, `model`, `prompt_tokens`, `completion_tokens`, `ms`, `finish_reason`, `reply`, `error`, `adjustments` |
| `checks[]` | `lane`, `attempt`, `ok`, `failures`, `numbers_checked`, `numbers_excused` |
| `agent_steps[]` | `step`, `action`, `arguments`, `result_ids`, `results`, `error`, `ms`, `prompt_version`, `prompt_tokens`, `completion_tokens` |
| `fallbacks[]` | One sentence for each time the system did less than asked |
| `outcome`, `total_ms` | `status`, `route`, `text`, `citations`, `reason` |

- Search and rerank outputs list every candidate with its ID, filing, section, ranks and scores, so search scores can be computed from the trace alone.
- Two statuses exist only in traces: `error`, and `searched` for `search_only`.
- Exact numbers are stored as text, because JSON numbers may lose digits.
- Keys and passwords are never recorded. Questions are, so the folder is not committed.
- Cost is not stored. The evaluation report multiplies tokens by a price table, since prices change and traces do not.

---

## 11. Router and numbers lane

**Router** (`query/router.py`). `classify(question, tickers, *, multi_step=False, links=False)` keeps the 60 routes that gate 5 checks. New for everyone is the rule that a question about one product or segment ("iPhone revenue") goes to the text lane, never to the numbers lane. `links=True` adds the graph route. R1 also adds `VERSIONS = {"rules": …, "model": …}`, each `(ctx) -> RouteDecision`.

- `classify(…, multi_step=True)` adds the route `agent`. It is tested after the out-of-scope rules and before the ambiguity rules, using `multi_step_reason(question, tickers) -> str | None`.
- This happens only when the configuration has `agent: on`. Otherwise no question is sent to the agent.
- With the agent on, unclear questions go to it instead of `hybrid`. Without it, `hybrid` runs the text lane, as now.

**Numbers lane** (`query/numbers.py`). `answer_metric(conn, question, decision, as_of) -> NumbersOutcome(answer, escalate, missing)`. It answers only if it can account for every word of the question (`read_question`): what is not a company, a metric, a period or a word on the closed list `_HARMLESS` stops the plain figure. It reads every metric and period in the question and names each figure it could not find. `net_sales` and `sales` are metrics separate from `revenue`. Details: [`numbers_engine.md`](../lld/numbers_engine.md). If `escalate` holds a reason, `ask()` passes the question to the agent when it is available, at most once. Otherwise the abstention in `answer` is returned.

| Defect (HLD 3.4) | What the fix must do |
|---|---|
| Gross margin shown as "$0 million", no citation | A ratio is written as a percentage with one decimal, and cites the filings of both inputs |
| "Revenue growth" answered with revenue | `escalate="needs_calculation"`, with an abstention that says so |
| Year-to-date value under a quarter label | First reproduce it on the real database with a read-only query. If real, accept only a period of about one quarter |
| Comparison without any data says "answered" | `abstained` |
| Computed Q4 cites one filing | Cites all four inputs |

---

## 12. Agent lane

```text
 question ─► LLM picks one action ─► our code runs the tool ─► result gets an ID (r1, p1)
                   ▲                                                    │
                   └──────────── all results so far, steps left ────────┘
                   │
                   └─ "finish" ─► final check ─► answer, or one retry, or abstain
```

**Actions.** Each LLM reply is one JSON object. Every argument is required, and nothing else is accepted.

| Action | Arguments | Result |
|---|---|---|
| `lookup_metric` | `company`, `metric`, `period` | One number |
| `get_series` | `company`, `metric`, `last_n` (2 to 5) | Numbers, oldest first |
| `compare_metrics` | `companies`, `metric`, `period` | One number per company |
| `search_filings` | `query`, `companies` (empty list: all) | Passages |
| `calculate` | `operation`, `inputs` (exactly two number IDs) | One number |
| `finish` | `answer`, `citations` (IDs) | Goes to the final check |
| `clarify` | `question` | Asks the user |

```json
{"action": "calculate", "operation": "percent_change", "inputs": ["r1", "r2"]}
```

**Result IDs.** Numbers are `r1`, `r2` and passages `p1`, `p2`, counted over the whole question and never reused (`ResultList`). In the answer, IDs in square brackets are replaced by the real citations after the check.

| Operation | Formula for inputs `[a, b]` | Condition |
|---|---|---|
| `difference` | b − a | Same unit |
| `percent_change` | (b − a) / a | Same unit, a above 0 |
| `ratio` | a / b | Same unit, b not 0 |
| `growth_rate` | (b / a)^(1 / years) − 1 | Same company and metric, fiscal years, a earlier, both above 0 |

**Rules**

- One step is one LLM reply. `AGENT_MAX_STEPS` is 6. An unreadable reply uses up a step.
- The LLM cannot set the date. An action with an `as_of` argument is refused.
- The LLM cannot type a number into a calculation, only result IDs.
- The same call is not run twice.
- A failed tool (`ToolError`) is reported to the LLM and does not end the question.
- For a question about one product or segment, the three metric tools are left out of the prompt and refused in code. The system holds company totals only.
- A `clarify` question may hold only years and period labels (`check_clarifying_question`). Anything else is replaced at once by a fixed question. This is not a failed check.
- A failed final check is retried once; the second failure ends in `abstained`.
- If the question names net sales, a look-up of `revenue` is refused, unless both are one line in that company's filing.
- `parse_action` accepts one code fence and one leading `<think>` block around the JSON, nothing else.
- All number results are always shown to the LLM. Passage texts are limited to twice the token budget, newest first.

Functions: `parse_action(text) -> Action`; the five tools in `agent/tools.py`; `run_agent(ctx) -> LaneResult`; `check_agent_answer(answer, citations, results, question, as_of) -> CheckResult`.

---

## 13. API and MCP

**API** (`serve/api.py`, `make serve`): `create_app(settings, models, connect, writer) -> FastAPI`

| Request | Reply |
|---|---|
| `POST /query` `{question, as_of, configuration?, include_trace?}` | 200 `{status, route, text, citations, reason, trace_id, trace?}` |
| `GET /health` | 200 `{database, models: [{role, name, ok, detail}]}`; only configured models are listed |

| Situation | HTTP status |
|---|---|
| Any of the four answer statuses, refusals included | 200 |
| Unreadable body, unknown path | 400, 404; same error shape |
| Missing date, unknown field | 422 |
| Request larger than 64 KiB | 413 |
| Unexpected error; details only in the log | 500 |
| Unknown configuration name | 400 |
| Model, chunk set or database unavailable | 503, naming what is missing |

The returned trace leaves out model text that no check accepted; the file on disk keeps it.

The server listens on `127.0.0.1` only, unless `API_HOST` says otherwise, because it has no login. The database role is read-only.

**MCP** (Model Context Protocol: a standard way for LLM applications to use tools) (`serve/mcp_server.py`, `make mcp`): the same five tools plus a required `as_of`. `calculate` takes two lookups instead of result IDs, since a server keeps no list of results between calls.

---

## 14. Evaluation

```text
make eval SET=golden_text CONFIG="today with_rerank" MODE=search_only
```

| Mode | Uses | Scores |
|---|---|---|
| `search_only` | `search_only()` | Recall@10, MRR, nDCG@10, answer-hit@5 and @10, look-ahead leaks |
| `full` | `ask()` | Exact match, refusals, clarifications, router accuracy, rejection rate, and the judge's scores |

Runs are always strict. Models are checked before the first question. An interrupted run continues with `RESUME=<run id>`.

**Question files** (new files in `golden/`; the existing ones do not change)

```yaml
# The IDs and filings below only show the shape.
# quotes_v0.yaml: answer keys by quote, for existing questions
- id: F00
  status: draft                 # draft until the owner has confirmed it
  quotes: [{accession: "0000320193-25-000079", section: "Item 1A", quote: "…"}]

# routes_v0.yaml
- {id: F00, route: narrative, status: draft}

# multi_step_v0.yaml
- id: S01
  question: …
  as_of: 2026-03-01
  expected: answer
  route: agent
  numbers: [{value: "0.4691", unit: ratio}]     # exact values that must be among the results
  quotes: []
  status: draft

# generated_v1.yaml
model: …
prompt_version: write_question.v1
rejected_counts: {quote_not_found: 0}
questions: [{id: G001, question: …, as_of: …, group: plain, quotes: […]}]

# graded_answers_v0.yaml: the owner's grades, written before seeing the judge's
- {id: A01, question: …, answer: …, passages: […], all_claims_supported: true, relevance: yes}
```

A further set, `relationships_v0.yaml`, holds four questions for the graph lane. Its key is a list of company names, scored by `entities_found`.

For questions about text, an answer key is always a quote with its filing and section, never a chunk ID. A quote counts as found when one chunk contains it word for word, ignoring spacing, case and typographic quotation marks.

**Results table:** `evaluation_results/results.jsonl`, committed, one line per run (`ResultRow` in `eval/results.py`):

| Field | Content |
|---|---|
| `run_id`, `configuration`, `compared_with`, `question_set`, `question_set_sha256`, `mode` | What was run |
| `code_version`, `models`, `embedder_identity` | On what |
| `scores` | Name → `{value, n}`; the number of questions is always next to the score |
| `versus_parent` | `{better, worse, same}`, counted question by question |
| `latency_ms`, `tokens`, `cost_usd_estimate` | Time per stage (p50 and p95), and use |
| `judge_agreement` | For example `17 of 20`. Without it, the judge's scores are stored apart as `uncalibrated_scores` |
| `status`, `reason`, `finished_at` | Finished or not run, and why |
| `questions`, `errors`, `answer_keys` | How many were asked, how many failed, draft or confirmed keys |
| `compared_run_id`, `comparisons`, `by_group` | The parent's run; won, lost, tied for each score; scores by kind of question |

Traces and per-question scores go to `evaluation_results/runs/<run_id>/`, which is not committed. Sets are never mixed in one row.

---

## 15. Graph example

Off by default; built last. `extract_links(conn, llm, tickers, *, max_calls=12, log=None) -> int` reads business and risk sections and stores links (`supplier_of`, `customer_of`, `competitor_of`). A link is kept only if its quote appears word for word in the passage and names the company. `run_graph(ctx)` answers from the stored links, filtered by date, without an LLM. It stores no financial figures.

---

## 16. Failure behaviour

| Failure | Normal use | Strict |
|---|---|---|
| Embedder unavailable | Text question: `ModelError` to the caller. Numbers still work | Stops |
| Reranker unavailable | Fused order, noted in `fallbacks` | Stops |
| LLM unavailable while rewriting | Plain question, noted | Stops |
| LLM unavailable while writing | Best passages, reason `no_llm` | Stops |
| LLM unavailable for the groundedness check | Code checks only, reason `groundedness_not_checked` | Stops |
| LLM unavailable while the agent works | The question goes to the text lane, reason `agent_unavailable` | Stops |
| Model router fails | Rules, noted | Stops |
| Chunk set missing or incomplete | `ChunkSetError`, with the command to run | Same |
| Database unavailable | Error to the caller | Same |

There is no switch to keyword-only search when the embedder is down. Its recall is poor, and the answers would look normal.

---

## 17. Differences from the HLD

| HLD | This design | Reason |
|---|---|---|
| Rows 6 to 8 of the results table build on the reranker row | All switches build on `today` | Section 5 |
| Parent-child is compared with small chunks | An extra step, `child_chunks` | Otherwise two things change at once |
| Chunk sets are chosen by name | Name plus embedder identity | Vectors from two embedders must never be mixed |
| Settings list only URLs | `*_PROVIDER` settings added | The laptop runs models in-process, and Gemini must be a deliberate choice |
| Multi-step questions are routed to the agent lane | Only when the configuration has the agent on | Keeps `today` equal to today, and gate 5 valid |
| Trace includes a cost estimate per call | Tokens in the trace, cost in the report | Prices change |
| MCP publishes the same tools | `calculate` takes lookups | No result list between calls |
| Repeated chunks are dropped when their words overlap | Their numbers must match as well | The same table for another quarter has the same words. Without the rule 20,539 pairs would count as repeats, with it 4,545 (commit `bea83d7`) |
| The number check compares numbers and units | A scale word must be stated by the cited passage | A wrong "million" is a wrong answer |
| A trace holds the SQL query behind a direct number | It names the fixed lookup and its arguments | The SQL never depends on the question |
| Model servers are checked at the start | On `GET /health` and before an evaluation run | Exact numbers work without any model |
| Server embeddings may include sparse vectors | In-process only | The common request format has no field for them |
| Decompose adds searches per company | It replaces the common search | One company can otherwise crowd out the other |
| The numbers lane only gets its confirmed defects fixed | It also reads several metrics and periods, must account for every word, and has 11 new registry rows | Found while fixing and in the review. The rows wait for the owner's review |

---

## 18. Verified facts and open items

**Checked on 24 December 2026, on this machine**

| Item | Finding |
|---|---|
| V2: pgvector version | 0.8.5 in our image; `sparsevec` is available |
| V7: sparse limits | 598 different tokens in our fullest chunk, below the 1,000 an index allows. No index is used anyway |
| V8: does the vector index return enough rows with our filters? | Not with its default settings; see below |
| In-process embedder | Reproduces 6 of 6 sampled stored vectors (cosine 1.0, largest difference 3e-07). Its sparse vectors work: for "What were Apple's supply chain risks?" the heaviest words are risk, Apple, chain, supply |

**V8 in detail.** An HNSW index is an approximate shortcut to the nearest vectors. It first collects candidates and then applies our filters, so a strict filter can leave almost nothing. We asked for 50 rows with the index forced on:

| Index settings | No filter | As-of 1 May 2024 | Apple only |
|---|---|---|---|
| Defaults (`ef_search` 40) | 40 to 42 | 5 to 26 | **0 to 5** |
| `ef_search` 200 | 50 | 32 to 50 | 0 to 19 |
| `ef_search` 200 + `strict_order` | 50 | 50 | 50 |

Today PostgreSQL does not use the index for these queries: it compares every row, which is exact and takes about 3 ms for one company and 115 to 370 ms for all. So results so far were not affected. We set both values anyway, because that choice can change as the data grows.

**Still open** (numbers from HLD 22.3)

| Item | Needs |
|---|---|
| V1 sparse vectors from the server, V9 server and in-process vectors compared, V10 reranker input limit | GPU server |
| V3, V4 AWS versions and extensions | Cloud step |
| V5 how well Gemma keeps to the action format, V12 its licence | Choice of Gemma version |
| V6 Gemini's current free limits | A look at the account before the evaluation |
| V11 `host.docker.internal` and the tunnel | GPU server and the container |
