# ADR-0012: Building continues while the owner's checks are open; scores stay provisional

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-07-31 (rewritten 2026-12-24) |
| **Type** | Process |

## Context

Some checks can only be done by the owner: comparing figures with the real filings, getting a key for
share prices, checking press-release figures, and confirming one restatement. The answer keys were
drafted by an AI from the same data that they test. Waiting for all this would have stopped the build.

## Decision

Building continues, under three conditions:

- every score is called **provisional** until the owner has checked the answer keys;
- the search baseline in `golden/thresholds.yaml` stays empty until then;
- gates 2 and 3 may be red on these items only. A gate is a script that proves the system keeps a
  promise.

## Consequences

- No score may be quoted as a result yet.
- `make gates` stops at gate 2. Run a later gate by itself, for example `make gate PHASE=5`.
- The open items are in [`m0_signoff_checklist.md`](../../implementation/m0_signoff_checklist.md) and
  in [`status.md`](../../implementation/status.md#waiting-for-the-owner).
