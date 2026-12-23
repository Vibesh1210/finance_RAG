# LLD · Data model

This low-level design (LLD) lists the database tables, what each column means, and the one rule for
reading them "as of" a date: a row counts only if it was public by then.

Everything is in one PostgreSQL 16 database with the extension pgvector, which stores and compares
vectors. The source of truth is `backend/db/migrations/`: `001_core.sql`, `002_ingest.sql`,
`003_metrics.sql`, `004_r1_chunk_sets_and_graph.sql`. `store/migrate.py` applies them in order and
records each in `schema_migrations`. Migration 004 belongs to R1, the step that rebuilt the answering
side; it only added things.

Labels such as "U11" and "design §4.2" point into the original design in
`docs/implementation/archive/`. An ADR is a short record of one decision ([list](../adr/README.md)).
Counts are from 24 December 2026.

## 1. Entity map

```
 companies ─┬─< tickers            (point-in-time: valid_from / valid_to)
            ├─< name_aliases       (not unique across companies: ambiguity is representable)
            ├─< identifiers        (FIGI only; CUSIP/ISIN excluded, U7)
            ├─< fiscal_calendars   (FY + Q1..Q4 per fiscal year — the only source of period dates)
            ├─< documents ─┬─< facts   (numbers; bitemporal; append-only)
            │              └─< chunks  (text; knowledge_time; tsvector; vector(1024))
            ├─< parent_passages ─< chunks_…  (large passages; small chunks point to them)
            ├─< graph_nodes ─< graph_links   (names and stated relationships; only 10 are ours)
            ├─< metric_mappings    (company_id NULL = default row)
            ├─< prices             (unadjusted daily closes)          [empty]
            └─< corporate_actions  (splits, dividends)                [empty]

 chunk_sets ──► one chunk table per row: `chunks`, `chunks_small_…`, …
```

`A ─< B` means: one row of A has many rows of B. `──►` means: the row names a table.

## 2. Tables

### companies · tickers · name_aliases · identifiers (security master, design §4.3)

| Table | Key columns | Notes |
|---|---|---|
| `companies` | `company_id` PK, `cik` UNIQUE CHAR(10), `name`, `sector`, `fye_month_hint`, `week_52_53_calendar` | `fye_month_hint` is for humans only; real dates come from `fiscal_calendars` |
| `tickers` | PK (`company_id`, `ticker`, `valid_from`), `valid_to` NULL = current | `valid_from = 1970-01-01` means "before anything we model" |
| `name_aliases` | PK (`company_id`, `alias`) | Seeded from `store/seed.py:ALIASES` (e.g. "Apple", "JP Morgan", "John Deere") |
| `identifiers` | PK (`company_id`, `scheme`), `scheme IN ('FIGI')` | Not populated yet |

Seeded from `universe.json` (itself derived — ADR-0003; XOM pinned to the predecessor
CIK — ADR-0004).

### documents (registry, design §4.4)

| Column | Meaning |
|---|---|
| `accession` PK | SEC's unique filing ID — the idempotency key for the whole pipeline |
| `form`, `filed_date` | 10-K, 10-Q, 8-K (and /A) |
| `acceptance_datetime` | Exact SEC acceptance time → becomes `knowledge_time` of everything from this filing |
| `blob_path`, `primary_doc_url` | Where the raw file is on disk / at the SEC |
| `status` | `registered` → `fetched`; `metadata` for baselines |
| `corpus` BOOLEAN | TRUE = in the FY2024–25 corpus. FALSE = pre-corpus baseline registered only so its facts have an exact knowledge time (ADR-0020) |

Current: 389 rows (350 fetched corpus filings, 39 metadata-only baselines).

### facts (bitemporal numbers, design §4.2, pin U11)

