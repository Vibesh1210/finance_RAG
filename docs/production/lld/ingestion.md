# LLD · Ingestion

Ingestion moves data from the SEC (and later Tiingo, for prices) into the database. This low-level
design (LLD) describes each step. Ingestion is run by hand, before any question is asked, and never by a
gate (a script that proves a build step still works). The order matters.

Labels: `[human]` marks a task only a person may do; an ADR is a short record of one decision
([list](../adr/README.md)); "U13", "I1" and "design §" point into the original design and earlier
steps. XBRL is the format in which companies tag each number they file.

```
1 backfill ──► 2 facts_load ──► 3 narrative (+ embed) ──► 4 headline (U13) ──► 5 prices
   documents,      facts,           chunks,                  staged JSON →          prices,
   blobs/          fiscal_calendars chunks.embedding         [human] → facts        corporate_actions
                   supersession links
```

Each arrow means "must be finished before". Below each step stands what it writes. Section 8, further
chunk sets, comes after step 3.

## 1. EDGAR client — `ingest/edgar.py`

Fair access enforced by construction (design §3.1):

| Mechanism | Detail |
|---|---|
| User-Agent | Required, must contain `@`; construction raises `FairAccessError` otherwise |
| Pacing | One request per 0.125 s (8/s), under the SEC's 10/s cap. The cap is a module constant; there is no config path to raise it |
| Measurement | A 1-second sliding window counts sends; any second with ≥10 sends increments `violations`. Stats are written to `blobs/_edgar_stats.json`; gate 2 check 6 asserts zero |
| Retries | Up to 5 tries. 403/429/5xx honour `Retry-After`, else exponential backoff (1, 2, 4, 8 s) |

Endpoints used: `submissions/CIK##########.json` (+ paginated pages),
`api/xbrl/companyfacts/CIK##########.json`, archive files, and the EDGAR-generated filing
index page (to find EX-99 exhibits).

## 2. Backfill — `ingest/backfill.py`

Per company:
1. Load `submissions` and `companyfacts` (cached under `blobs/`; `--refresh` refetches).
2. **Corpus window** = [FY2024 start, FY2025 end] from the company's own annual XBRL
   contexts, cross-checked against the fiscal seeds (mismatch → `CorpusError`). ADR-0020.
3. **Select:** 10-K/10-Q (+/A) whose report period ends inside the window; 8-K (+/A)
   accepted between FY2024 start and the FY2025 10-K acceptance.
4. **Fetch + register:** primary document (and EX-99.* exhibits for 8-Ks, listed in a
   per-filing `_manifest.json`) → `blobs/<TICKER>/<accession>/`; row in `documents`.

Idempotent: a `fetched` document whose blob exists is skipped. CLI:
`uv run python -m us_rag.ingest.backfill [--tickers …] [--dry-run] [--refresh]`.

## 3. Facts load — `ingest/facts_load.py`

```
companyfacts.json ──iter_entries──► entries (10-K/10-Q forms only; values parsed as Decimal)
                  ──select_rows───► corpus entries + latest pre-corpus baseline per identity group
                  ──insert_rows───► facts (knowledge_time = filing acceptance)
                  ──derive_calendar► fiscal_calendars (source='xbrl'; must match seeds)
                  ──supersession_pass► superseded_by links
```

Hard rules:
- **`fy`/`fp` are never read.** A fact's period is its context start/end dates only
  (companyfacts' `fy`/`fp` describe the *filing*, not the fact; trusting them files a
  2017 quarter as "FY2019"). Gate 2 check 8 feeds a lying `fy`/`fp` and asserts dates win.
- **Exactness:** JSON parsed with `parse_float=Decimal`; `units.normalize_xbrl` asserts
  values pass through unchanged. A contradictory duplicate (same accession + period,
  different value) is fatal.
- **Identity group** = (concept, unit, period_start, period_end).
- **Supersession pass (U11):** within each group, in knowledge order, a newer row with a
  *different* value supersedes every older still-current row. `8K-EX99` rows take part
  (a 10-Q that differs from the press release supersedes it); `derived` rows never do.
