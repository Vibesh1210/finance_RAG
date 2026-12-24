# ADR-0004: ExxonMobil is pinned to its earlier SEC identity

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-07-10 |
| **Type** | Data |

## Context

On 1 July 2026 a new holding company, ExxonMobil Holdings Corp (CIK 0002115436), took over the ticker
XOM. When this was checked on 10 July 2026, it had filed no annual or quarterly report. Every filing
for fiscal 2024 and 2025 belongs to the earlier company, Exxon Mobil Corp (CIK 0000034088). A CIK is
a company's permanent ID number at the SEC.

## Decision

`CIK_OVERRIDES` in `backend/src/us_rag/universe.py` pins XOM to 0000034088, and `universe.json`
carries a note with the reason. Which company a ticker means is treated as something that changes
over time.

## Consequences

- The right filings are loaded. Gate 1 checks that XOM resolves to 0000034088.
- Look at this again if a filing of the new holding company is ever to be loaded.
