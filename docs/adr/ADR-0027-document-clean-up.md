# ADR-0027: Documents of the old plan are removed; git keeps them

| | |
|---|---|
| **Status** | Accepted (the layout is now set by ADR-0030) |
| **Date** | 2026-12-24 |
| **Type** | Process |

## Context

R1 (ADR-0025) replaced the earlier plan, but many documents still described that plan: its phases (M0),
its learning steps (L1 to L5), and engineering steps that were finished long ago. A reader could not tell
what was still true. The owner asked for a tidy folder, with every unnecessary document removed, and for
each ADR to be reviewed: removed if not required, rewritten if required.

## Decision

- **A document stays only if it is true today and has a reader** (the first rule of ADR-0030). The original
  designs in `docs/archive/` are the one exception to "true today", because comments in the code cite them.
- **An ADR stays only while its decision governs the project.** It may be rewritten to the current truth.
  This replaces the earlier rule that an ADR is never edited after it is accepted.
- **Numbers of removed ADRs are never used again.** The [index](README.md) lists each one with a reason.
- **Removal is done in git,** so the last version can always be read.

There were two clean-ups on 24 December 2026:

| Clean-up | What was removed | The state before it |
|---|---|---|
| First | Seven ADRs, the old walkthroughs, two finished plans, the larger of two designs for a user interface, and the old order of steps | Commit `6f51cd5` |
| Second | See the table in [ADR-0030](ADR-0030-documents-layout.md) | Commit `b3de050` |

## Consequences

- The folder is shorter, and what it says can be trusted.
- The history of a decision is no longer visible in the folder. It has to be looked up in git.
- When a step is finished, its plan is deleted, after its content has moved into the design documents
  (ADR-0030).