- **Q4 calendar rows** are the closure of the reported year after the reported Q3 —
  from reported boundaries, never a formula (ADR-0020).

CLI: `uv run python -m us_rag.ingest.facts_load [--tickers …]`.

## 4. Narrative — `ingest/narrative.py`

```
HTML ─blocks_from_html─► text blocks (drops ix:header, script, style, display:none)
     ─find_headings────► "Item 1A", "Part II Item 1A", … (TOC rows and page-numbered lines rejected)
     ─extract_*_sections► section → paragraphs (Item headings first; caption fallback if no body)
     ─chunk_paragraphs─► chunks (≤ ~800 est. tokens, ~100 overlap, never crossing a section)
     ─INSERT chunks────► with knowledge_time = filing acceptance
embed_missing ─────────► bge-m3 vectors for chunks with embedding IS NULL
```

| Filing | Sections kept |
|---|---|
| 10-K | Item 1, Item 1A, Item 7, Item 7A |
| 10-Q | Part I Item 2 (MD&A), Part I Item 3, Part II Item 1A (Risk Factors) |
| 8-K | EX-99.* exhibit bodies, whole (never the 8-K boilerplate) |

Not kept: 10-K Item 8 and 10-Q Part I Item 1 (financial statements and notes). Their
numbers come from XBRL facts. The text of the notes is not loaded, and no step is planned for it at
present (ADR-0023).

**Caption fallback (P-US-2).** JPM, DE and XOM list Items 7/7A with only a page
reference, so the Item pass finds no body. The section is then located by its caption
("Management's discussion and analysis…", "Market risk") and cut until a stop caption:
the market-risk caption (MD&A only), or the start of the financial statements ("Financial
statements and supplementary data", "Index to financial statements", "Report of
Independent Registered Public Accounting Firm", or the income statement titled either
"Consolidated statements of income" or Deere's "Statements of consolidated income").
Three rules added in I1 keep it from running away:
1. a caption followed within two lines by a link or a page reference ("46", "133-142")
   is a contents or index row, not a section start;
2. a caption section also stops at the next Item heading the Item pass already found;
3. stop captions may end in a full stop.

Under these rules, JPM's and DE's market risk has no separate Item 7A: it is a
subsection inside the MD&A (JPM) or a one-paragraph pointer to it (DE).

**Section audit — `ingest/section_audit.py`.** A pure function over one filing's
{section: paragraphs}, run over every stored 10-K/10-Q by gate 2 check 4b. It flags
the three shapes the I1 bug took: **overlap** (two sections share >20% of their prose
paragraphs), **inverted** (market risk larger than its MD&A), and **contents** (a
section opening with ≥2 page references in its first six paragraphs). Size alone is not
a rule: JPM's MD&A is legitimately long.

**Chunker:** greedy packing of paragraphs up to `TARGET_TOKENS = 800`; an oversized
paragraph is split into sentences; on overflow, the last ~`OVERLAP_TOKENS = 100` of the
previous chunk is carried into the next. Token count is **estimated** as `len(text)//4`,
so real chunks (bge-m3 tokenizer) reach 1,634 tokens (ADR-0016). This is the chunk set `standard`;
the newer sets count tokens exactly (section 8).

**Embeddings:** `BAAI/bge-m3` (1024-d, normalised), CPU by default, batch 8, max 2,048
tokens, so no chunk is cut short (ADR-0011). Env overrides: `US_RAG_EMBED_DEVICE`,
`US_RAG_EMBED_BATCH`, `US_RAG_EMBED_MAXLEN`.

Idempotent per accession (already-chunked filings are skipped); empty 10-K/10-Q section
extractions are reported, not swallowed. CLI:
`uv run python -m us_rag.ingest.narrative [--tickers …] [--embed]`.

## 5. Headline extraction (U13) — `ingest/headline.py`

Press releases (8-K Ex-99.1) carry no XBRL tags, so the preliminary numbers that appear
2–4 weeks before the 10-Q can only be read from text. Division of labour:

```
LLM READS       Gemini copies revenue / net income / diluted EPS VERBATIM, with the source sentence
CODE NORMALISES units.parse_quantity → exact Decimal; a number without a stated scale is rejected
HUMAN VERIFIES  every staged row against the release; "verified": true
CODE INSERTS    only if every row is verified; source='8K-EX99', preliminary=TRUE, human_verified=TRUE
```

Workflow: `extract` → `fixtures/u13_staged.json` → human review → `normalize` → `insert`
(`uv run python -m us_rag.ingest.headline {extract|normalize|insert|list}`).
`insert` refuses if any row is unverified and re-checks that the stored value still
matches its text. Spacing 6.5 s between calls; retries on 429/5xx.

**State:** 63 rows staged for AAPL (24), CAT (27), COST (12); 25 of them carry
extraction errors (value not found or rejected by the normaliser). The other seven
companies were not extracted (free-tier quota). Nothing inserted.

## 6. Prices — `ingest/prices.py` (not yet run)

Tiingo daily prices → `prices` (unadjusted) + `corporate_actions` (splits, dividends).
Adjustment happens at query time. A reconciliation re-derives split-adjusted returns from
our rows and compares them with Tiingo's adjusted series (tolerance 0.5%, dividend
ex-dates excepted); Stooq is a cross-check. Needs `TIINGO_API_KEY`. CLI:
`uv run python -m us_rag.ingest.prices [--tickers …] [--refresh]`.

