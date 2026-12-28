# LLD · Retrieval: stages 1 to 4 of the text lane

Retrieval finds the passages an answer may use. It is the first four of the six stages of the text
lane (the path that answers from filing text): rewrite, search, rerank, context. This low-level
design (LLD) gives the functions, rules and failure behaviour. Stages 5 and 6 are in
[Answering](answering.md).

| File in `backend/src/us_rag/query/stages/` | Holds |
|---|---|
| `types.py` | What stages hand to each other: `QuestionContext`, `SearchQuery`, `Candidate`, `Passage` |
| `rewrite.py`, `search.py`, `rerank.py`, `context.py` | One stage each, with all its versions |
| `registry.py` | Turns the names in a configuration into functions |
| `pipeline.py` | Runs the stages in order, records them, handles failures |

A **chunk** is a piece of filing text. A **configuration** names one version for each stage
([Configurations and tracing](configurations_and_tracing.md)). An **LLM** is a large language model.

## 1. The flow

```text
 question + as-of date + companies
      │ 1
      ▼
 REWRITE ──2──► SEARCH ──3──► RERANK ──4──► CONTEXT ──5──► passages
                 │  ▲
                 ▼  │ 6
              PostgreSQL
```

Arrows: 1 the `QuestionContext`; 2 a list of `SearchQuery`; 3 at most 20 `Candidate`, best first; 4 the
same candidates, reordered or not; 5 `Passage` objects labelled `p1`, `p2` and so on; 6 chunk IDs, then
their text.

```python
# pipeline.py
retrieve_passages(ctx, stages=None) -> Retrieved(queries, candidates, ranked, passages)

# one function per version; each module lists its own in VERSIONS
rewrite: (ctx) -> list[SearchQuery]
search:  search(ctx, queries) -> list[Candidate]
rerank:  (ctx, candidates) -> list[Candidate]
context: (ctx, candidates) -> list[Passage]
```

`QuestionContext` (in `types.py`) carries everything a stage may need: connection, question, `as_of`,
companies, configuration, settings, models, trace, and `strict` (used by evaluation: any fallback is
an error).

## 2. Rewrite (`rewrite.py`)

| Version | Queries it returns | LLM |
|---|---|---|
| `off` | The question | No |
| `multi_query` | The question and up to 3 paraphrases | Yes |
| `multi_query_checked` | As `multi_query`, without a paraphrase that names a year the question does not (`_years()`). None left: the question alone | Yes |
| `hyde` | The question and an imagined answer, which is used for meaning search only | Yes |
| `decompose` | One query per company, each with the full question text and limited to that company | No |

- `multi_query`, `multi_query_checked` and `hyde` always keep the original question, so a bad rewrite cannot lose what the
  plain question finds.
- `decompose` works when the question names two or more companies. It **replaces** the search over all
  of them together; that is its purpose, because one company's filings can otherwise crowd out the
  other's.

## 3. Search (`search.py`)

Up to two lists per query, 50 chunks each, merged into one.

