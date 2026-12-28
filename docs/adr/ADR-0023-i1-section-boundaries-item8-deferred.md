# ADR-0023: Every filing's section boundaries are checked; statement notes are left out

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-10-23 (rewritten 2026-12-24) |
| **Type** | Data |

## Context

Filing text is cut into sections, such as risk factors (Item 1A) and management's discussion (Item 7),
before it is cut into chunks. In September 2026 about 420 chunks, 6% of the index, had the wrong
section label: some sections of JPMorgan and Deere ran to the end of the document. Checking a few
filings by hand had not shown it.

The first design also wanted the notes to the financial statements (Item 8). They had never been
loaded, and nobody had written that down. An estimate gave about 2,500 more chunks, 35% of the index,
with fragile extra code for some companies. No test question needs them.

## Decision

1. **Check every filing.** `ingest/section_audit.py` looks for the three shapes this fault took:
   sections that overlap, a market-risk section larger than the discussion it belongs to, and a section
   that opens with a table of contents. Gate 2 runs it as check 4b, because gate 2 already owns the
   sections.
2. **Leave the notes out**, and the statements in quarterly reports too. The figures in the statements
   are already in the database as tagged numbers.

## Consequences

- A fault of this kind fails gate 2 at once.
- A question about accounting policies, lawsuits or debt terms finds only what the loaded sections say
  about them.
- Loading the notes is listed in [section 21 of the HLD](../hld.md#21-future-scope), future scope.
- How the fault was found and corrected was written down in the plan of that step, I1. To read it:
  `git show b3de050:docs/implementation/completed/I1_ingestion_quality.md`.
