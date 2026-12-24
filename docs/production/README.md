# Production docs — the system as it is built

The engineering reference for the US Equity Financial RAG. These docs describe the
**code as it runs today**, not the original plan. Where the build differs from the
original design, the difference is written down here. An ADR is a short record of one
decision; an HLD is the high-level design (the parts), an LLD a low-level design (one part
in detail).

If a doc here disagrees with the code, the code wins and the doc is a bug — fix the doc
in the same change.

## Which doc answers which question

| Question | Doc |
|---|---|
| What problem does this solve, for whom, and what counts as success? | [01_overview.md](01_overview.md) |
| What are the parts and how does a question flow through them? | [02_hld.md](02_hld.md) |
| How are the detailed pages organised, and what do labels like U8 mean? | [lld/README.md](lld/README.md) |
| What exactly is in each table, and how does "as of a date" work? | [lld/data_model.md](lld/data_model.md) |
| How does data get from the SEC into the database? | [lld/ingestion.md](lld/ingestion.md) |
| How is an exact number looked up or derived? | [lld/numbers_engine.md](lld/numbers_engine.md) |
| How is filing text searched? | [lld/retrieval.md](lld/retrieval.md) |
| How are embedder, reranker and LLM reached, and what if one is down? | [lld/model_gateway.md](lld/model_gateway.md) |
| How is a question routed, answered, checked or refused? | [lld/answering.md](lld/answering.md) |
| How does the agent plan several steps, and what may it not do? | [lld/agent_lane.md](lld/agent_lane.md) |
| How are relationships between companies answered? | [lld/graph_example.md](lld/graph_example.md) |
| How do other programs use the system? | [lld/api_and_mcp.md](lld/api_and_mcp.md) |
| How do I switch techniques, and see what happened to a question? | [lld/configurations_and_tracing.md](lld/configurations_and_tracing.md) |
| How are configurations measured and compared? | [lld/evaluation_harness.md](lld/evaluation_harness.md) |
| How do we know it works (test questions, scores, gates, CI)? | [03_evaluation_and_testing.md](03_evaluation_and_testing.md) |
| How do I set it up, load data, run checks, fix known problems? | [04_runbook.md](04_runbook.md) |
| Why is something the way it is? | [adr/README.md](adr/README.md) |

## Reading paths

- **New to the project:** 01 → 02 → the [LLD opening page](lld/README.md) → the page for whatever you're touching.
- **On paper:** `make docs-pdf` builds two PDFs beside this file: `02_hld.pdf` (the high-level design) and `lld.pdf`
  (all LLD pages, one chapter each). They are copies; the Markdown pages are the source.
- **Changing code:** the LLD for that component → the ADRs it links → 03 (which gates
  cover it).
- **Running it:** 04.

## Related sections

- `docs/learning_docs/`: the same system explained in plain words, for learning.
- `docs/implementation/` — status, the roadmap (what comes next), ideas for later, finished step
  plans, and the archived original design (`archive/design_us.md`), whose `§` section numbers are
  cited throughout the code.

## Conventions

- Diagrams are plain text so they read the same in a terminal, an editor and GitHub.
- "U1–U13" are the original pinned decisions from the archived execution plan
  (`docs/implementation/archive/execution_plan_us.md`, Part 0.2); "design §N" refers to a section
  of the archived design. Later decisions are ADRs. The [LLD opening page](lld/README.md) explains all labels.
- Numbers quoted here (41,175 facts, 7,037 chunks, …) are from the current load, read on
  24 December 2026.
