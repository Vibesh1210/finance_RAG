# ADR-0002: Use the `pgvector/pgvector:pg16` image for PostgreSQL

| | |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-07-10 |
| **Type** | Architecture |

## Context

The system keeps numbers, text and vectors in one PostgreSQL 16 database. Searching by meaning needs
the extension `pgvector`, which the standard `postgres:16` image does not contain.

## Decision

Use the official `pgvector/pgvector:pg16` image, which is PostgreSQL 16 with the extension compiled
in, instead of building our own. `backend/db/init/01_extensions.sql` switches the extension on when
the database is first created. CI (the automatic checks on GitHub) switches it on with one `psql`
command, because its database service cannot read files from the repository.

## Consequences

- There is no custom database image to maintain.
- The local database and the one in CI are the same image; only the way the extension is switched on
  differs.
- The tag `pg16` does not fix the version of pgvector. A new pull of the image can bring a newer one.
