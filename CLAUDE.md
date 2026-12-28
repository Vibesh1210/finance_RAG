# US Equity Financial RAG

Start every session by reading README.md and docs/status.md. Keep status.md current
(ADR-0007): update it at every step change and whenever blockers or notable progress change.

Docs follow three rules (ADR-0030): a document needs a reader or it goes; each fact lives in
one place and other documents link to it; plans are temporary. The layout:
- docs/hld.md — the high-level design AS BUILT. It also holds the one hand-written summary of
  results (§12.5), future scope (§21), lasting limits (§22) and the glossary (§24). Never
  renumber its sections 1 to 24: comments in the code cite them.
- docs/lld/ — the low-level design: one page per component, testing and evaluation included.
- docs/adr/ — decision records (ADRs), one page per decision, with an index.
- docs/runbook.md — how to run and repair it.
- docs/GPU/ — the steps on the GPU machine: start the models, check them, report. A session that
  works on that machine follows docs/GPU/README.md and its rules.
- docs/status.md — where we are, the order of the steps, open defects, what waits for the owner.
- docs/plans/ — only work that is decided and not built yet.
- docs/experiments.md — one card for each evaluation experiment. The prediction is written and committed before the run.
- docs/learning/ — what the owner has understood (general knowledge, no project facts).
- docs/archive/ — the original designs, unchanged; comments in the code cite them.
- evaluation_results/report.md — written by a program; never edit it.

Markdown is the source, for agents and for the PDF build. The owner reads PDFs, so anything
written for the owner is also built as a PDF. Run `make docs-pdf` after changing the HLD, an
LLD page, an ADR, status.md, the runbook, the GPU page, the EV1 plan, the website plan or a learning note; it
builds the PDF of each (list: docs/runbook.md §10). Never edit a PDF.

Code is separated into backend/ (Python source, database definitions, tests, gates,
scripts) and frontend/ (UI documentation and future browser application). Frontend-specific
designs and plans live in frontend/docs/ (ADR-0022); shared docs retain the layout above.
Run make/uv commands from the repository root, which owns Python configuration and data.

Authority order: docs/status.md and docs/plans/ (WHAT is built next: status.md has the order,
a plan has the step's spec; the UI's plan is in frontend/docs/) > docs/hld.md and docs/lld/ (HOW
it is built now; if a doc disagrees with the code, the code wins and the doc gets fixed) >
docs/adr/ (WHY) > docs/archive/ (original intent; the "design §N", "execution plan Phase N" and
"R1_lld.md §N" comments in code point here). status.md is never an authority on design. This
project is self-contained; the sibling india_rag/ project is independent and never an authority
here.

Hard rules (violations fail gates):
- U8: fiscal periods are resolved from fiscal_calendars, never computed by formula.
- U11: facts are append-only, row-level bitemporal; supersession rows, never edits.
- No-LLM-arithmetic: every number in an answer comes from SQL/deterministic code.
- EDGAR client: never bypass the rate limiter; never remove the User-Agent.
- CI is fixtures-only: no external data-API calls in gates.

Git workflow (ADR-0021): work on a branch named `<step>/<topic>`; never commit to `main`
directly; merge by pull request with all four CI checks green (lint, unit, integration,
secrets). Run `make check` before pushing.

Protocol for a step: write its plan in docs/plans/<step>.md; implement to its gate
(backend/gates/<step>.py, wired into `make gate`); all earlier gates stay green; any deviation
or choice is a new ADR in docs/adr/; update the LLD of every component touched in the same
change. When the step is built, move the plan's content into the HLD and LLD, then delete the
plan (git keeps it).

No step waits for the owner to verify, grade, countersign or approve something by hand (the
owner's decision of 25 December 2026; the project has to move fast). Where an older document
marks a task "[HUMAN]" or says "the owner confirms", replace the manual check with a check by
code and a check by a second agent that did not do the work, and say in the document who
checked what. An answer key counts as confirmed after three checks: code finds its quote word
for word in the filing, a second agent checks it against the filing, and the owner spot-checks
a random sample of about 25 keys of the set. Only what an agent cannot do stays with the owner:
keys and accounts, the GPU server, pushing, settings on GitHub, and that spot check.

Definition of done, every step:
1. Its own gate passes, wired into `make gate`, and every earlier gate still passes.
2. The LLD page of every component touched is updated (new component → new page), and the HLD
   if a part or a flow changed; `make docs-pdf` has been run.
3. Any deviation or choice is an ADR.
4. The plan is deleted, after its content has moved into the HLD and LLD.
5. docs/status.md is updated, and HLD §12.5 if results changed.
6. If the step taught an idea of the field worth keeping, a learning note is written.

Learning loop (ADR-0006 — the user is learning this domain; an equal goal):
- A learning note in docs/learning/ explains one idea of the field in the owner's words, with
  one picture to remember and check-yourself questions with hidden answers. A tiny exercise is
  optional.
- A note holds no figures or facts of this project; it links to the HLD or the results for
  those. A lesson from one experiment goes on that experiment's card instead (template in
  docs/plans/EV1_evaluation_experiments.md).
- Notes are built as a PDF. They do not wait for a review; the owner reads them when they like.
- Good-practice points: every document the owner reads also teaches. Wherever a design choice,
  an experiment or a result embodies a practice of the field, the HLD, a plan, an experiment card
  or a learning note says so beside it in a marked box (`> **Good practice.** …`), in two or three
  plain sentences: what the practice is, what goes wrong without it, and how to say it in an
  interview. Example: answer keys store a quote, never a chunk ID, because chunk IDs change with
  the chunk size, so one question set stays valid for every chunk size.
- The evaluation is performed by Claude Code, from writing the question sets to running the
  experiments and writing up the results (ADR-0031); the owner monitors and learns. So each
  experiment is written up so that it can be followed and learned from: what was asked, how it
  was measured, what came out, and what it teaches.
- Teach with flows: plain-text diagrams the user could redraw from memory.
- Plain language, zero unexplained jargon (glossary: docs/hld.md §24). Explain the project's
  own labels (M0, R1, EV1, "gate", "[HUMAN]", ADR) the first time they appear. Answer any
  "what does X mean" question at any depth.
