# ADR-0024: Finish M0 and L1–L5 first; showcases and E2/E3 after L5

| | |
|---|---|
| **Status** | Order superseded by ADR-0025 |
| **Date** | 2026-10-24 |
| **Type** | Scope |

## Context

The roadmap interleaved the RAG learning steps (L1–L5) with portfolio work (Showcase 1
README after sign-off, Showcase 2 demo after L1) and engineering steps (E2 evaluation
gates in CI right after sign-off, E3 releases with the demo). The user (2026-10-24):
"let's finish M0 and L1–L5 first, this is not a devops project."

## Decision

New order: **M0 sign-off + B1 → L1 → L2 → L3 → L4 → L5 → Showcase 1, Showcase 2, E2,
E3.**

- **B1 counts as finishing M0.** It fixes wrong answers (a margin shown as "$0 million",
  "growth" answered as revenue), not tooling, and L1 should not measure known bugs.
- **Showcases after L5.** The README and the demo video are made once, with final
  numbers, instead of being updated after every L step. Each L step records its results
  in its completed plan for Showcase 1 to gather.
- **E2 and E3 after L5**, to be revisited then. Gates 2–5 keep running locally before
  each merge; CI stays at E1's four jobs.
- **The pull-request workflow (ADR-0021) stays:** branch per step, four CI checks, merge
  by pull request.

## Consequences

- Amends ADR-0017 (showcase placement) and ADR-0021 (E2/E3 timing).
- Until E2, a change that lowers recall can merge if nobody runs gates 3–5 locally; the
  pull-request template already asks for them.
- The README stays out of date until after L5.
