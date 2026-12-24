# ADR-0010: A stored quarter may last 83 to 111 days

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-07-19 |
| **Type** | Data |

## Context

Gate 1 checks that stored fiscal periods have a believable length. At first it expected every quarter
to last 13 or 14 weeks. Costco's calendar has three quarters of 12 weeks and one of 16 (83 and 111
days between first and last day), so correct data failed.

## Decision

A quarter may last 83 to 111 days, and a full year 360 to 372 days. A list of exact lengths was
rejected, because calendar quarters vary by a day or two.

## Consequences

- Costco's real quarters pass, and an impossible length is still caught.
- The check only tests stored dates. Dates are still looked up, never calculated (rule U8).
