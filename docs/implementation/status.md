# Status — where the project is right now

State only; never an authority on design or plan. Updated at every step change and
whenever a blocker changes (ADR-0007). Last updated: **2026-12-24**.

## Now, in short

- **The current step is R1**: rebuild the text lane (the path that answers from the
  filings' text) as six switchable stages, and add an agent lane, where an LLM (large
  language model) plans and calls the other lanes as tools. You decided this on 2026-12-23.
  The reasons are in
  [ADR-0025](../production/adr/ADR-0025-staged-text-lane-and-agent-lane.md) (an ADR is a
  short record of one decision).
- **The design is approved** ([high-level design](current/R1_target_hld.md)), and **the
  build started on 2026-12-24**, by agents, on branch `r1/target-design`. The
  [low-level design](current/R1_lld.md) and the [build plan](current/R1_build_plan.md) are
  being written.
- **What runs today is still M0**, the first working version, plus the ingestion fixes
  (I1). It is described in `docs/production/`. Until a part of R1 is listed here as built,
  treat it as planned.
- **At the start of the build:** lint (the code-style check) clean; 107 unit tests and 37
  integration tests passing.
- **Next after R1:** the cloud step, from the night of 26 December 2026.

## The steps

| # | Step | What it is | Status |
|---|---|---|---|
| — | **M0** (phases 0–5) | The first working version: data, search, numbers, answering | ✅ built; gates 0, 1, 4, 5 green; 2 at 6/10, 3 at 4/5 (human items) |
| — | **E1** — branches, pull requests, four-job CI | Engineering foundation (ADR-0021) | ✅ merged (PR #1, #2); two leftovers parked by you (below) |
| — | **I1** — ingestion quality (section boundaries) | Fix JPM/DE/XOM section boundaries; audit every filing | ✅ merged into `main` (PR #3); ADR-0023: Item 8 notes deferred |
| 1 | **R1** — staged text lane and agent lane | Six text stages, agent lane, API, traces, results table. Includes the old B1 fixes and the content of L1 to L4 | 🔨 **now** — design approved, build started 2026-12-24 |
| 2 | **Cloud step** | Move the system to the cloud gradually | ⏳ from 26 December 2026; needs its own ADR (note below) |
| 3 | **Evaluation runs** | Fill the results table, one row per configuration | ⏳ continue after the build |
| — | **M0 sign-off** (yours, any time) | You check the answer key against the filings; Tiingo key; freeze baselines; tag `v0.1.0` | ⏳ 0 / 159 checklist items ticked; scores stay provisional until done |
| — | Showcase 1 (README), Showcase 2 (demo and video), E2 (evaluation gates in CI), E3 (releases) | Were due "after L5" (ADR-0024) | ⏸ no position in the new order yet; yours to decide |
| — | L5 — monitoring proof of concept | Alerts on new filings | ✖ dropped (ADR-0025); evaluation takes its place |

The earlier order (B1, then L1 to L5 one at a time) is superseded; the roadmap keeps it as
history.

Plan and specs: [roadmap.md](roadmap.md). What M0 contains: [completed/m0_phases_0-5.md](completed/m0_phases_0-5.md).

## What's loaded

389 filings (350 downloaded, 39 metadata-only baselines) · 41,175 facts · 405 restatement
links · 100 fiscal-calendar rows · 7,037 chunks, all embedded · prices: none ·
press-release (U13) rows: 63 staged (AAPL, CAT, COST), 0 loaded.

## Scores (provisional — answer key not yet human-checked; do not quote)

Quant exact-match 17/18 (the miss: CAT Q4 — derived exact value vs rounded press-release
gold) · refusals 10/10 · numbers cited 100% · look-ahead leaks 0 · router 60/60 ·
retrieval recall@10, on 26 questions: fused 0.6731 after I1 (0.7115 before it), dense 0.63,
sparse 0.15. No R1 configuration has been measured yet.

## Blockers and open items

**Yours (all in [m0_signoff_checklist.md](m0_signoff_checklist.md)):**
- 20 spot-check figures → `fixtures/spot_checks.json` (gate 2 check 2)
- Verify the staged U13 rows, then they're loaded (gate 2 check 7)
- Countersign the JNJ/Kenvue restatement (gate 2 check 9)
- Tiingo key in `.env` (gate 2 check 5)
- Review the metric registry; confirm the golden bank

**Yours, for R1 (HLD §22.2):**
- Which Gemma version and size (it also sets how much text the LLM can be given)
- Whether to add fiscal 2023 calendar rows, so growth over more years works
- Who writes the route labels (the correct lane for each test question), and how they are
  checked
- Later: grade about 20 answers by hand, before any judge score is quoted

**Known correctness bugs (found 2026-09-27; to be fixed inside R1, which absorbed B1):**
- **Margin rendered as dollars, uncited.** "What was Apple's gross margin for fiscal year
  2025?" routes to the numbers lane; `derived_margin` returns a ratio (0.469…), which
  `_as_reported` formats as `$0 million`, and the answer carries no citation (derived
  results have none). Confirmed by running `_as_reported(Decimal("0.4690516"), "ratio")`.
  Not caught by gate 5 (no golden question asks a margin through `answer()`).
- **Unsupported intent answered as a different question.** "Apple's revenue *growth* for
  FY2025" routes to the numbers lane and returns total revenue — `extract_metric_key`
  ignores "growth". Confirmed via `classify` + `extract_metric_key`.
- **To confirm with the database** (from `frontend/docs/interview_ui_design.md` §14):
  `metric_value`'s `exact or rows` fallback can return a year-to-date value under a quarter
  label; Q4 answers cite only the FY filing, not all four inputs; a comparison whose every
  leg abstains still returns status `answered`.

**Engineering housekeeping (mine):**
- 2026-10-23: 144 tests pass (107 unit, 37 integration); gate 2 check 4b passes; gates 2 and 3 red on human items only.
- **Not yet on `main`:** the I1 pull request (#3) is merged, but two later commits are only
  on the branch: `68cc0ea` (the ADR-0024 roadmap change) and `03558ef` (a `.gitignore`
  change). The R1 work sits on top of them, so they will reach `main` with it.
- **Cloud plan, ADR number:** `cloud_migration/RAG_AWS_Deployment_Plan.md` claims the number
  ADR-0024, which is already taken. It will need the next free number when the cloud step
  starts.
- CI: E1 merged (PR #1, #2); four jobs green on `main`. Parked by you: the `protect-main`
  ruleset + squash-only setting, and moving the E1 plan to `completed/`. Gates 2–5 were to
  join CI in E2, which has no position in the new order yet.
- U13 extraction covers only 3 of 10 companies (free-tier quota).

## Recent changes

- **2026-12-24** — R1 build started, by agents, on `r1/target-design`. You allowed the
  agents to make local commits without waiting. ADR-0025 written; roadmap and status
  brought in line with it.

- **2026-12-23** — You changed the approach (ADR-0025): design first, then agents build,
  then the cloud step, with evaluation continuing afterwards. R1 replaces the L1-to-L5
  order; monitoring is dropped.

- **2026-10-24** — Order changed (ADR-0024): M0 sign-off + B1, then L1–L5; README, demo,
  E2 and E3 after L5. Pull-request workflow kept. Project Explorer Phase 1 committed
  (unfinished, unreviewed) on its own branch `px1/sources-preview`; parked.

- **2026-10-23** — I1 finished: Item 8 (financial-statement notes) measured at ~2,500 more
  chunks (+35%); you chose not now — ADR-0023, future scope, revisit in L2. Ingestion LLD,
  HLD §8 and the roadmap updated; I1 plan moved to `completed/`. Project Explorer Phase 1
  (frontend) is half-built.

- **2026-09-28** — I1: caption-fallback section boundaries fixed (11 filings rebuilt: JPM MD&A
  now complete, DE/JPM runaway "Item 7A" gone, XOM contents list removed); new section audit
  (gate 2 check 4b) passes on all 80 filings. Provisional fused recall@10 0.7115 → 0.6731, all
  from F14, whose old hit came from mislabelled text — F14's answer key flagged for sign-off.

- **2026-09-28** — Project Explorer delivery split into five reviewable phases at the
  user's request. First preview: shared layout and one complete Sources lesson;
  review before expanding. Planning only; no application code changed.
- **2026-09-27** — [Project Explorer learning-website plan](../../frontend/docs/project_explorer_design.md)
  added for review: source-to-answer lessons, worked examples, HLD/LLDs, and a complete
  documentation/diagram library. Proposed as a static local site, separately from the
  live interview demo; no application code changed and backend roadmap unchanged.
- **2026-09-27** — UI review incorporated into a [reduced v1 proposal](../../frontend/docs/interview_ui_v1.md):
  three simple pages, a curated J&J comparison, and video backup. Extended design retained
  as reference; Streamlit preferred but framework choice remains open. Known numeric
  answer defects documented in the answering LLD; application code unchanged.
- **2026-09-26** — backend code, tests, database definitions, gates, and scripts moved
  under `backend/`; UI design moved to `frontend/docs/`. Root commands/configuration and
  shared datasets retained; path updates recorded in ADR-0022. No frontend implemented.
- **2026-09-26** — [Interview UI design proposal](../../frontend/docs/interview_ui_design.md)
  prepared for review: three core pages (Query & Evidence, Metrics & Evaluations,
  Architecture with HLD/LLD) plus Data Explorer and Time Travel. No UI implemented;
  stack and scope expansion remain proposed, and the roadmap order is unchanged.
- **2026-09-26** — docs restructured into `docs/production`, `docs/learning_docs`,
  `docs/implementation` (ADR-0019); `DECISIONS.md` became ADRs; the never-written corpus
  selection decision recorded as ADR-0020.
- 2026-09-17 — doc consolidation (ADR-0018); chunking eval and answer grading added to
  the roadmap (ADR-0016, ADR-0017).
- 2026-08-16 — M0 gate green (7/7).

Full build history: `git log`, and the archived execution plan.
