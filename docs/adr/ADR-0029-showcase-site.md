# ADR-0029: UI1: the showcase is a static website with recorded answers

| | |
|---|---|
| **Status** | Accepted; being built on the branch `ui1/showcase-site`. **Amended by [ADR-0032](ADR-0032-three-checks-no-manual-verification.md):** decision 6 and the open points |
| **Date** | 2026-12-24 |
| **Type** | Architecture and scope |

## Context

The project had one proposal for a user interface: `interview_ui_v1.md`, a small local page built with
Streamlit (a Python tool for simple pages). It left out animations, a separate JavaScript application,
replaying old questions, and hosting.

The owner now wants something else: a professional site for recruiters that also serves the owner's own
learning, with the block diagram, animated flows of loading and searching, and a section on the future. The
old proposal cannot give that. It needs a running system behind it and is weak at animation.

## Decision

The site is one step, called **UI1** (user interface, step 1). The full plan is
[showcase_site_plan.md](../../frontend/docs/showcase_site_plan.md).

| # | Decision | Reason |
|---|---|---|
| 1 | A **static site**: plain pages built once with Astro, with small interactive parts for the animations | It works with nothing running behind it, so a recruiter's link never breaks. The tools are already on the laptop |
| 2 | The public site replays **recorded answers**: real ones, saved as files with date and code version | The API has no login, and a public page cannot reach it |
| 3 | Live questions work only on the owner's laptop | The same reason |
| 4 | One map of the system keeps its place on every page; nine stepped flows follow real examples | It is learned by position |
| 5 | The Results page is the dashboard of the measuring step EV1 (ADR-0028) | One place for all results |
| 6 | *Dropped by ADR-0032:* building was to stop after the first flow until the owner approved the look. Now the owner sees it as it grows and can ask for a change at any time | The project does not wait for approvals |

**It replaces `frontend/docs/interview_ui_v1.md`,** including what that proposal ruled out: "a separate
JavaScript application" and "replaying old questions, animations, a presentation mode". The file is removed.
To read it:

```bash
git show 5f09a42:frontend/docs/interview_ui_v1.md
```

`5f09a42` is a commit on the branch `r1/target-design`. It must stay reachable (by the branch or a tag) when
that branch is squashed into `main`.

**Other records it touches**

| ADR | Effect |
|---|---|
| ADR-0021 | It left hosting out of scope. A static site on a free host is now in scope. Hosting the system itself still needs the cloud step's own ADR |
| ADR-0022 | Unchanged. The site lives in `frontend/` and only shows results. The code that exports data from the database belongs in `backend/` |
| ADR-0025 | It left the demo page without a place in the order. UI1 now has one |
| ADR-0030 | Unchanged by it. Plans for the user interface stay in `frontend/docs/` |

**Decided by the owner on 24 December 2026:** the site is hosted on GitHub Pages (the repository is public), so
that people can walk through the build, the metrics and the evaluations without running anything. Scores are
therefore shown in public, each with the label "provisional" and its number of questions until the answer keys
have passed the three checks of ADR-0032.

**Settled by ADR-0032 on 25 December 2026:** the smaller points in
[section 8 of the plan](../../frontend/docs/showcase_site_plan.md#8-decisions) follow their recommendations. Only the
owner can push the branch.

## Consequences

- Nothing can be published before the branch is pushed.
- The site can fall behind the system. The plan answers this with values exported from the data, a code version
  on every recording, and checks that stop the build.
- A second language, TypeScript, joins the project, and its checks need a CI job of their own.
- A question typed on the public site gets a recorded answer or an honest "not recorded", never a new one.
- A two-minute video is no longer part of the step. It can be made from the finished site.
