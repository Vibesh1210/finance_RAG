# Frontend

A static website that explains the system with stepped pictures, for recruiters and for the owner's own learning.
The step is called **UI1** (user interface, step 1). It is meant for GitHub Pages under `/finance_RAG/`.
**It is not published yet.**

## What is built, and what is not

| Built | Not built yet |
|---|---|
| Design system, light and dark | |
| Home page, with a replay of one recorded question | The first publication: the job is written and runs once the site is on `main` |
| The system map: all panels, four views, "break something" | The charts of step EV1, listed on Results as "not measured yet" |
| All nine flows in `/flows/`: ingestion, chunking, router, numbers, text, checking, as-of, agent, graph | |
| Results, the measuring dashboard, `/results/`, with a tenth player, "one evaluation run" | |
| The Ask page, `/ask/`: all recorded questions, each with its own address, and live mode on the laptop | |
| Decisions, Glossary, About, Future | |
| Practice, `/practice/`: redraw a picture, next step, check yourself, pitch rehearsal, memory wall | |
| Checks: `npm run verify`, also run by the GitHub job [`site.yml`](../.github/workflows/site.yml) for each pull request | |

**The site is built from the real export** (`src/data/` and `public/recordings/`), which the backend writes. Never edit
those two folders. `src/fixtures/` holds older test data; [`site.config.ts`](site.config.ts) can switch to it, and the
footer then says so.

## Use it

You need Node 24 and Google Chrome, which runs the checks. Run everything from this folder.

```bash
npm install         # about 260 MB
npm run dev         # http://127.0.0.1:4321/finance_RAG/
npm run live        # the same, and the Ask page asks the running system
npm run build       # writes dist/ and stops if a data file or a scene is wrong
npm run preview     # serves dist/
npm run check       # types
npm run verify      # builds, then runs all browser checks, one at a time
npm run numbers     # after a build: every digit on the pages must come from the data
npm run shots       # pictures of the pages, into artifacts/shots
```

`npm run verify` checks data shapes, links with the base path, that every number comes from the data, private data,
weight, four screen widths in light and dark, labels, lines and overlaps on every step, that a phone shows picture, words
and controls together in every flow, accessibility, keyboard use, reduced motion, and the pages without JavaScript.

The checks use port 4322, and for live mode the ports 100 and 200 above it. Set `SITE_PORT` to run them in two copies of the
repository at the same time, and `SHOTS_DIR` to save the pictures elsewhere.

## Live mode

`npm run live` starts the development server with a question form on the Ask page. It passes questions on to the API at
`RAG_API_URL` (default `http://127.0.0.1:8000`). Start the API first, with `make serve` in the folder above. If it does not run, the
page says so and shows the recorded answers. The public build holds no live code.

## Documents

- [showcase_site_plan.md](docs/showcase_site_plan.md): the plan. The decision: [ADR-0029](../docs/adr/ADR-0029-showcase-site.md).
  The place in the order: [status](../docs/status.md#the-steps).
- [design_notes.md](docs/design_notes.md): choices beyond the plan, and how to add a flow or a page.

The site only shows results. Calculations, database access, model calls and keys stay in
[`backend/`](../backend/README.md), which also writes the data files. An older, unfinished site is parked on the
branch `px1/sources-preview`.
