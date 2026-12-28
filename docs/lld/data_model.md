# LLD · Data model

This low-level design (LLD) lists the database tables, what each column means, and the one rule for
reading them "as of" a date: a row counts only if it was public by then.

Everything is in one PostgreSQL 16 database with the extension pgvector, which stores and compares
vectors (lists of numbers that stand for the meaning of a text).

| File | Holds |
|---|---|
| `backend/db/migrations/001_core.sql` to `004_r1_chunk_sets_and_graph.sql` | The tables. The source of truth. Migration 004 belongs to R1, the step that rebuilt the answering side; it only added things |
| `store/migrate.py` | Applies the migrations in order and records each in `schema_migrations` |
| `store/seed.py` | Companies, tickers, names, first fiscal periods |
| `store/asof.py` | Reading and writing `facts` by the rule below |
| `store/chunksets.py` | The register of chunk sets |
| `fiscal.py` | Looking up fiscal periods |
| `db.py` | The two connections, `connect()` and `connect_ro()` |

Labels such as "U11" and "design §4.2" point into the original design in
`docs/archive/`; the [opening page](README.md) explains them. An ADR is a short record of
one decision ([list of decision records](../adr/README.md)). Counts were read on 24 December 2026.

## 1. Entity map

```text
 companies ─┬─< tickers            valid_from / valid_to
            ├─< name_aliases       one name may belong to several companies
            ├─< identifiers        FIGI only (U7)
            ├─< fiscal_calendars   FY and Q1..Q4: the only source of dates
            ├─< documents ─┬─< facts    numbers, only ever added
            │              └─< chunks   text, word index, vector(1024)
            ├─< parent_passages ─< chunks_…   large passages, small chunks
            ├─< graph_nodes ─< graph_links    names and relationships
            ├─< metric_mappings    company_id empty = default row
            ├─< prices             daily closes, unadjusted   [empty]
            └─< corporate_actions  splits, dividends          [empty]

 chunk_sets ──► one chunk table per row: chunks, chunks_small_…, …
```

`A ─< B` means: one row of A has many rows of B. `──►` means: the row names a table. Of the companies in
`graph_nodes`, only ten are ours. An alias that fits two companies can be stored, so that an unclear name
is seen as unclear.

## 2. Tables

### companies · tickers · name_aliases · identifiers

The master list of companies (design §4.3).

| Table | Key columns | Notes |
|---|---|---|
| `companies` | `company_id` PK, `cik` UNIQUE CHAR(10), `name`, `sector`, `fye_month_hint`, `week_52_53_calendar` | `cik` is the SEC's number for a company. `fye_month_hint` is for people only; real dates come from `fiscal_calendars` |
| `tickers` | PK (`company_id`, `ticker`, `valid_from`), `valid_to` NULL = current | `valid_from = 1970-01-01` means "before anything we model" |
| `name_aliases` | PK (`company_id`, `alias`) | From `store/seed.py:ALIASES`, for example "Apple", "JP Morgan", "John Deere" |
| `identifiers` | PK (`company_id`, `scheme`), `scheme IN ('FIGI')` | Not filled yet. CUSIP and ISIN numbers are left out on purpose (U7) |

PK (primary key) means: the column or columns that name one row. The list comes from `universe.json`,
which is generated (ADR-0003). ExxonMobil is pinned to its earlier SEC identity (ADR-0004).

### documents

One row per filing (design §4.4).

| Column | Meaning |
|---|---|
| `accession` PK | The SEC's unique ID of a filing. Loading a filing twice finds the same ID and does nothing |
| `form`, `filed_date` | 10-K (annual), 10-Q (quarterly), 8-K (news), and their corrections `/A`; the day of filing |
| `acceptance_datetime` | The exact time the SEC accepted it. It becomes the `knowledge_time` of everything in the filing |
| `blob_path`, `primary_doc_url` | Where the raw file is on disk, and at the SEC |
| `status` | `registered`, then `fetched`; `metadata` if only its dates are kept |
| `corpus` | True: one of the filings we use, for fiscal 2024 and 2025. False: an earlier filing, registered only so that its facts have an exact time (ADR-0020) |

Current: 389 rows, 350 of them fetched and 39 kept for their dates.

### facts

Numbers with two times (design §4.2, rule U11).

| Column | Meaning |
|---|---|
| `fact_id` PK | A running number. `superseded_by` points to it |
| `company_id`, `concept` | Whose number, and which. `concept` is the tag the company filed, such as `Revenues`, or a name of our own for press-release rows |
| `axis`, `member` | For a segment or product. Always empty today (ADR-0013) |
| `value`, `unit` | The exact decimal, and `USD`, `USD/shares`, `shares`, `pure` or another unit |
| `period_start`, `period_end`, `period_kind` | **Valid time**: what the number describes. A balance-sheet figure (`instant`) has no start |
| `knowledge_time` | **Knowledge time**: when the filing was accepted. Never the filing date alone |
| `accession` | The filing it comes from |
| `source` | `10-K`, `10-Q`, `8K-EX99` or `derived`. A 10-K/A is stored as `10-K` |
| `preliminary`, `human_verified` | `preliminary` is true for press-release rows. `human_verified` is false for them: code and a second agent check them before they are loaded, no person |
| `superseded_by` | A link to the row that replaced this one. It can be set once |