| Column | Meaning |
|---|---|
| `fact_id` BIGSERIAL PK | |
| `company_id`, `concept` | `concept` = us-gaap tag (e.g. `Revenues`) or a pseudo-concept for press-release rows |
| `axis`, `member` | Segment dimensions — always NULL today (ADR-0013) |
| `value` NUMERIC, `unit` | Exact decimal; unit `USD`, `USD/shares`, `shares`, `pure`, … |
| `period_start`, `period_end`, `period_kind` | **Valid time**: what the number describes. `instant` facts (balance sheet) have no start |
| `knowledge_time` TIMESTAMPTZ | **Knowledge time**: acceptance datetime of the reporting filing — never the filing date |
| `accession` → documents | Provenance |
| `source` | `10-K` · `10-Q` · `8K-EX99` · `derived` (10-K/A loads as `10-K`) |
| `preliminary`, `human_verified` | TRUE for press-release rows, which are inserted only after human sign-off |
| `superseded_by` → facts | Write-once link to the row that replaced this one |

Indexes: `facts_asof_idx (company_id, concept, period_end, knowledge_time)`,
`facts_identity_idx (company_id, concept, unit, period_end, knowledge_time)`,
`facts_accession_idx`.

**Append-only trigger** (`facts_append_only`, ADR-0005): DELETE always raises; UPDATE
raises unless it sets `superseded_by` from NULL exactly once with every other column
unchanged. Emptying the whole table at once is banned from `backend/src/` by a check in gate 1.

Current: 41,175 rows, 405 supersession links, 0 preliminary rows.

### fiscal_calendars (design §4.6, pin U8)

PK (`company_id`, `fiscal_year`, `fiscal_period`); `fiscal_period IN ('FY','Q1'..'Q4')`;
`period_start`, `period_end`, `weeks` (NULL for month-based calendars), `source`
(`seed` | `xbrl`), `source_accession`, `knowledge_time`.

Seeded by hand for a few company-years (`fixtures/fiscal_seeds.json`), then re-derived
from XBRL contexts by the facts loader; a disagreement stops the load. 100 rows = 10
companies × 2 years × (FY + 4 quarters).

FY label convention: a fiscal year is named for the calendar year it **ends** in
(NVIDIA FY2025 = 2024-01-29 → 2025-01-26).

### chunks (design §4.5)

The table of the chunk set `standard`. Every other set has a table of its own with the same columns.

| Column | Meaning |
|---|---|
| `chunk_id` BIGSERIAL PK | |
| `accession`, `company_id`, `doc_type` | Which filing; `doc_type` = form |
| `section` | `Item 1`, `Item 1A`, `Item 7`, `Item 7A`, `Part I Item 2 (MD&A)`, `Part I Item 3`, `Part II Item 1A (Risk Factors)`, `EX-99.1`, … |
| `fiscal_context` | e.g. `FY2025 Q2`, when the filing's report date matches a calendar row |
| `knowledge_time` | Inherited from the filing |
| `text` | The chunk |
| `tsv` | Generated: `to_tsvector('english', text)` — keyword search |
| `embedding` vector(1024) | bge-m3, normalised — meaning search |
| `token_count` | Exact tokens (R1). Filled for all 7,037 chunks of `standard`: smallest 19, average 710.5, largest 1,632 |
| `sparse` sparsevec(250002) | Learned word weights (R1). Empty until added with `SPARSE=1` |
| `parent_id` → `parent_passages` | Only in the set `parent_child` (R1) |

Indexes: GIN on `tsv`; `chunks_asof_idx (company_id, knowledge_time)`; HNSW on
`embedding` with `vector_cosine_ops`. `sparse` has no index and is searched row by row.
Current: 7,037 rows, all embedded.

### chunk_sets

The register of chunk sets: one row for each pair of set name and embedder identity.

| Column | Meaning |
|---|---|
| `name` | `standard`, `small`, `parent_child` |
| `embedder_identity` | How the vectors were made: model, in-process or HTTP, token limit, normalised |
| `table_name` | The table with the chunks: `chunks`, or `chunks_<name>_<8 characters of a hash of the identity>` |
| `chunking_rule` | The rule as JSON: target size, overlap, how tokens were counted |
| `has_sparse` | True once every chunk has word weights |
| `status` | `building` or `complete`. Only a complete set can be searched |
| `chunk_count`, `created_at`, `completed_at` | |

**Why the identity is part of the key.** Vectors from two models, or from the same model served in two
ways, must not be compared. A search asks for the set that fits its embedder and gets an error with the
right command if there is none.

**Why one table per set.** Each set then has its own vector index, and a search in one never has to
filter out the others. `create_chunk_table()` makes the table.

