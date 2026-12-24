# R1 · Build plan

| | |
|---|---|
| **Date** | 24 December 2026 |
| **Design** | The low-level design of R1, called "LLD" below, and its high-level design. The system as it was built: [`02_hld.md`](../../production/02_hld.md) and the pages in `docs/production/lld/` |
| **State** | **Finished on 24 December 2026.** Kept as a record of how the work was divided and checked. What is still open: [`status.md`](../status.md) |

Read this first section, your own task, and the LLD sections it names. The docstring of each stub is its exact specification.

---

## 1. Working rules

**Boundaries**

1. Change only the files your task owns. All ownership is disjoint. If another file must change, do not change it: say so in your report.
2. Keep every published name, signature and data shape. Others are building against them.
3. Nobody edits: `pyproject.toml`, `uv.lock`, `Makefile`, `configurations.yaml`, `configurations.py`, `settings.py`, `env.py`, `trace.py`, `tokens.py`, `prompts/__init__.py`, `query/ask.py`, `query/types.py`, `query/generate.py`, `query/numbers_in_text.py`, `query/stages/types.py`, `query/stages/registry.py`, `query/stages/pipeline.py`, `store/chunksets.py`, existing migrations, `backend/tests/conftest.py`, existing files in `golden/`, `gates/`. After the parallel work these belong to integration.
4. Your own prompt file may be reworded (table in section 3). Raise its version when you do. Its `$values` must stay the same, because a test lists them.
5. Put your tests in new files named in your task. Existing test files change only where the task says so.

**Method**

6. Write the test first and see it fail. Tests use stand-in models, and never the network or a real model.
7. Plain Python. No LangChain or similar.
8. Fiscal periods come from `fiscal_calendars`; facts are never edited; every number comes from SQL or our code; every query on chunks, parents or links has `knowledge_time <= as_of` inside the SQL.

**Commands** (from any folder; `ROOT` = `/Users/vibeshkumar/Documents/finance_RAG/US_rag`, written out in full)

```text
uv run --no-sync --directory ROOT pytest -q backend/tests/test_yours.py
uv run --no-sync --directory ROOT ruff check backend/src backend/gates backend/scripts backend/tests
uv run --no-sync --directory ROOT pytest -q          the whole suite, about 3 seconds
uv run --no-sync --directory ROOT python backend/gates/r1.py
```

**Traps**

| Trap | What to do |
|---|---|
| Plain `uv sync` removes torch | Always `uv run --no-sync`. Never sync |
| 8 GB of memory, mostly in use | One process at a time may load bge-m3 or the reranker. A, B and H agree through the orchestrator who goes first |
| Gemini has few free requests | No Gemini calls while building. `.env.dev` selects Gemini, so a script that calls `ask()` without `models=` would use it. Tests are protected by `conftest.py`; scripts are not |
| CI has no torch | Import `torch`, `tokenizers`, `sentence_transformers` and `huggingface_hub` inside functions only. A test checks this |
| Gate 1 searches all source files for forbidden words | Do not write "truncate" or "truncated", `dateutil`, `DELETE FROM facts` or `UPDATE facts`, not even in a comment |
| YAML reads bare `on` and `off` as true and false | The configuration loader handles it; your own files should use quotes |
| The real database is shared | Tests use their own database. Only task B writes to the real one |
| The MCP library is version 2 | Most examples online are for version 1 and do not run |
| Strict `today` needs an LLM | Use `search_only`, or the configuration `passages_only` |

---

## 2. Baseline before R1

Recorded on 24 December 2026, before any change. The work is acceptable only if nothing here gets worse.

| Check | Result |
|---|---|
| `make check` | Lint clean; 107 unit tests pass |
| `make test-integration` | 37 pass |
| Gate 0 | 5 of 5 |
| Gate 1 | 8 of 8 |
| Gate 2 | **6 of 10.** Failing: 2 (spot checks, owner), 5 (prices, Tiingo key), 7 (preliminary rows, owner), 9 (supersession sign-off, owner) |
| Gate 3 | **4 of 5.** Failing: 5 (recall baseline not frozen, owner) |
| Gate 4 | 6 of 6 |
| Gate 5 | 7 of 7; router 60 of 60 |
| Database | 7,037 chunks, all with vectors; 41,175 facts; 389 documents |

The five failures wait for the owner. Do not try to make them pass.

