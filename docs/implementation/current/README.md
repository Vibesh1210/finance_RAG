# Current — plans for the current step

The current step is **R1**: the text lane as six switchable stages, an agent lane, an API and an
evaluation harness. It is built; [status.md](../status.md) lists what is open. A plan holds the goal,
the design choices, the task list, and the gate (a script that proves the step works) it must pass. Written before building starts; moved to
`../completed/` when the step's definition of done is met (see `../roadmap.md`).

| Document | State |
|---|---|
| [R1 target design](R1_target_hld.md) ([PDF](R1_target_hld.pdf)) | The approved high-level design, kept as a record |
| [R1 low-level design](R1_lld.md) | Names, shapes and rules; corrected to match the code. Section 17 lists the differences |
| [R1 build plan](R1_build_plan.md) | Who built what, and how it was checked |
| [E1 engineering foundation](E1_engineering_foundation.md) | Engineering workflow and CI implementation plan |
| [Showcase 2 interview UI v1](../../../frontend/docs/interview_ui_v1.md) | Reduced proposal after review: three pages and a curated J&J comparison; extended design deferred |

The earlier steps L1 to L4 are part of R1, so they get no plans of their own. The system as it runs
today is described in [`docs/production/`](../../production/README.md). A proposal listed here does not
change the implementation order or mark a capability as built.