Current: `standard`, complete, 7,037 chunks with token counts, `small`, complete,
11,932 chunks. `parent_child`, complete, 24,674 chunks. None is registered as having word weights: 303 of the
7,037 chunks of `standard` have them, and a set counts only when all do.

### parent_passages

The larger passages of the set `parent_child`: `parent_id`, `chunk_table`, `accession`, `company_id`,
`doc_type`, `section`, `fiscal_context`, `knowledge_time`, `text`, `token_count`. Current: 4,226 parents.

### graph_nodes · graph_links

The small relationship example ([graph_example.md](graph_example.md)).

| Table | Key columns | Notes |
|---|---|---|
| `graph_nodes` | `name`, `normalized_name` UNIQUE, `company_id` | `company_id` is set only for our ten companies |
| `graph_links` | `source_node`, `relation`, `target_node`, `quote`, `accession`, `section`, `knowledge_time`, `extracted_by` | `relation` is `supplier_of`, `customer_of` or `competitor_of`. `quote` is the sentence from the filing. No figures are stored |

Current: 117 nodes, 139 links.

### metric_mappings (design §6.2)

`metric_key`, `company_id` (NULL = default), `us_gaap_tag` (**NULL = typed abstention**),
`unit`, `comparable`, `provenance`, `verified_by`, `valid_from`. Unique: one default per
metric; one override per (metric, company). Loaded (replace-all) from
`fixtures/metric_mappings.yaml` by `metrics.seed_metric_mappings`. 29 rows for 14 metrics; the
full list is in [numbers_engine.md](numbers_engine.md#2-the-metric-registry).

### prices · corporate_actions (design §3.5, §4.7) — empty

`prices(company_id, trade_date, open, high, low, close, volume, source)` stores
**unadjusted** prices; `corporate_actions(action_type IN ('split','dividend'), ex_date,
factor, amount)`. Adjustment happens at read time so history is never rewritten.

## 3. The as-of read rule

`store/asof.py:AsOfContext` is the sanctioned way to read `facts`:

```
A row is visible at time T  ⇔  row.knowledge_time <= T
                            AND (row.superseded_by IS NULL
                                 OR the superseding row's knowledge_time > T)
```

```sql
SELECT f.* FROM facts f
LEFT JOIN facts sup ON sup.fact_id = f.superseded_by
WHERE f.knowledge_time <= :as_of
  AND (f.superseded_by IS NULL OR sup.knowledge_time > :as_of)
  [AND company/concept/period_end/axis filters]
```

Worked example (JNJ, restated by the Kenvue separation):

```
row A: H1 2023 revenue $50,276M   known 2023-07   superseded_by → B
row B: H1 2023 revenue $42,413M   known 2024-07

as_of 2024-01-01 → sees A only (B not yet known)            → $50,276M
as_of 2025-01-01 → sees B; A is hidden (its successor known) → $42,413M
```

Chains compose: if C later supersedes B, each as-of sees exactly one of A/B/C.

Chunks, parent passages and graph links have a `knowledge_time` too. They are never superseded, so for
them the rule is only `knowledge_time <= T`. A date without a time means midnight UTC at its start.

Writes: `insert_fact()` appends; `supersede(old, new)` sets the link after checking both
rows describe the same fact (company, concept, axis, member, unit, period) and the new one
is not known earlier.

## 4. Roles

| Role | Rights | Used by |
|---|---|---|
| `usrag` | Owner | Migrations, ingestion, tests |
| `usrag_ro` | `pg_read_all_data` — read everything, write nothing | Everything that answers: `ask()` in the API, the MCP server, the evaluation, gate 5 (`db.connect_ro`) |

Connection strings: `DATABASE_URL` / `DATABASE_URL_RO` (defaults to localhost:5433). Both default
passwords are written in the repository. They are for this laptop only; see
[the runbook](../04_runbook.md#8-before-this-leaves-the-laptop).

## 5. Tests that pin this

`test_facts_asof.py` (as-of reads, append-only), `test_chunksets.py` (register, table names, vector
formats), `test_fiscal.py` (calendars), `test_graph.py` (graph tables), gate 1.
