# ADR-0014: Rules choose the lane by default; a model can be switched on

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-08-06 (rewritten 2026-12-24) |
| **Type** | Architecture |

## Context

The router decides which lane (path from question to answer) a question takes. The first design used
an LLM (large language model) for this. The most harmful mistake would be to send a question about an
exact number to text search.

## Decision

- The default router, `rules`, uses fixed rules. It finds the company first, then applies ordered word
  patterns. It returns a lane, a confidence and a reason.
- A second version, `model`, asks an LLM to name the lane. A configuration chooses it
  (`with_model_router`). Companies are still found by code, and code still checks two things: a company
  we do not cover, and a figure that is not a company total.
- If the model's reply cannot be used, the rules decide and the trace (the record of the question) says
  so. In strict mode, used for evaluation, the run stops instead.

## Consequences

- The default needs no model, gives the same result every time and can be tested.
- Gate 5 gives 60 of 60, but the expected lanes come from a helper in the gate itself, not from a
  person. The route labels in `golden/routes_v0.yaml` are drafts. They are checked with
  their question set ([ADR-0032](ADR-0032-three-checks-no-manual-verification.md)).
- `with_model_router` has not been measured yet.