Indexes: `facts_asof_idx (company_id, concept, period_end, knowledge_time)`,
`facts_identity_idx (company_id, concept, unit, period_end, knowledge_time)`, `facts_accession_idx`.

**Rows are only added** (ADR-0005). The trigger `facts_append_only` refuses every DELETE. It refuses every
UPDATE except one: setting `superseded_by` from empty to a value, with all else unchanged. Gate 1 also
checks that no code in `backend/src/` empties the table.

**Only filed figures are here.** A fourth quarter, a margin or one quarter of cash flow is calculated when
a question is asked and never stored (ADR-0026).

Current: 41,175 rows, 405 of them replaced by a later one, none preliminary.

### fiscal_calendars

The only source of period dates (design §4.6, rule U8). PK (`company_id`, `fiscal_year`,
`fiscal_period`), where `fiscal_period` is `FY` or `Q1` to `Q4`.

| Column | Meaning |
|---|---|
| `period_start`, `period_end` | First and last day |
| `weeks` | Length in weeks. Empty for companies whose periods follow the months |
| `source`, `source_accession` | `seed` (typed in) or `xbrl` (read from a filing), and which filing |
| `knowledge_time` | When it became known |

A few company-years are typed in (`fixtures/fiscal_seeds.json`) and then read again from the filings. A
difference stops the load. 100 rows: 10 companies × 2 years × (year + 4 quarters).

A fiscal year is named after the calendar year in which it **ends**. NVIDIA's fiscal 2025 runs from
2024-01-29 to 2025-01-26.

### chunks

The table of the chunk set `standard` (design §4.5). A chunk is a piece of filing text, the unit that
search returns. Every other set has a table of its own with the same columns.

| Column | Meaning |
|---|---|
| `chunk_id` PK | A running number, shared by all chunk tables, so an ID exists once in all sets |
| `accession`, `company_id`, `doc_type` | Which filing, whose, and its form |
| `section` | `Item 1`, `Item 1A`, `Item 7`, `Item 7A`, `Part I Item 2 (MD&A)`, `Part I Item 3`, `Part II Item 1A (Risk Factors)`, `EX-99.1`, … |
| `fiscal_context` | For example `FY2025 Q2`, if the filing's report date fits a calendar row |
| `knowledge_time` | Taken from the filing |
| `text` | The words |
| `tsv` | Made by the database from `text`, for keyword search |
| `embedding` vector(1024) | From the model bge-m3, for search by meaning |
| `token_count` | Exact length in tokens (pieces of words). In `standard`: smallest 19, average 710.5, largest 1,632 |
| `sparse` sparsevec(250002) | Learned word weights: only the weights above zero are stored. Empty until built |
| `parent_id` | The larger passage around the chunk; only in the set `parent_child` |

Indexes: GIN (a word index) on `tsv`; `chunks_asof_idx (company_id, knowledge_time)`; HNSW (a shortcut to
the nearest vectors) on `embedding`. `sparse` has no index and is compared row by row.

Current: 7,037 rows, all with a vector and a token count; 303 have word weights.

### chunk_sets

The register of chunk sets. A chunk set is all filings cut in one particular way. One row stands for one
set name with one embedder identity. The embedder is the model that makes the vectors.

| Column | Meaning |
|---|---|
| `name` | `standard`, `small`, `parent_child` |
| `embedder_identity` | How the vectors were made: model, in our process or over HTTP, token limit, normalised |
| `table_name` | `chunks`, or `chunks_<name>_<8 characters of a hash of the identity>` |
| `chunking_rule` | The rule as JSON: target size, overlap, how tokens were counted |
| `has_sparse` | True once **every** chunk has word weights |
| `status` | `building` or `complete`. Only a complete set can be searched |
| `chunk_count` | The number of chunks, written when the set becomes complete |
| `created_at`, `completed_at` | When building began, and when the set last became complete |

Each set exists twice, once for the laptop's embedder and once for the GPU server's:

| Set today | Status, both embedders | Chunks | Word weights, laptop | Word weights, server |
|---|---|---|---|---|
| `standard` | complete | 7,037 | No: 303 of 7,037 is not all | Yes |
| `small` | complete | 11,932 | No | Yes |
| `parent_child` | complete | 24,674 children in 4,226 parents | No | Yes |

**Why the identity is part of the key.** Vectors from two models, or from one model run in two ways, must
not be compared. A search asks for the set that fits its embedder. If there is none, it gets an error with
the command that builds it.

**Why one table per set.** Each set has its own vector index, and a search in one never has to filter out
the others. The database function `create_chunk_table()` makes the table.

