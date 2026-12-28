# ADR-0008: Model calls must cost nothing; Gemini's free tier where a hosted LLM is needed

| | |
|---|---|
| **Status** | Accepted (the writing model was changed by ADR-0025, the judge by ADR-0031). **Amended by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):** who checks press-release figures |
| **Date** | 2026-07-19 (rewritten 2026-12-24) |
| **Type** | Architecture |

## Context

The first design used a paid LLM (large language model). The owner asked for zero cost.

## Decision

- **Gemini's free tier** is used where a hosted LLM is needed: to read figures out of press releases
  (`ingest/headline.py`). It was also meant to grade written answers. That part is replaced: a Claude Code agent
  grades them ([ADR-0031](ADR-0031-claude-code-as-judge-and-question-writer.md)).
- **Written answers** are planned to come from Gemma on the owner's own server (ADR-0025). Gemini can
  be chosen for them with `LLM_PROVIDER=gemini`.
- **No LLM is the default.** A Gemini key alone never switches one on.
- The default model is `gemini-2.5-flash-lite`, because the free tier allowed only 20 requests a day
  for `gemini-2.5-flash` when this was decided.

## Consequences

- With `LLM_PROVIDER=gemini`, filing text goes to Google. The filings are public, so this is
  acceptable.
- The free quota is small. On 24 December 2026 it was used up after about 21 calls. Jobs that call
  Gemini take a limit on the number of calls or can be continued.
- Press-release figures do not depend on the model's quality: code rejects a figure without a clear
  scale, and a second agent checks every row against the release before it is stored (ADR-0032).
