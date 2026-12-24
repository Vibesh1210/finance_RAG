# ADR-0019: Documents live in three sections

| | |
|---|---|
| **Status** | Accepted (tidied by ADR-0027) |
| **Date** | 2026-09-26 (rewritten 2026-12-24) |
| **Type** | Process |

## Context

Documents mixed what was built with what was planned, and some no longer matched the code.

## Decision

All shared documents live under `docs/`, in three sections:

| Section | Holds |
|---|---|
| `docs/production/` | The system as built: overview, high-level design, one page per component in `lld/`, evaluation, runbook, and these decision records in `adr/` |
| `docs/learning_docs/` | The same system in plain words, for the owner's learning |
| `docs/implementation/` | Status, roadmap, future ideas, the owner's sign-off checklist, finished plans in `completed/`, and the original design in `archive/` |

The root keeps `README.md`, `CLAUDE.md` and `START_HERE.md`. Documents about the user interface live in
`frontend/docs/` (ADR-0022).

## Consequences

- If a production document and the code disagree, the code is right and the document is corrected. A
  change to the code changes the matching page in the same step.
- The two files in `archive/` stay unchanged, because comments in the code cite them as "design §N" and
  "execution plan Phase N".
- A step that is being built has its plan in `docs/implementation/current/`. The folder exists only
  while there is such a step.
- Gate 0 checks that the main documents exist at these paths.
