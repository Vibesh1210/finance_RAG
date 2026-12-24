# ADR-0013: Questions about segments are answered from filing text

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-08-04 (rewritten 2026-12-24) |
| **Type** | Scope |

## Context

A segment is a part of a company that is reported separately, such as NVIDIA's Data Center business.
The SEC's feed of tagged numbers (`companyfacts`) holds company totals only. Segment figures would
need a new and error-prone step that reads the tags inside each filing.

## Decision

- Segment figures are not loaded. The function `segment_value` exists and declines with
  `no_segment_data`. Gate 4 checks that it declines cleanly.
- The router sends a question about a segment or product to the text lane, which searches the filings.
- A question about what was known from a press release on a certain date also goes to the text lane.

## Consequences

- A segment question gets passages, or a written answer based on them, not a figure from the database.
- The agent (an LLM that plans several steps) may not use its number tools for such a question,
  because they hold company totals.
- Exact segment figures are listed in
  [section 21 of the HLD](../hld.md#21-future-scope), future scope.