After the skeleton: 273 tests pass, lint is clean, and gates 0 to 5 give the same results as above. Gate R1 passes 6 of 6. A copy of the database from before R1 is in `backups/usrag_pre_r1.dump` (not committed).

---

## 3. Tasks

Paths are under `backend/src/us_rag/`, tests under `backend/tests/`. "Uses" lists what is ready for you.

### A. Model gateway (LLD 6)

| | |
|---|---|
| **Owns** | `models/http_embedder.py`, `http_reranker.py`, `in_process_reranker.py`, `openai_llm.py`, `gemini_llm.py`; may modify `models/factory.py`, `in_process_embedder.py` |
| **Leaves alone** | `models/base.py`, `stand_in.py` |
| **Produces** | The five classes, with the constructors that exist now |
| **Tests** | `test_model_clients.py`, with `httpx.MockTransport` and a fake Gemini client: correct request, order kept, each of the four errors, time limit, no key in any message, `health()` |
| **Verify** | One manual run of the real reranker (about 2.3 GB to download): a passage that answers the question scores above one that does not. No Gemini call |

### B. Chunk sets and indexing (LLD 7)

| | |
|---|---|
| **Owns** | `ingest/chunksets.py`; may modify `ingest/narrative.py` |
| **Uses** | `store/chunksets.py`, `tokens.count_tokens`, `sections_for_document` |
| **Produces** | `cut_section`, `cut_section_with_parents`, `build_chunk_set`, `make index` |
| **Tests** | `test_build_chunksets.py`: sizes and overlap, children inside their parents, stop and continue, `complete` only when all is in, `standard` text and vectors never change |
| **Verify** | A small real run (`make index SET=small TICKERS=AAPL`), with time per chunk reported. Full runs take hours and are started by the orchestrator. `chunks` still has 7,037 rows |

The set `standard` is already registered by the migration.

### C. Search and rewrite (LLD 8)

| | |
|---|---|
| **Owns** | `query/stages/search.py`, `query/stages/rewrite.py`, `query/retrieve.py`; prompts `rewrite_multi_query`, `rewrite_hyde` |
| **Uses** | `run_prompt`, `sparse_literal`, `ChunkSet.has_sparse` |
| **Produces** | `any_words_leg`, `learned_sparse_leg`, `multi_query`, `hyde`, `decompose` |
| **Tests** | `test_keyword_legs.py`, `test_rewrite.py`; `test_search_stage.py` may be extended. Each leg: date filter, company filter, order; user text with `&`, `|`, `!` or quotes is harmless |
| **Verify** | On the real database, `any_words` returns rows for questions where `all_words` returns none |

`meaning` and `all_words` give the same results as before R1, and a test holds them there. Do not change them.

### D. Rerank and context (LLD 8)

| | |
|---|---|
| **Owns** | `query/stages/rerank.py`, `query/stages/context.py` |
| **Uses** | `ctx.require_reranker()`, `StandInReranker`, table `parent_passages` |
| **Produces** | `cross_encoder`, `parent_expansion`, `dedup` |
| **Tests** | `test_rerank_context.py`: all candidates returned, ties keep their order, no model call for an empty list, shared parents merged, a parent from the future never returned, budget respected |
| **Verify** | Tests; real reranker after A |

### E. Generate and check (LLD 8, 9)

| | |
|---|---|
| **Owns** | `query/stages/generate.py`, `query/stages/check.py`, `query/verify.py`; prompts `generate`, `check_groundedness` |
| **Uses** | `run_prompt`, `extract_numbers`, `is_non_claim`, `matches_text` |
| **Produces** | `written`, `standard`, `with_groundedness` |
| **Tests** | `test_generate_check.py`: every row of the LLD 9 tables; an invented label; a passage containing an instruction or `</passages>`; invalid JSON never passes; one full run through `run_text_lane` with the retry |
| **Verify** | Tests only |

### F. Router and numbers lane (LLD 11)

| | |
|---|---|
| **Owns** | `query/router.py`, `query/metrics.py`, `query/numbers.py`; prompt `route`; may change `test_router.py`, `test_metrics.py`, `test_generate.py` |
| **Produces** | `multi_step_reason`, router version `model`, the five defect fixes, `NumbersOutcome.escalate` |
| **Tests** | One failing test per defect first, in `test_numbers_lane.py`; `test_multi_step_router.py` |
| **Verify** | Gates 4 and 5 unchanged (router 60 of 60). For the year-to-date defect, report what the real database shows, using a read-only query |

