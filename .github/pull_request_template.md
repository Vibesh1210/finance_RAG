## What and why

<!-- one or two sentences; link the plan in docs/plans/, if the step has one -->

## Definition of done (CLAUDE.md)

- [ ] CI green: lint · unit · integration · secrets
- [ ] Gates still green locally that CI can't run yet: `make gate PHASE=2..5` (a gate that waits for a check record says which one: ADR-0032)
- [ ] LLD updated for every component touched (`docs/lld/`)
- [ ] New decision or deviation → new ADR
- [ ] HLD updated if a part or a flow changed (`docs/hld.md`); `make docs-pdf` run if the HLD or an LLD page changed
- [ ] Step finished → its plan in `docs/plans/` is deleted, after its content moved into the HLD and LLD
- [ ] A new idea of the field → a learning note written (`docs/learning/`), with its good-practice points
- [ ] `docs/status.md` updated
