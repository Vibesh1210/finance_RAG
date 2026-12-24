# Frontend

A static website that explains the system with stepped pictures, for recruiters and for the owner's own learning.
The step is called **UI1** (user interface, step 1). It is meant for GitHub Pages under `/finance_RAG/`.
**It is not published yet.**

## What is built, and what is not

| Built | Not built yet |
|---|---|
| Design system, light and dark | Final texts of the home page, and its replay of a question |
| The system map, with panels that open | Most panel contents (only the router and the numbers lane are filled), the view switch, "break something" |
| The player for flows | Eight of the nine flows |
| The numbers flow, `/flows/numbers/` | Results, Ask, Decisions, Future, Practice, Glossary, About |
| Checks: `npm run verify` | The GitHub job that builds and publishes |

**The site is built from test data now** (`src/fixtures/`), and its footer says so. To use the real export, change the
two folder settings in [`site.config.ts`](site.config.ts).

## Use it

You need Node 24 and Google Chrome, which runs the checks. Run everything from this folder.

```bash
npm install         # about 260 MB
npm run dev         # http://127.0.0.1:4321/finance_RAG/
npm run build       # writes dist/ and stops if a data file or a scene is wrong
npm run preview     # serves dist/
npm run check       # types
npm run verify      # builds, then runs all browser checks, one at a time
npm run shots       # pictures of the pages, into artifacts/shots
```

`npm run verify` checks data shapes, links with the base path, typed figures, private data, weight, four screen widths
in light and dark, labels and overlaps on every step, accessibility, keyboard use, reduced motion, and the pages
without JavaScript.

## Documents

- [showcase_site_plan.md](docs/showcase_site_plan.md): the plan. The decision: [ADR-0029](../docs/adr/ADR-0029-showcase-site.md).
  The place in the order: [status](../docs/status.md#the-steps).
- [design_notes.md](docs/design_notes.md): choices beyond the plan, and how to add a flow or a page.

The site only shows results. Calculations, database access, model calls and keys stay in
[`backend/`](../backend/README.md), which also writes the data files. An older, unfinished site is parked on the
branch `px1/sources-preview`.
