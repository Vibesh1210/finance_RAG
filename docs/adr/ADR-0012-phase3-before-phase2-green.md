# ADR-0012: Building continues while checks are open; scores stay provisional

| | |
|---|---|
| **Status** | Accepted. **Amended by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):** the checks are no longer done by the owner |
| **Date** | 2026-07-31 (rewritten 2026-12-24) |
| **Type** | Process |

## Context

When this was decided, some checks were to be done only by the owner: comparing figures with the real filings, getting a key for
share prices, checking press-release figures, and confirming one restatement. The answer keys were
drafted by an AI from the same data that they test. Waiting for all this would have stopped the build.

## Decision

Building continues, under three conditions:

- every score is called **provisional** until its answer keys have passed the three checks of
  [ADR-0032](ADR-0032-three-checks-no-manual-verification.md) (at first: until the owner had checked them);
- the search baseline in `golden/thresholds.yaml` stays empty until `golden_text` has passed them;
- gates 2 and 3 may be red on these items only. A gate is a script that proves the system keeps a
  promise.

## Consequences

- No score may be quoted as a result yet.
- `make gates` stops at gate 2. Run a later gate by itself, for example `make gate PHASE=5`.
- The checklist of 159 items for the owner is removed (ADR-0032). What is still open stands on the
  [status page](../status.md#checks-that-agents-do-next).
