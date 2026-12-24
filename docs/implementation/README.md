# Implementation documents: now, next, later

| File | What it tells you |
|---|---|
| [status.md](status.md) | Where the project is today: what is built, what is loaded, scores, open items |
| [roadmap.md](roadmap.md) | What comes next, in what order, and when a step counts as done |
| [m0_signoff_checklist.md](m0_signoff_checklist.md) | **Yours to do:** 159 checks of the answer key against the real filings. Your ticks in this file are the record |
| [future_scope.md](future_scope.md) | Ideas that are not planned: what, why not now, and what would bring each back |
| [current/](current/) | The plan being worked from: [EV1, the evaluation experiments](current/EV1_evaluation_experiments.md). Approved on 24 December 2026; nothing of it is built yet. The other approved plan, [UI1, the showcase site](../../frontend/docs/showcase_site_plan.md), lives with the frontend |
| [completed/](completed/) | Finished steps worth keeping: [R1 build plan](completed/R1_build_plan.md) (text lane, agent, API, evaluation) and [I1](completed/I1_ingestion_quality.md) (section boundaries in the filings) |
| [archive/](archive/) | The original design and plan, unchanged, because comments in the code cite them |

```text
future_scope.md ──► roadmap.md ──► current/ ──► completed/
   (ideas)          (decided)      (approved    (finished)
                                    or being
                                    built)
                                    now: EV1
```

`current/` holds the plan of a step that is approved or being built, and exists only while there is one. An idea
moves from `future_scope.md` to the roadmap by an ADR, a short record of one decision
([list](../production/adr/README.md)).
