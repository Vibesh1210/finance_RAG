"""A database that exists for one run: built from the migrations and seeds, dropped at the end.
Used by the tests (conftest.py) and by the R1 gate's checks that need no loaded data.

Its name holds the process ID, so several runs can go on at the same time."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from us_rag.db import database_url
from us_rag.store.migrate import migrate
from us_rag.store.seed import seed_fiscal_calendars, seed_security_master

_SETUP_LOCK = 7_037_001  # migrations touch roles, which all databases share: one at a time


@contextmanager
def throwaway_database(prefix: str) -> Iterator[str]:
    """Yields the address of the new database."""
    base, name = database_url(), f"{prefix}_{os.getpid()}"
    url = base.rsplit("/", 1)[0] + f"/{name}"
    try:
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute("SELECT pg_advisory_lock(%s)", (_SETUP_LOCK,))
            admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
            admin.execute(f"CREATE DATABASE {name}")
            migrate(url)
            seed_security_master(url)
            seed_fiscal_calendars(url)
        yield url
    finally:
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
