"""One process at a time may hold a real model in memory.

The laptop has 8 GB. bge-m3 and the reranker each need about 2 GB, so two processes that
load a model at the same moment push the machine into swap and both crawl. Every in-process
model takes this lock just before it loads its weights and keeps it until the process ends.
A second process waits its turn, and gives a clear error if the wait is too long.

Settings (environment): MODEL_LOCK=off switches it off (a model server has its own memory);
MODEL_LOCK_WAIT_SECONDS is how long to wait, 1800 by default.
"""

from __future__ import annotations

import os
import time

from us_rag.env import repo_root
from us_rag.models.base import ModelUnavailable

_held = None  # the open lock file; closing it (process end) releases the lock


def hold_model_lock(model: str) -> None:
    """Block until this process owns the lock. Safe to call again: it is taken once."""
    global _held
    if _held is not None or os.environ.get("MODEL_LOCK", "on").lower() == "off":
        return
    import fcntl  # not on Windows; imported here so the module still loads there

    wait = float(os.environ.get("MODEL_LOCK_WAIT_SECONDS", "1800"))
    folder = repo_root() / "backups"  # git-ignored
    folder.mkdir(exist_ok=True)
    handle = open(folder / ".model.lock", "a+")
    deadline = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if time.monotonic() >= deadline:
                handle.close()
                raise ModelUnavailable(
                    model, "in-process",
                    f"another process has held a model in memory for over {wait:.0f} seconds; "
                    "wait for it to finish, or stop it") from None
            time.sleep(2)
    _held = handle
