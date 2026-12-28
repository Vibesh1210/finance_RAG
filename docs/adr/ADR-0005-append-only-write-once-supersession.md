# ADR-0005: Facts are append-only, with one link that is written once

| | |
|---|---|
| **Status** | Accepted. **Amended by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):** who checks press-release figures |
| **Date** | 2026-07-11 |
| **Type** | Architecture |

## Context

A company can restate a figure later. The old figure must stay, because a question about an earlier
date must still get it. So rows in the table `facts` are only added, never changed (rule U11). But the
old row has to point to its replacement, in the column `superseded_by`, and setting that is an update.

## Decision

A database trigger, `facts_append_only`, enforces the rule:

- a delete is always refused;
- the only update allowed is to set `superseded_by` once, from empty, with every other column
  unchanged.

A `TRUNCATE` does not fire this trigger. Gate 1 therefore searches the source code under `backend/src`
for it, and for deletes and updates on `facts`.

## Consequences

- Even faulty code cannot rewrite history.
- A mark such as `human_verified` cannot be changed after a row is stored. Figures from press releases
  must therefore be checked **before** they are inserted: by code and by a second agent (ADR-0032; at first, by a
  person). They are stored with `human_verified = false`, because no person has read them. 63 are waiting.
