# ADR-0003: `universe.json` is generated, never edited by hand

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-07-10 |
| **Type** | Architecture |

## Context

The list of ten companies needs each company's CIK, its permanent ID number at the SEC. A mistyped
number would load the wrong company without any error.

## Decision

`backend/scripts/build_universe.py` generates `universe.json` from two inputs:

- `fixtures/company_tickers.json`, a saved copy of the SEC's own ticker list;
- the fixed constants in `backend/src/us_rag/universe.py`.

The SEC's list decides the CIK. The one exception is an entry in `CIK_OVERRIDES`, which names another
company record on purpose and says why (ADR-0004). Gate 0, the first of the scripts that prove the
system keeps its promises, generates the file again and compares it byte for byte.

## Consequences

- An edit by hand fails gate 0.
- To change the companies, change the inputs and generate the file again.
- `make verify-live` compares the saved copy with the SEC's current list.
