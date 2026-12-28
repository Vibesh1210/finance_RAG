"""Minimal .env loader — avoids a python-dotenv dependency at Phase 0."""

from __future__ import annotations

import os
from pathlib import Path

# read in this order; the first file to set a name wins, and the real environment beats both
ENV_FILES = (".env.dev", ".env")


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_env(path: Path | None = None) -> None:
    """Load KEY=VALUE lines into os.environ; existing env vars win.

    With no `path`, reads `.env.dev` (R1 settings) and then `.env` (keys). A blank value
    counts as "not set", so an empty line in .env.dev cannot hide a real value in .env."""
    files = [path] if path else [repo_root() / name for name in ENV_FILES]
    for env_file in files:
        if env_file.exists():
            _load_file(env_file)


def _load_file(env_file: Path) -> None:
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)
