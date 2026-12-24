# LLD · Site export: real data for the showcase site

The showcase site explains this system to people who cannot run it. It is made of fixed files, without a
server behind it. The **site export** writes the data those pages show: figures, recorded answers, results
and drawings, as JSON files that are kept in git. This low-level design (LLD) describes how.

It matters because the material is **not** in git: the database, the raw filings (`blobs/`), the traces
and the evaluation runs exist on one laptop. What is not exported cannot be shown.

| File (in `backend/src/us_rag/site_export/`) | Holds |
|---|---|
| `__main__.py` | The four commands |
| `common.py` | The header of every file, sources with their hashes, writing |
| `results.py`, `corpus.py` | The results table and the configurations; what is loaded |
| `documents.py`, `markdown.py` | Glossary, decisions, future, drawings, status: read from our documents |
| `stories.py` | The values of the ten animated flows |
| `recordings.py` | The recorded questions |
| `schema_check.py`, `secret_scan.py` | The two tests that a file must pass before it is written |
| `check.py` | `make site-check` |
| `texts.yaml` | The words that a person wrote, each with its source |

```text
 database (read only) ──1─┐
 traces, runs, blobs ───2─┤                    ┌─► frontend/src/data/*.json
 docs, results.jsonl ───3─┼─► build ─5─► schema ┤    and stories/*.json
 texts.yaml ────────────4─┘             + scan  └─► frontend/public/recordings/*.json
                                          ▲
 question ─6─► code of POST /query ─7─────┘
```

Arrows: 1 facts, chunks, links, dates; 2 what recorded runs did; 3 documents and scores; 4 plain names and
short reasons; 5 one document per file; 6 a question of the fixed list; 7 the reply with its trace, cleaned
by the API's own code.

## 1. Commands

| Command | Does | Needs |
|---|---|---|
| `make site-data` | Writes everything except new recordings | Database, files on this machine |
| `make site-results` | Only `configurations.json` and `results.json` | Files in git |
| `make site-record IDS=…` | Asks questions and saves the answers. `IDS` is `no-llm`, `all`, or IDs with commas | Database, embedder; an LLM for two questions |
| `make site-check` | Compares what is written with documents, results and database. Writes nothing | Files in git; more with the database |

`site-record` says how many LLM calls it may make, and stops there unless `CONFIRM=1` is given. With
`FROM_TRACE=1` it asks nothing and exports the saved runs again.

Set `US_RAG_EMBED_DEVICE=mps` for recordings on the laptop, and `HF_HUB_OFFLINE=1`: without it, the library
that loads the embedder looks for a newer version on the internet.

## 2. The files

Each file has a JSON Schema, a machine-readable list of its fields, in `frontend/src/data/schemas/`. The
`description` in it explains the shape. This page does not repeat the fields.

| File | Source |
|---|---|
| `corpus.json` | Database, `universe.json` |
| `configurations.json`, `results.json` | `configurations.yaml`, `evaluation_results/results.jsonl` |
| `glossary.json`, `decisions.json`, `future.json`, `diagrams.json` | The HLD, sections 24, 23, 21 and 18, and its 22 drawings; `texts.yaml` |
| `status.json` | [Status](../status.md), each count with its line |
| `stories/<flow>.json` | Named runs, database, stored filings |
| `recordings/index.json`, `recordings/<id>.json` | The questions, asked for this purpose |

Every file starts with `schema`, `exported_at`, `code_version` and `sources`. A source is a path and the
SHA-256 hash of the file, or of one section (`docs/hld.md#24-glossary`). A database has no hash. In stories
and recordings `code_version` names the code that gave the answer, and `export_code_version` the code that
wrote the file.

## 3. How it works

**Results.** The rows are chosen by the report's own functions, `read_rows` and `newest_rows`, and `display`
is the report's own text. So the site and `evaluation_results/report.md` cannot show different rows. The
mark `draft` is carried on every row and on the file: until the owner confirms the answer keys, every score
is provisional.

**Stories.** A flow shows values of a recorded run. What no trace holds is read elsewhere: exact dates from
`facts`, links from the graph tables, section lengths from the stored filing. Each value is compared with a
second source where there is one. Example: the distances of the text flow are computed from the saved vector
of the question, and are used only if they give the order that the run recorded. A value that does not exist
is not invented: `missing` names it, with the reason.

**Recordings.** The application of the [API](api_and_mcp.md) runs inside the process and gets a real
`POST /query`. Questions without an LLM come first. The two with an LLM share one limit of 10 calls. After
the first error of the LLM no further call is made. If it falls back to less than was asked, the answer does
not count as a recording. An older real run may stand in, with a label.

**Writing.** A document is checked, compared with the file on disk, and written only if its content changed.
`exported_at` and the version of the exporting code are left out of the comparison. So a second export
without a change leaves every file as it was.

## 4. Rules

- The site calculates nothing. Sums, ranks, distances and formatted figures are exported.
- Dollars are written in whole millions. A figure that would need rounding stops the export.
- The export uses the login that can only read.
- A filing passage is exported only if a recording or a story shows it, with its filing, section and date.
- A field that the schema does not name stops the export.
- The scan refuses keys, e-mail addresses, paths of this machine, database addresses, private network
  addresses and the word for a login secret. It also looks for the real keys of this machine. It names the
  kind and the line, never the value.
- E-mail addresses of press contacts in filings are replaced by `[e-mail address left out]`, and the file
  says so.

## 5. How it fails

| Situation | What happens |
|---|---|
| A field without a schema entry, or a find of the scan | The file is not written, and the command stops with the reason |
| A storyboard's value no longer agrees with the code or the data | The command stops and names it |
| A trace, run or filing is not on this machine | `site-data` stops. `site-check` says what it could not compare |
| No database | `site-check` still checks fields, secrets, hashes, links and everything built from files |
| The LLM's quota is used up | No further call. The index says why a question has no recording |
| A document changed after the export | `site-check` reports it: run `make site-data` |

## 6. Tests that pin this

`test_site_export.py`: a planted key, address and path are found and not repeated; every exported file fits
its schema; every score agrees with `report.md`; the second export equals the first; a broken file is not
written; the limit on LLM calls; a question through the API into a clean file, on a small test database.

## 7. Known limits

- The words in `texts.yaml` are written by hand. The export proves that their source exists, not that they
  say the same.
- Schemas are strict. A new field in a trace stops the next recording until its schema names it. The saved
  trace is not lost: `FROM_TRACE=1` exports it afterwards.
- `site-check` in a fresh copy of the repository cannot compare the stories, because their sources are not
  in git.
- The scan knows shapes of secrets. It cannot recognise a private remark in ordinary words.
