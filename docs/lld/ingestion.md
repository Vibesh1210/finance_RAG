# LLD · Ingestion

Ingestion moves data from the SEC (and later share prices from Tiingo) into the database. This low-level
design (LLD) describes each step. Ingestion is run by hand, before any question is asked. No gate (a
script that proves a build step still works) downloads anything. The order of the steps matters.

XBRL is the format in which companies tag each number they file. An ADR is a short record of one decision ([list of decision records](../adr/README.md));
"U13", "I1" and "design §" point to the original design and an earlier step
([explained here](README.md)).

```text
 SEC
  │ 1 backfill
  ▼
 raw files + documents
  │ 2 facts_load                │ 3 narrative
  ▼                             ▼
 facts, fiscal_calendars       chunks + vectors
  ▲                             │ 6 chunksets
  │ 4 headline, after checks    ▼
  │ 5 prices (own tables)      more chunk sets
```

Arrows: 1 filings are downloaded and registered; 2 tagged numbers become facts, and the periods they name
become the calendar; 3 the text is cut and turned into vectors; 4 figures from press releases, loaded only
after code and a second agent have checked them; 5 daily prices; 6 the same text cut in other sizes. Steps 1, 2 and 3 must
run in this order. Steps 4 and 5 have not been completed.

| File | Does |
|---|---|
| `ingest/edgar.py` | Every request to the SEC |
| `ingest/backfill.py` | Chooses, downloads and registers filings |
| `ingest/facts_load.py` | Tagged numbers into `facts`, periods into `fiscal_calendars` |
| `ingest/narrative.py` | Filing text into chunks and vectors |
| `ingest/section_audit.py` | Finds wrongly cut sections |
| `ingest/headline.py` | Figures from press releases |
| `ingest/prices.py` | Share prices |
| `ingest/chunksets.py` | The other chunk sets, word weights, token counts |
| `units.py` | A quantity written in words or digits into an exact number |

## 1. The SEC client (`ingest/edgar.py`)

The SEC allows ten requests per second and asks for a contact address. The client enforces both (design
§3.1).

| Mechanism | Detail |
|---|---|
| Contact address | Required in the User-Agent, and must contain `@`. Without it the client cannot be created: `FairAccessError` |
| Speed | One request every 0.125 s, so 8 per second. The limit is fixed in the code; no setting raises it |
| Measurement | Requests in each moving second are counted. Ten or more count as a violation. The counts go to `blobs/_edgar_stats.json`, and gate 2 requires zero |
| Repeats | Up to 5 tries. On HTTP 403, 429 and 5xx it waits as long as the server asks, else 1, 2, 4, 8 seconds |

It reads the list of filings and the tagged numbers of a company, the files of a filing, and the filing's
index page, which names the press release.

## 2. Backfill (`ingest/backfill.py`)

For each company:

1. Load the list of filings and the tagged numbers. Copies are kept in `blobs/`; `--refresh` fetches again.
2. Work out the window: from the first day of fiscal 2024 to the last day of fiscal 2025, as the company's
   own annual figures give them. They are compared with the typed-in periods; a difference stops the run
   with `CorpusError` (ADR-0020).
3. Choose: 10-K and 10-Q whose period ends in the window, and 8-K accepted between the start of fiscal
   2024 and the 10-K of fiscal 2025. Corrections (`/A`) are included.
4. Download the main document, and for an 8-K its EX-99 attachments, into `blobs/<TICKER>/<accession>/`.
   Add a row to `documents`.

A filing already fetched is skipped, so the command can be repeated.

```bash
uv run --no-sync python -m us_rag.ingest.backfill [--tickers …] [--dry-run] [--refresh]
```

## 3. Facts (`ingest/facts_load.py`)

```text
 companyfacts.json ─1─► entries ─2─► rows we keep ─3─► facts ─5─► links old ─► new
                                          │
                                          └────4─────► fiscal_calendars
```

Arrows: 1 only numbers from 10-K and 10-Q, read as exact decimals; 2 those of our filings, and for each
number the latest version from before them; 3 with the filing's acceptance time as knowledge time; 4 the
first and last days of years and quarters; 5 the supersession links (which row replaced which).

**Rules**

- **`fy` and `fp` are never read.** The SEC's data gives each number a fiscal year and period, but they
  describe the *filing*, not the number. Trusting them would file a 2017 quarter as fiscal 2019. Only the
  first and last day count. Gate 2 feeds in false labels and checks that the dates win.
- **Exact values.** Numbers never pass through floating point. Two different values for one number in one
  filing stop the load.
