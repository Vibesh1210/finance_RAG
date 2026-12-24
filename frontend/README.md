# Frontend

This folder is for a user interface. **None is built on this branch**: there is only a design.

- [interview_ui_v1.md](docs/interview_ui_v1.md): a small local page that shows an answer with its
  evidence, the evaluation results and the architecture. It has no place in the
  [roadmap](../docs/implementation/roadmap.md) yet.

An unfinished learning site is parked on the branch `px1/sources-preview`. Files that it left on this
laptop (`dist/`, `node_modules/`) are ignored by git.

When building starts, the code of the interface goes here, also if it is written in Python. It only shows
results. Calculations, database access, model calls and keys stay in [`backend/`](../backend/README.md),
which offers a web API that an interface can use:
[api_and_mcp.md](../docs/production/lld/api_and_mcp.md).
