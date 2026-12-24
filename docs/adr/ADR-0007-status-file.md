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

[`docs/status.md`](../status.md) is that place. It is updated
whenever a step changes, a blocker appears or goes, or progress is worth knowing. It also holds the order of
the steps and what each open step waits for (ADR-0030).

## Consequences

- It never decides a design. How the system is built stands in `docs/hld.md` and `docs/lld/`; what a step
  must deliver stands in its plan in `docs/plans/`, or in `frontend/docs/` for the user interface.
- Older history is in `git log`, not in this file.
