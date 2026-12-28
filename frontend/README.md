# Frontend

A static website that explains the system with stepped pictures, for recruiters and for the owner's own learning.
The step is called **UI1** (user interface, step 1). It is meant for GitHub Pages under `/finance_RAG/`.
**All pages are built. It is not published yet**; see "Publish it".

## What is built

| Page | What it shows |
|---|---|
| Home, `/` | One moving picture that plays three recorded questions, the size of the collection, the first measurements |
| Map, `/map/` | The whole system: a panel for each part, four views, "break something" |
| Flows, `/flows/` | Nine flows, step by step: ingestion, chunking, router, numbers, text, checking, as-of, agent, graph |
| Results, `/results/` | Every measurement with its number of questions, and a tenth player, "one evaluation run" |
| Ask, `/ask/` | All recorded questions, each with its own address. Live mode on the laptop |
| Decisions, Future | Why it is built this way, and what could come next |
| Practice, `/practice/` | Redraw a picture, next step, check yourself, pitch rehearsal, memory wall |
| Glossary, About | Every term, and what is real, what is recorded and who did what |

Results lists the charts of step EV1 (the evaluation experiments) as "not measured yet". Each needs its results and a small chart component (design notes, "The Results page").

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

## Publish it

1. Once, on GitHub: under Settings, Pages, choose "GitHub Actions" as the source.
2. Run `npm run check`, `npm run verify` and `npm run numbers`. Merge the branch into `main` with a pull request.
3. The job [`site.yml`](../.github/workflows/site.yml) runs the same checks for the pull request. After the merge it runs them
   again and publishes `dist/` at <https://vibesh1210.github.io/finance_RAG/>.

New data is published the same way: export it in the backend, commit `src/data/` and `public/recordings/`, and merge. The links
to documents point at `main`, so they work once the branch is merged.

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