- **What counts as the same number:** same tag, unit, first day and last day.
- **Supersession (U11).** Among versions of the same number, in the order they became known, a different
  value replaces the older ones. A figure from a press release (`8K-EX99`) takes part; a `derived` one
  never does.
- **The fourth quarter in the calendar** is what remains of the reported year after the reported third
  quarter. Its dates come from filed boundaries, never from a formula (ADR-0020).

```bash
uv run --no-sync python -m us_rag.ingest.facts_load [--tickers …]
```

## 4. Text (`ingest/narrative.py`)

```text
 HTML ─1─► blocks ─2─► headings ─3─► sections ─4─► chunks ─5─► table ─6─► vectors
```

Arrows: 1 paragraphs of visible text, without scripts and hidden parts; 2 lines such as "Item 1A", but not
the table of contents; 3 section name → its paragraphs; 4 pieces of at most about 800 tokens, repeating
at least about 100, never across a section; 5 rows with the filing's knowledge time; 6 from bge-m3, for each chunk
that has none.

| Filing | Sections kept |
|---|---|
| 10-K | Item 1 (business), Item 1A (risks), Item 7 (management's discussion), Item 7A (market risk) |
| 10-Q | Part I Item 2 (management's discussion), Part I Item 3 (market risk), Part II Item 1A (risks) |
| 8-K | The attached press releases (EX-99), whole. Never the form itself |

Left out: the financial statements and their notes (10-K Item 8, 10-Q Part I Item 1). Their numbers come
from the tagged facts. The text of the notes is not loaded (ADR-0023).

**Sections without a body under their heading.** JPMorgan, Deere and ExxonMobil give only a page number at
Items 7 and 7A. The section is then found by its title ("Management's discussion and analysis…", "Market
risk") and ends at a stop title: market risk, or the start of the financial statements in one of its usual
wordings. Three rules, added in step I1, stop it from running on:

1. A title followed within two lines by a link or a page number is a line of a contents list, not a start.
2. A section found by its title also stops at the next Item heading.
3. A stop title may end in a full stop.

So the market risk of JPMorgan and Deere has no section of its own: it is part of management's discussion.

**The audit (`section_audit.py`).** `audit_sections(sections)` looks at one filing and names three faults:
two sections that share more than 20% of their paragraphs; a market-risk section larger than its
management's discussion; a section that opens with a list of page numbers. Gate 2 runs it over every stored
10-K and 10-Q. Size alone is no fault: JPMorgan's discussion is long.

**Cutting.** Paragraphs are packed until 800 tokens are reached. A paragraph that is too long is split into
sentences. The next chunk starts with the last paragraphs of the one before, whole, until they hold at least 100
tokens; so the repeated part is often longer. Tokens are **estimated** here as characters divided by 4, so the largest real chunk has 1,632.
This is the chunk set `standard`; the newer sets count exactly ([Chunk sets](#8-chunk-sets-ingestchunksetspy)).

**Vectors.** Model `BAAI/bge-m3`, 1,024 numbers per chunk, on the processor (CPU) by default, 8 at a time.
The limit is 2,048 tokens, so no chunk is cut (ADR-0011). `US_RAG_EMBED_DEVICE`, `US_RAG_EMBED_BATCH` and
`US_RAG_EMBED_MAXLEN` change this.

A filing already cut is skipped. A 10-K or 10-Q in which a section comes out empty is reported.

```bash
uv run --no-sync python -m us_rag.ingest.narrative [--tickers …] [--embed]
```

## 5. Figures from press releases (`ingest/headline.py`)

A press release appears two to four weeks before the quarterly report and carries no tags. Its figures can
only be read from the text (U13). The work is divided:

| Who | Does |
|---|---|
| Gemini | Copies revenue, net income and diluted earnings per share **letter for letter**, with the sentence |
| Code | Turns the copied text into an exact number. A number without a stated scale is refused |
| Code | Compares each row with the release: the quote stands there word for word and gives the same amount |
| A second agent | Reads each row beside the release: right company, right quarter, and not an adjusted figure ([ADR-0032](../adr/ADR-0032-three-checks-no-manual-verification.md)) |
| Code | Loads the rows only if **every** row with a value has passed both, marked as preliminary, with `human_verified = false` |

```bash
uv run --no-sync python -m us_rag.ingest.headline {extract|normalize|insert|list}
```

**State:** 63 rows are waiting in `fixtures/u13_staged.json`: Apple 24, Caterpillar 27, Costco 12. 25 of
them hold an extraction error, and rows without a value are left out. Of the 38 with a value, code refuses three figures of earnings per
share (two of Apple, one of Costco), because their quote does not stand in the release word for word. They have to be repaired or removed
before anything is loaded. Check the rest: [runbook](../runbook.md#check-figures-that-a-gate-waits-for). The other seven companies were not read, because Gemini's free quota ended.
Nothing has been loaded.

## 6. Prices (`ingest/prices.py`): not yet run

It would load daily prices from Tiingo as traded, with splits and dividends in a table of their own, and
compare its returns with Tiingo's adjusted ones (0.5% tolerance) and with a second source. It needs
`TIINGO_API_KEY`.

## 7. Quantities (`units.py`)

`parse_quantity(text, *, header=None, metric_class="currency") -> Quantity` is used for press releases and
for any quantity in text:

| Text | Result |
|---|---|
| `"$1,240 million"` | 1,240,000,000 |
| `"(1,234)"` in a table headed `$ in millions` | −1,234,000,000 |
| `"$6.13"` per share | 6.13. A scale word here is an error |
| `"350 bps"` (basis points) | 0.035 |
| `"1,240"` with no scale anywhere | **Refused** with `UnitError` |

A scale beside the number counts before the one in the heading. All arithmetic is in exact decimals.

## 8. Chunk sets (`ingest/chunksets.py`)

A chunk set is all filings cut by one rule. Several exist side by side, so that the evaluation can compare
them. `make index` builds them.

| Set | Chunk size, overlap | Parents |
|---|---|---|
| `standard` | 800 estimated tokens. The overlap is whole paragraphs, until at least 100 are reached, so it is often more | None. Cut by the text step above |
| `small` | 400, 50 exact tokens | None |
| `parent_child` | 200, 25 exact tokens | 1,000 tokens. A search finds the small chunk; the answer may use the parent |

```python
build_chunk_set(conn, name, embedder, *, sparse=False, tickers=None) -> ChunkSet
```

```text
 stored filings ─1─► CUT ─2─► chunk table ─3─► EMBED ─4─► mark as complete
```

Arrows: 1 the sections, found by the same code as in the text step, one filing at a time; 2 chunks without
vectors; 3 those that still lack one, 16 at a time; 4 written in `chunk_sets` only when nothing is missing.

**Rules**

- **It can stop at any moment.** Each filing and each batch is saved. A second run continues.
- **Unfinished sets cannot be searched.** A set stays `building` if a filing had a problem or if only some
  companies were asked for (`TICKERS=`). A finished set that receives a new filing is `building` again.
- **One builder at a time** per table, held by a database lock.
- **The first `standard` table is never cut again and its vectors are never written.** Only word weights
  and token counts can be added. For another embedder, its chunks are **copied** into a new table and get
  new vectors, so each embedder sees the same text.
- **Word weights (`SPARSE=1`)** come from the embedder in our process or from
  [our own model server](model_gateway.md#5-our-own-model-server). Before any work, `check_sparse()` asks
  the embedder whether it gives them. A server that does not is found in the first second, not after hours.
- **Exact token counts** for `standard` come from `make token-counts`. It loads the tokenizer (the part
  that splits text into tokens), not the model.

**State:** all three sets are complete for both embedders, the one in the laptop's process and the one on the GPU server. The
server's three sets have word weights for every chunk; it built `small` at 16.5 chunks per second. On the 8 GB laptop the word
weights ran at about 0.37 chunks per second and were stopped twice for low memory.

## 9. How it fails

| What happens | What you see |
|---|---|
| No contact address | `FairAccessError` before the first request |
| The SEC refuses five times | `FairAccessError` with the last status |
| A company's dates do not fit | `CorpusError` or `FactsLoadError`; nothing of that step is stored for it |
| Two values for one number in one filing | `FactsLoadError` |
| A section comes out empty | It is listed in the output |
| `make index`: a filing could not be read | It is listed, and the set stays `building` |
| `make index`: another run is working on the set | `ChunkSetError` |

`make index` ends with 0 when complete, or when it did the companies you asked for; 1 for an error or an
unfinished set; 130 when stopped by hand.

## 10. Tests that pin this

`test_ingest_edgar.py`, `test_facts_load.py`, `test_narrative.py`, `test_section_audit.py`,
`test_headline.py`, `test_prices.py`, `test_units.py`, `test_build_chunksets.py`, `test_serve_models.py` (a
set with word weights over HTTP), and gates 1 to 3. No test calls the SEC.

## 11. Known limits

- New filings are not picked up by themselves; someone has to run the steps.
- Tables become plain lines of text. A chunk can be cut away from the note "(in millions)" above its table.
  The check of written answers looks for the note further up
  ([Answering, "Checking"](answering.md#4-checking-stagescheckpy)).
- The notes to the financial statements are not loaded.
- No set has been built with a real model over HTTP or on a graphics processor.