Result types in `metrics.py` may gain fields with defaults, but no existing field may change: G uses them.

### G. Agent (LLD 12)

| | |
|---|---|
| **Owns** | `agent/`; prompt `agent_step` |
| **Uses** | `metric_value`, `q4_value`, `derived_margin`, `metric_series`, `metric_compare`, `retrieve_passages`, `matches_value`, `matches_text`, `StandInLLM` |
| **Produces** | `parse_action`, five tools, `run_agent`, `check_agent_answer` |
| **Tests** | `test_agent_actions.py`, `test_agent_tools.py`, `test_agent_loop.py`: a full scripted question; `as_of` in an action refused; unreadable reply uses a step; repeats not run; budget; a wrong number retried and then abstained; each trace step |
| **Verify** | Tests only |

I (MCP) calls your five tools, so their signatures must not change.

### H. Evaluation (LLD 14)

| | |
|---|---|
| **Owns** | `eval/runner.py`, `scoring.py`, `judge.py`, `question_sets.py`, `generate_questions.py`, `results.py`; new files in `golden/`; `evaluation_results/`; prompts `judge`, `write_question` |
| **Leaves alone** | `eval/golden.py`, `harness.py`, `metrics.py`, `lookahead.py`; existing `golden/` files |
| **Uses** | `ask`, `search_only`, `missing_models`, `TraceWriter(file=…)`, `recall_at_k`, `reciprocal_rank`, `ndcg_at_k` |
| **Tests** | `test_eval_scoring.py` (the HLD 12.3 worked example must give 0.50, 0.33, 0.00, 0.50), `test_eval_runner.py` (resume, strict stop, one row per configuration), `test_question_sets.py` |
| **Verify** | `make eval SET=golden_text LIMIT=3`, with the real embedder when it is your turn. Quotes found by code word for word in the filing text. Everything you draft has `status: draft` |

### I. API, MCP server, container (LLD 13)

| | |
|---|---|
| **Owns** | `serve/`, `/Dockerfile`, `/.dockerignore` (new), `/docker-compose.yml` |
| **Uses** | `ask`, `agent/tools.py` signatures, `load_settings`, `build_models` |
| **Produces** | `create_app`, `create_server`, `make serve`, `make mcp`, a compose service `api` |
| **Tests** | `test_api.py` (FastAPI's `TestClient`), `test_mcp.py` (tools listed; `as_of` required; G's functions replaced by fakes) |
| **Verify** | `curl` for one refusal and one number, which need no model. The image builds without `.env*`, `blobs/` or `backups/` inside it. The database service must keep its name, port and volume |

### J. Graph example (LLD 15) — later, may be cut

| | |
|---|---|
| **Owns** | `graph/`; prompt `extract_links` |
| **First step** | Can F29 to F32 be answered from the filings at all? If not, stop and report that |
| **Tests** | `test_graph.py` |

### Integration — after A to I

| | |
|---|---|
| **Owns** | Everything in rule 3, `gates/r1.py`, `.github/workflows/ci.yml` |
| **Does** | Runs the whole suite and gates 0 to 5; adds one R1 gate check per finished version; adds a CI line that needs no loaded data (check 1 of the gate, and the tests); runs the evaluations in the order below; updates `docs/production/`, `status.md` and the decision records |
| **Order of runs** | 1. `today`, `meaning_only`, `keyword_any_words` on `golden_text`, search only. 2. Learned sparse (after `make index SET=standard SPARSE=1`). 3. `with_rerank`. 4. Chunk sets. 5. Rows that need an LLM |

---

## 4. Installed dependencies

| Package | Group | Why |
|---|---|---|
| `fastapi`, `uvicorn` | main | The HTTP API and the program that runs it |
| `mcp` (2.x) | main | The MCP server |
| `torch`, `tokenizers`, `huggingface-hub` | `embed` | Already present through `sentence-transformers`; our code now imports them directly, so they are declared |

Already there: `httpx` (model servers), `google-genai`, `psycopg`, `pyyaml`, `lxml`, `sentence-transformers`. The reranker also runs on `sentence-transformers` (`CrossEncoder`). FlagEmbedding, the original bge-m3 library, was left out: we needed one small layer of it, about 20 lines.
