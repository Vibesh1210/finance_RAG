# Architecture decision records

An ADR (architecture decision record) is a short note about one decision: the situation, what was
decided, and what follows from it. This folder holds only decisions that still govern the project.

**Types:** Architecture (how the system is built) · Data (rules about the source data) · Scope (what is
and is not built) · Process (how we work) · Operations (running it).

## In force

| ADR | Decision | Type |
|---|---|---|
| [ADR-0002](ADR-0002-pgvector-docker-image.md) | Use the `pgvector/pgvector:pg16` image for PostgreSQL | Architecture |
| [ADR-0003](ADR-0003-universe-json-derived.md) | `universe.json` is generated, never edited by hand | Architecture |
| [ADR-0004](ADR-0004-xom-cik-override.md) | ExxonMobil is pinned to its earlier SEC identity | Data |
| [ADR-0005](ADR-0005-append-only-write-once-supersession.md) | Facts are append-only, with one link that is written once | Architecture |
| [ADR-0006](ADR-0006-learning-loop.md) | Working mode: "I build, you consolidate" | Process |
| [ADR-0007](ADR-0007-status-file.md) | One status file says where the project stands | Process |
| [ADR-0008](ADR-0008-gemini-free-tier.md) | Model calls must cost nothing; Gemini's free tier where a hosted LLM is needed | Architecture |
| [ADR-0010](ADR-0010-quarter-duration-band.md) | A stored quarter may last 83 to 111 days | Data |
| [ADR-0011](ADR-0011-embedding-memory-bounded.md) | The embedder's default settings fit an 8 GB laptop | Operations |
| [ADR-0012](ADR-0012-phase3-before-phase2-green.md) | Building continues while the owner's checks are open; scores stay provisional | Process |
| [ADR-0013](ADR-0013-segment-sql-deferred.md) | Questions about segments are answered from filing text | Scope |
| [ADR-0014](ADR-0014-rule-based-router.md) | Rules choose the lane by default; a model can be switched on | Architecture |
| [ADR-0020](ADR-0020-corpus-selection-and-load-scope.md) | Which filings and facts are loaded, and how a fourth quarter gets its dates | Data |
| [ADR-0021](ADR-0021-engineering-track-and-ci.md) | Branches, pull requests and four automatic checks | Process |
| [ADR-0022](ADR-0022-backend-frontend-layout.md) | Separate `backend/` and `frontend/` folders | Architecture |
| [ADR-0023](ADR-0023-i1-section-boundaries-item8-deferred.md) | Every filing's section boundaries are checked; statement notes are left out | Data |
| [ADR-0025](ADR-0025-staged-text-lane-and-agent-lane.md) | R1: a text lane of switchable stages, an agent lane, and building before measuring | Architecture and scope |
| [ADR-0026](ADR-0026-quarterly-cash-flow-by-subtraction.md) | One quarter of a cash-flow figure is calculated from two filed totals | Data |
| [ADR-0027](ADR-0027-document-clean-up.md) | Documents of the old plan are removed; git keeps them | Process |
| [ADR-0028](ADR-0028-evaluation-experiments.md) | EV1: the evaluation experiments, each with a prediction, a card and a chart. Planned, not built | Process and scope |
| [ADR-0029](ADR-0029-showcase-site.md) | UI1: the showcase is a static website with recorded answers. Being built | Architecture and scope |
| [ADR-0030](ADR-0030-documents-layout.md) | A document needs a reader; one place for each fact; PDFs for people, Markdown as the source | Process |
| [ADR-0031](ADR-0031-claude-code-as-judge-and-question-writer.md) | A Claude Code agent grades the answers and writes the question sets | Architecture and process |
| [ADR-0032](ADR-0032-three-checks-no-manual-verification.md) | No step waits for a manual check: three checks for answer keys, planted mistakes for the judge | Process |
| [ADR-0033](ADR-0033-tuning-and-final-half.md) | Settings are chosen on one half of the generated questions and quoted from the other; a repeated sentence counts only within 30 days | Process |

## Removed

These recorded only the history of an earlier plan, or were wholly replaced. Their numbers are never
used again. To read one, list the old folder and then show the file:

```bash
git show 6f51cd5:docs/production/adr
git show 6f51cd5:docs/production/adr/ADR-0009-scope-m0-only.md
git show b3de050:docs/production/adr/ADR-0019-docs-three-sections.md
```

ADR-0019 was removed later than the others, so it is in `b3de050`. Both are commits on the branch
`r1/target-design`. They must stay reachable (by the branch or a tag) when that branch is squashed into `main`.

| ADR | Title | Why it was removed |
|---|---|---|
| ADR-0001 | US market build is standalone; india_rag is independent | No code depends on it; the rule itself stands in `CLAUDE.md` |
| ADR-0009 | Target scope pinned to M0 (phases 0-5) | Replaced by ADR-0015 long ago |
| ADR-0015 | Post-M0 scope is a learning-optimised selection | The plan was replaced by ADR-0025; what stays unbuilt is in [section 21 of the HLD](../hld.md#21-future-scope) |
| ADR-0016 | Chunking evaluation added as L2 | A step of the old plan; its answer keys and chunk sets are decision 11 of ADR-0025 |
| ADR-0017 | Answer grading added to L1; README and demo page added as showcase steps | Steps of the old plan; the rules for the judge are decision 13 of ADR-0025 |
| ADR-0018 | Doc set consolidated; START_HERE.md added | Replaced by ADR-0019, and that by ADR-0030 |
| ADR-0019 | Documents live in three sections | Replaced by ADR-0030: the sections held the same facts several times |
| ADR-0024 | Finish M0 and L1–L5 first; showcases and E2/E3 after L5 | An order of steps that ADR-0025 replaced |

## Writing a new ADR

Take the next free number, which is one above the highest in **both** lists. Use the headings Context,
Decision and Consequences, and add a row above. If the new decision changes an older one, correct the
older record in the same change. If it replaces it completely, remove the older record and move its row
to the second list.