| Leg | Order | Rule |
|---|---|---|
| Meaning (`dense_leg`) | Smallest cosine distance between vectors | Always finds something, also when nothing fits |
| `all_words_leg` | PostgreSQL's text rank | Every word must be present. Finds rows for 4 of the 26 hand-written questions and 1 of 60 generated ones |
| `any_words_leg` | Number of different query words present, then text rank | One word is enough. Finds rows for every question |
| `learned_sparse_leg` | Largest inner product of word weights: words that both sides share and that weigh much | Needs a chunk set whose every chunk has weights (`has_sparse`), and an embedder that gives them: the one in our process, or [our own model server](model_gateway.md#5-our-own-model-server). `standard` has them since 28 December 2026 |

Equal scores are ordered by `chunk_id`, so a repeated search gives the same result.

**Merging: reciprocal rank fusion (RRF).** The score of a chunk is the sum of 1 / (60 + position)
over all lists. Example: position 1 in one list and 3 in the other gives 1/61 + 1/63 = 0.0323. The
best 20 are kept.

**The as-of rule.** `_filters()` puts `knowledge_time <= as_of` and the company filter into the SQL of
every leg. A later chunk is never ranked, so it cannot push another one out. A date means midnight
UTC at the start of that day.

**The vector index.** An HNSW index is a shortcut that looks at only some neighbours and applies the
filters afterwards, which can leave almost nothing. Each search therefore sets `hnsw.ef_search = 200`
and `hnsw.iterative_scan = strict_order` for its own transaction. Measured with the index forced on
and a filter for Apple: 0 to 5 rows of 50 with the defaults, 50 of 50 with these two settings. Today
PostgreSQL compares all rows for our queries, which is exact.

**The right vectors.** The chunk set is loaded by name and by the embedder's identity (see
[Data model, "chunk_sets"](data_model.md#chunk_sets)). That is why even a keyword-only search needs an
embedder to be configured. Three sets can be searched today: `standard` (7,037 chunks), `small` (11,932)
and `parent_child` (24,674 small chunks inside 4,226 larger passages).

## 4. Rerank (`rerank.py`)

| Version | Does |
|---|---|
| `off` | Nothing |
| `cross_encoder` | bge-reranker-v2-m3 reads the original question together with each chunk and gives a score |

- It returns all candidates, not only the best eight, so that recall@10 can still be computed.
- Equal scores keep the order from search.
- Question and chunk may have 2,048 tokens together. A longer pair is an **error**, because a silent
  cut would change the score.
- A wrong number of scores, or one that is not a number, is a `ModelBadReply`.

## 5. Context (`context.py`)

| Version | Does |
|---|---|
| `top_results` | The best 8 chunks |
| `parent_expansion` | Replaces each of the best 8 small chunks by its larger parent; several children of one parent give one passage |
| `dedup` | Drops a chunk that repeats a better one, then takes the best 8 |

**The budget.** Every version ends in `fit_budget`. Passages are taken whole, best first, until 6,000
tokens are used (`CONTEXT_TOKEN_BUDGET`). One that does not fit is skipped and the next is tried.

The budget limits the passages as much as the 8 does. Each chunk of `standard` has an exact token count
since 24 December 2026 (average 710.5), and with it 17 of the 26 text questions get 8 passages. A chunk
without a stored count is estimated: `estimate_tokens` divides the characters by 3.5. Our filings average
4.17 characters per token, so the estimate is high on purpose. The row `with_rerank` was still made with
estimates; with them only 1 of 26 questions got 8 passages.

**When is a chunk a repeat?** Both must be true, compared with one better chunk of the same company:

1. at least 80% of the 5-word sequences of the smaller chunk are also in the other;
2. every number in it is also in the other.

Condition 2 matters in finance: the same table for another quarter has the same words and different
figures. On our data, condition 1 alone would mark 20,539 pairs of chunks; both together mark 4,545
(commit `bea83d7`).

## 6. When something fails

| Failure | Normal use | Strict |
|---|---|---|
| LLM fails while rewriting | The plain question, noted in the trace | Error |
| Reranker fails | Order from search, noted | Error |
| Embedder fails | `ModelError`; there is no fallback | Same |
| Chunk set missing or unfinished | `ChunkSetError` with the command to run | Same |
| A child chunk without its parent | `ChunkSetError` | Same |
| Nothing found | An empty list; the lane abstains with `no_passages` | Same |

Why no switch to keyword search when the embedder is down? It finds much less, and the answers would look
normal. An error is more honest.

## 7. The older module

`query/retrieve.py` is the search of M0, the first working version. `answer()` and gate 3 still use it,
and `search.py` takes `rrf_fuse` from it. A test holds the new `today` search to the same results.

## 8. Tests that pin this

| File | Pins |
|---|---|
| `test_search_stage.py` | Same results as before R1; date filter; index settings |
| `test_keyword_legs.py` | Both new keyword versions, odd characters in questions |
| `test_rewrite.py` | Each rewrite version and bad replies |
| `test_rerank_context.py` | Order, parents, budget, repeats |
| `test_pipeline.py` | The order of stages and each fallback |
| `test_serve_models.py` | `learned_sparse` over HTTP; a server that stops sending word weights stops the search |
| Gate R1 (the script that proves the promises of the answering side) | Every version runs; a future filing never appears |

## 9. Known limits

- `all_words` finds nothing for 22 of the 26 hand-written questions and 59 of 60 generated ones, so the default search rests on
  meaning alone for them. No error shows this; the trace does, in the `keyword_rank` of the candidates.
- Reranking 20 chunks takes about 1.3 seconds on the GPU server, and on the laptop far longer.
- No version searches a table by its rows and columns. A table is text like any other.
- What was measured is in [section 12.5 of the HLD](../hld.md#125-results-so-far).