## 7. Units normaliser — `units.py`

Used by U13 and for any text quantity:

| Input | Result |
|---|---|
| `"$1,240 million"` | 1,240,000,000 |
| `"(1,234)"` with header `$ in millions` | −1,234,000,000 |
| `"$6.13"` as per-share | 6.13 (scale-exempt; a scale word here is an error) |
| `"350 bps"` | 0.035 |
| `"1,240"` with no scale anywhere | **rejected** (`UnitError`) |

Inline scale beats header scale. All arithmetic in `Decimal`.

## 8. Chunk sets — `ingest/chunksets.py`

A chunk set is all filings cut into pieces by one rule. Several can exist side by side, so that the
evaluation can compare them. `make index` builds them.

| Set | Chunk size, overlap | Parents |
|---|---|---|
| `standard` | 800, 100 estimated tokens | None. Built by section 4 above |
| `small` | 400, 50 exact tokens | None |
| `parent_child` | 200, 25 exact tokens | 1,000 tokens; a search finds the small chunk, the answer may use the parent |

```python
build_chunk_set(conn, name, embedder, *, sparse=False, tickers=None) -> ChunkSet
```

```text
 stored filings ─1─► CUT, one filing at a time ─2─► chunk table ─3─► EMBED, 16 at a time ─4─► complete
```

Arrows: 1 the sections, found by the same code as in section 4; 2 chunks without vectors; 3 chunks that
still lack a vector; 4 the mark in `chunk_sets`, set only when nothing is missing.

**Rules**

- **It can stop at any moment.** Each filing and each batch is saved. A second run continues.
- **Unfinished sets cannot be searched.** A set stays `building` if a filing had a problem or if only
  some companies were asked for (`TICKERS=`). A finished set that receives a new filing is `building`
  again.
- **One builder at a time** per table, held by a database lock.
- **The original `standard` table is never cut again and its vectors are never written.** Only word
  weights and token counts can be added. For another embedder, its chunks are **copied** into a new
  table and get new vectors, so every embedder sees the same text.
- **Exact token counts** for `standard` come from `make token-counts`. It loads the tokenizer, not the
  model.

The exit code is 0 for complete, 1 for unfinished, 130 for stopped by hand.

## 9. Tests that pin this

`test_ingest_edgar.py`, `test_facts_load.py`, `test_narrative.py`, `test_section_audit.py`,
`test_headline.py`, `test_prices.py`, `test_units.py`, `test_build_chunksets.py`, and gates 1 to 3.