```python
# store/chunksets.py
find_chunk_set(conn, name, embedder_identity) -> ChunkSet | None
load_chunk_set(conn, name, embedder_identity) -> ChunkSet    # ChunkSetError unless complete
register_chunk_set(conn, name, embedder_identity, chunking_rule) -> ChunkSet   # no commit
vector_literal(values) -> str;  sparse_literal(weights) -> str     # Python values as SQL
```

### parent_passages

The larger passages of the set `parent_child`: `parent_id` (PK), `chunk_table` (whose children point
here), `accession`, `company_id`, `doc_type`, `section`, `fiscal_context`, `knowledge_time`, `text`,
`token_count`. Current: 4,226 rows.

### graph_nodes · graph_links

The small relationship example ([Graph example](graph_example.md)).

| Table | Key columns | Notes |
|---|---|---|
| `graph_nodes` | `name`, `normalized_name` UNIQUE, `company_id` | `normalized_name` is the name in a form that can be compared. `company_id` is set only for our ten companies |
| `graph_links` | `source_node`, `relation`, `target_node`, `quote`, `accession`, `section`, `knowledge_time`, `extracted_by` | `relation` is `supplier_of`, `customer_of` or `competitor_of`. `quote` is the sentence from the filing. `extracted_by` names the model and the prompt version. No figures are stored |

Current: 106 companies and 129 links.

### metric_mappings

Which filed tag means which metric (design §6.2): `metric_key`, `company_id` (empty: the default),
`us_gaap_tag` (**empty: decline**), `unit`, `comparable`, `provenance`, `verified_by`, `valid_from`. There
is one default per metric and at most one row per metric and company. The table is replaced as a whole from
`fixtures/metric_mappings.yaml` by `metrics.seed_metric_mappings`. 29 rows for 14 metrics; the list is in
[Numbers engine, "The metric registry"](numbers_engine.md#2-the-metric-registry).

### prices · corporate_actions

Both are empty (design §3.5, §4.7). `prices` holds a day's open, high, low, close and volume as traded.
`corporate_actions` holds splits and dividends. Prices would be adjusted when they are read, so that
history is never rewritten.

## 3. The as-of read rule

`AsOfContext` in `store/asof.py` is the only sanctioned way to read `facts`:

```text
 A row is visible at time T  ⇔  row.knowledge_time <= T
                             AND (row.superseded_by is empty
                                  OR the replacing row's knowledge_time > T)
```

```python
AsOfContext(conn, as_of).facts(company_id=, concept=, period_end=, axis=) -> list[dict]
AsOfContext(conn, as_of).chunks(company_id=, section=) -> list[dict]
insert_fact(conn, **columns) -> int
supersede(conn, old_fact_id, new_fact_id) -> None
```

Step by step, for a restatement by Johnson & Johnson:

```text
 row A: H1 2023 revenue $50,276M   known 2023-07   superseded_by ─► B
 row B: H1 2023 revenue $42,413M   known 2024-07

 as of 2024-01-01:  A is known, B is not yet      ─► $50,276M
 as of 2025-01-01:  B is known, so A is hidden    ─► $42,413M
```

If a row C later replaces B, each date still sees exactly one of the three.

Chunks, parent passages and graph links have a `knowledge_time` too. They are never replaced, so for them
the rule is only `knowledge_time <= T`. A date without a time means midnight UTC at its start.

**Writing.** `insert_fact()` adds a row. `supersede()` sets the link after checking that both rows
describe the same fact (company, concept, segment, unit, period) and that the new one was not known
earlier.

## 4. Roles

| Role | Rights | Used by |
|---|---|---|
| `usrag` | Owner | Migrations, loading, tests |
| `usrag_ro` | Reads everything, writes nothing | Everything that answers: the API, the MCP server, the evaluation, gate 5 |

The addresses come from `DATABASE_URL` and `DATABASE_URL_RO`; the default is port 5433 on this machine.
Both default passwords are written in the repository. They are for this laptop only; see
[the runbook](../runbook.md#8-before-this-leaves-the-laptop).

## 5. How it fails

| What happens | What the caller sees |
|---|---|
| Changing or deleting a fact | The database refuses the statement |
| Linking two rows that are not the same fact | `ValueError` from `supersede()` |
| A period that is not in the calendar | `FiscalGapError`. Nothing is worked out by formula |
| No complete chunk set for this embedder | `ChunkSetError`, with the command that builds it |
| The same set registered with another chunking rule | `ChunkSetError` |
| A write through the read-only role | The database refuses it |
| No database | `psycopg.OperationalError` after five seconds; the API turns it into 503 |

## 6. Tests that pin this

`test_facts_asof.py` (reading as of a date, rows only added), `test_fiscal.py` (calendars),
`test_chunksets.py` (the register, table names, vector formats), `test_graph.py` (graph tables), and
gate 1, a script that proves the data rules.

## 7. Known limits

- Two fiscal years only. A question about fiscal 2023 is declined.
- No segment or product figures, no prices, no confirmed press-release figures.
- No table holds word weights for a whole set, so the search version `learned_sparse` cannot run.
- The graph is the one place where rows are changed after loading: `us_rag.graph.renormalize` merges
  names and removes links. It does not touch facts or chunks.
