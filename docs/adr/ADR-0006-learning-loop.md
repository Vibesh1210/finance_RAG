# ADR-0006: Working mode: "I build, you consolidate"

| | |
|---|---|
| **Status** | Accepted. **Amended by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):** notes do not wait for a review |
| **Date** | 2026-07-12 (rewritten 2026-12-24) |
| **Type** | Process |

## Context

The project has two equal goals: a working system, and an owner who understands it. Watching code
being generated taught the owner nothing.

## Decision

- The AI builds. The owner learns the system itself from the [high-level design](../hld.md), read as a PDF.
- **Learning notes** in [`docs/learning/`](../learning/README.md) explain ideas of the field, such as how a
  search is scored, in the owner's words. They hold no figures or facts of this project, and link to the
  design or the results for those (ADR-0030).
- They do not wait for a review. The owner reads them when they like, and asks (ADR-0032; at first, each was
  reviewed with the owner before the next).
- Each has one picture to remember and check-yourself questions with hidden answers. A small exercise is
  optional.
- A lesson from one experiment goes on that experiment's card (ADR-0028), not into a note.
- Every term is explained, in the text or in the [glossary](../hld.md#24-glossary).

## Consequences

- The first note is [how a RAG system is evaluated](../learning/how_a_rag_system_is_evaluated.md). The earlier learning documents described an older plan and were removed
  (ADR-0030).
- The owner reads PDFs, so a note is also built as a PDF.
