# ADR-0007: One status file says where the project stands

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-07-17 (rewritten 2026-12-24) |
| **Type** | Process |

## Context

Any person or AI that opens the repository needs one place that says what is done, what is running and
what is blocked.

## Decision

[`docs/implementation/status.md`](../../implementation/status.md) is that place. It is updated
whenever a step changes, a blocker appears or goes, or progress is worth knowing.

## Consequences

- It reports state only. It never decides a design or a plan: those are in `docs/production/` and
  `docs/implementation/roadmap.md`.
- Older history is in `git log`, not in this file.
