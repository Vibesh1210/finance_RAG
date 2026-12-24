# ADR-0027: Documents of the old plan are removed; git keeps them

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-12-24 |
| **Type** | Process |

## Context

R1 (ADR-0025) replaced the earlier plan, but many documents still described that plan: its phases (M0),
its learning steps (L1 to L5), and engineering steps that were finished long ago. A reader could not tell
what was still true. The owner asked for a tidy folder, with every unnecessary document removed, and for
each ADR to be reviewed: removed if not required, rewritten if required.

## Decision

- **A document stays only if it is true today and something needs it:** a reader, the code, a gate, or
  work that is still owed. The original design in `docs/implementation/archive/` is the one exception,
  because comments in the code cite it.
- **An ADR stays only while its decision governs the project.** It may be rewritten to the current truth.
  This replaces the earlier rule that an ADR is never edited after it is accepted.
- **Numbers of removed ADRs are never used again.** The [index](README.md) lists each one with a reason.
- **Removal is done in git,** so the last version can always be read. The state before this clean-up is
  commit `6f51cd5`.

What was removed on 24 December 2026:

| Removed | Reason |
|---|---|
| Seven ADRs (0001, 0009, 0015, 0016, 0017, 0018, 0024) | See the index |
| `docs/learning_docs/old_walkthroughs/` | Notes per old phase; the folder's own page listed errors in them |
| `docs/implementation/current/E1_engineering_foundation.md` | A finished plan; its decisions are in ADR-0021 |
| `docs/implementation/completed/m0_phases_0-5.md` | Results and limits that are no longer true; the current ones are in `status.md` |
| `frontend/docs/interview_ui_design.md` | A larger design that had already been set aside for the short one, `interview_ui_v1.md` (since replaced too, by ADR-0029) |
| The old step order in `roadmap.md` | Replaced by R1 |

## Consequences

- The folder is shorter, and what it says can be trusted.
- The history of a decision is no longer visible in the folder. It has to be looked up in git.
- When a step is finished, its plan moves to `docs/implementation/completed/` only if it is worth keeping.
