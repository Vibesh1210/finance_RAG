# ADR-0021: Branches, pull requests and four automatic checks

| | |
|---|---|
| **Status** | Accepted (step order changed by ADR-0025) |
| **Date** | 2026-09-27 (rewritten 2026-12-24) |
| **Type** | Process |

## Context

Every change went straight to `main`, and the checks on GitHub could never pass, because they ran on an
empty database. A check that is always red teaches everyone to ignore it.

## Decision

- **Branches.** `main` always works. Work happens on a short-lived branch named `<step>/<topic>` and
  reaches `main` by pull request, squashed into one commit.
- **CI** (automatic checks on GitHub, `.github/workflows/ci.yml`) has four independent jobs:

  | Job | Runs |
  |---|---|
  | `lint` | `ruff`, which reads the code for mistakes |
  | `unit` | The tests that need no database |
  | `integration` | A PostgreSQL service, the database tests, gates 0 and 1, and the part of gate R1 that needs no loaded data |
  | `secrets` | `gitleaks`, which looks for keys and passwords: in new commits, and every week in the whole history |

- A test that uses the database is recognised by its fixture (`db_url`) and labelled automatically.
- CI installs exactly the versions in `uv.lock` and never calls outside data services.

Two further steps were planned:

- **E2:** the evaluation gates in CI, on a frozen copy of the database and vectors computed beforehand for the
  test questions, so that gates 3 to 5 run on every pull request. Now a part of step EV1 (ADR-0028).
- **E3:** a container image, built and published for each version tag. It has no place in the order yet.

## Consequences

- Gates 2 to 5 run on the laptop, before each merge, until E2. The pull-request template reminds the author.
- GitHub enforces the protection of `main` only for a public repository or a paid plan. Until the rule
  is switched on, "red cannot merge" is a habit.
- Hosting, Kubernetes and infrastructure as code were left out of scope. The cloud step must revisit
  that in its own ADR. The static showcase site, which holds recorded answers only, may be hosted (ADR-0029).
- False alarms of the secret scan are listed one by one in `.gitleaksignore`.
