# ADR-0011: The embedder's default settings fit an 8 GB laptop

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-07-31 (rewritten 2026-12-24) |
| **Type** | Operations |

## Context

The embedder is the model that turns text into vectors, here `bge-m3`. The first full run crashed
after about 320 chunks (pieces of filing text): it used the Mac's graphics chip, which shares the 8 GB
of memory with the display.

## Decision

When the embedder runs inside our own process, the defaults are:

| Setting | Default | Reason |
|---|---|---|
| `US_RAG_EMBED_DEVICE` | `cpu` | Slower, but does not run out of memory |
| `US_RAG_EMBED_BATCH` | 8 | Small batches need less memory |
| `US_RAG_EMBED_MAXLEN` | 2,048 tokens | The longest chunk was 1,634 tokens, so none is cut. A limit of 1,024 would have cut 503 |

Questions and filings use the same settings, so their vectors can be compared.

## Consequences

- Building an index on `cpu` takes hours. `US_RAG_EMBED_DEVICE=mps` (the graphics chip) is faster and
  gave the same vectors when measured in R1. If it runs out of memory, go back to `cpu`.
- Only one process at a time may hold a real model; see section 9 of the
  [runbook](../04_runbook.md).
