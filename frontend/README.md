# Frontend

This folder is for a user interface. **None is built on this branch**: there is only a plan.

- [showcase_site_plan.md](docs/showcase_site_plan.md): a static website with animated flows of the system, the
  measured results as a dashboard, and recorded answers, for recruiters and for the owner's own learning. The
  step is called **UI1** (user interface, step 1). The owner approved the plan on 24 December 2026.
  Its place: [roadmap](../docs/implementation/roadmap.md#ui1-showcase-site). The decision:
  [ADR-0029](../docs/production/adr/ADR-0029-showcase-site.md).

An unfinished learning site is parked on the branch `px1/sources-preview`. Files that it left on this
laptop (`dist/`, `node_modules/`) are ignored by git.

When building starts, the code of the interface goes here, also if it is written in Python. It only shows
results. Calculations, database access, model calls and keys stay in [`backend/`](../backend/README.md),
which offers a web API that an interface can use:
[api_and_mcp.md](../docs/production/lld/api_and_mcp.md).
