# ADR-0006: Working mode: "I build, you consolidate"

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-07-12 (rewritten 2026-12-24) |
| **Type** | Process |

## Context

The project has two equal goals: a working system, and an owner who understands it. Watching code
being generated taught the owner nothing.

## Decision

- The AI builds. The owner learns from plain-language documents in `docs/learning_docs/`, one for each
  part of the system.
- They are written one at a time, and each is reviewed with the owner before the next.
- Each has the same shape: the problem with a real example, one flow diagram to remember, a walk
  through the flow, the rules, and questions with hidden answers. A small exercise is optional.
- Every term is explained, in the text or in the glossary.
- For R1, the step that rebuilt the text lane and added the agent, the documents are written after the
  build (ADR-0025).

## Consequences

- A learning document is part of the definition of done in
  [`roadmap.md`](../../implementation/roadmap.md#definition-of-done--every-step).
- The documents for the parts that R1 built do not exist yet.
