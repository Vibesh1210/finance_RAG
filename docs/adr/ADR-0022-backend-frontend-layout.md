# ADR-0022: Separate `backend/` and `frontend/` folders

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-09-26 (rewritten 2026-12-24) |
| **Type** | Architecture |

## Context

The owner asked for a folder of its own for the user interface, clearly separated from the Python code.

## Decision

| Place | Holds |
|---|---|
| `backend/` | Python source, database definitions, tests, gates and scripts |
| `frontend/` | The user interface, and its design documents in `frontend/docs/` |
| Root | Python settings and lock file, `Makefile`, Docker files, `configurations.yaml`, fixtures, test questions, `universe.json`, and downloaded filings |

The Python package is still called `us_rag`, installed from `backend/src/us_rag`. Shared documents stay
in `docs/` (ADR-0030). Plans for the user interface stay in `frontend/docs/`, not in `docs/plans/`.

## Consequences

- `make` and `uv` commands are run from the root.
- Calculations, database access and model calls belong in `backend/`. A user interface only shows the
  results.
- No user interface is built on this branch. One is planned, step UI1 (ADR-0029). The web API in `backend/src/us_rag/serve/` can serve one.
- `design_us.md` and `execution_plan_us.md` in `docs/archive/` still show the paths from before the move.
