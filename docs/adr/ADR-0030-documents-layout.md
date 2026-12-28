# ADR-0030: A document needs a reader; one place for each fact; PDFs for people

| | |
|---|---|
| **Status** | Accepted. **Amended on 27 December 2026:** `docs/GPU/` added at the owner's request |
| **Date** | 2026-12-24 |
| **Type** | Process |

## Context

The repository had 64 Markdown files with about 13,000 lines, in three sections (ADR-0019, which this record
replaces). The same facts stood in several of them, so each change had to be made in many places, and documents
drifted apart. The owner works with AI coding agents and does not like to read Markdown files. In the owner's
words: "pdf for us and md files for agent", and there were many documents "which we are never going to read".

## Decision

**Three rules**

1. **A document needs a reader, or it goes.** Readers are the owner (through PDFs), an interviewer, an AI agent
   that builds or changes code, or a program (a gate, a test, the PDF build). A gate is a script that proves the
   system keeps its promises.
2. **Each fact lives in one place.** Other documents link to it and do not copy it.
3. **Plans are temporary.** A plan exists only between "decided" and "built". When the step is built, the
   plan's content moves into the high-level design (HLD) and the low-level design (LLD), and the plan is deleted.

**Markdown is the single source,** for agents and for the PDF build. People read the PDFs. A PDF is never edited;
`make docs-pdf` builds it again. A document written for the owner is also built as a PDF: the HLD, the LLD, the
decision records, the status, the runbook, the plan of the evaluation experiments, the plan of the website, and each
learning note.

**The layout**

| Place | Holds | Reader |
|---|---|---|
| `README.md` | The front page, with a table that says where to look | Visitors |
| `CLAUDE.md` | Rules and commands | Agents |
| `docs/hld.md`, `docs/hld.pdf` | The system as built, the summary of results (section 12.5), the lasting limits (section 22) and all future scope (section 21) | Owner, interviewer, agents |
| `docs/lld/`, `docs/lld.pdf` | One page per component | Agents, interviewer |
| `docs/adr/` | One page per decision | Agents, owner |
| `docs/runbook.md` | How to run and repair the system | Owner, agents |
| `docs/GPU/` | The steps on the GPU machine: start the models, check them, report. Added on 27 December 2026. It is a page of its own because its reader is an agent on another machine, which needs one self-contained page; the runbook keeps the laptop's side and links to it | An agent on the GPU machine, owner |
| `docs/status.md` | Where the project stands, the order of the steps, open defects, what waits for the owner | Owner, agents |
| `docs/plans/` | Work that is decided and not built. Plans for the user interface are in `frontend/docs/` (ADR-0022) | Agents, owner |
| `docs/experiments.md` | One card for each experiment: prediction, result, lesson. Added on 28 December 2026 | Owner |
| `docs/learning/` | What the owner has understood: general knowledge without project facts (ADR-0006) | Owner |
| `docs/archive/` | The original designs, kept because comments in the code cite them | Agents |
| `docs/readme/` | The pictures of `README.md`, light and dark, drawn by a script. Added on 27 December 2026 | Visitors |
| `docs/tools/` | The scripts that build the PDFs and the pictures of the README | The build |
| `evaluation_results/report.md` | The full results, written by a program | Owner, agents |

**What became of the earlier documents** (on 24 December 2026)

| Earlier document, under `docs/` | Now |
|---|---|
| `production/01_overview.md` | Merged into the HLD, sections 3 to 5 |
| `production/03_evaluation_and_testing.md`, `production/lld/evaluation_harness.md` | One page, `lld/testing_and_evaluation.md`. The discussion of results is in section 12.5 of the HLD |
| `implementation/roadmap.md` | The order of steps is in `status.md`; what each step delivers is in its plan; the definition of done is in `CLAUDE.md` |
| `implementation/future_scope.md` | Section 21 of the HLD |
| `implementation/completed/R1_lld.md` | `archive/R1_lld.md` |
| `implementation/completed/R1_build_plan.md`, `I1_ingestion_quality.md` | Removed: plans of finished steps |
| Four pages in `learning_docs/`, the glossary among them | Removed: they described an older plan. Terms are in section 24 of the HLD |
| `START_HERE.md` and the README pages of the two old sections | Replaced by the table in the root `README.md` |

To read one as it was: `git show b3de050:docs/implementation/roadmap.md`. `b3de050` also has the tag
`docs-before-restructure-2026-12-24`, which must be kept when the branch is squashed into `main`.

## Consequences

- If a design document and the code disagree, the code is right and the document is corrected. A change to the
  code changes the matching page in the same step.
- The section numbers 1 to 24 of the HLD do not change, because comments in the code cite them. The files in
  `docs/archive/` do not change for the same reason.
- After a change to a page that has a PDF, `make docs-pdf` has to be run, or the PDF is out of date.
- The plan of a finished step can only be read in git.
- Gate 0 checks that the main documents exist at these paths.
