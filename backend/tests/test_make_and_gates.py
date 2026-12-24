"""The commands a person types: the gate order, and what `make` would run (shown, not run)."""

from __future__ import annotations

import os
import runpy
import shutil
import subprocess

import pytest

from us_rag.env import repo_root


def test_all_gates_run_in_order_with_r1_last():
    gates = runpy.run_path(str(repo_root() / "backend/gates/run_all.py"))["all_gates"]()
    assert [g.name for g in gates] == [*(f"phase_0{n}.py" for n in range(6)), "r1.py"]
    assert all(g.exists() for g in gates)


def _make(*arguments: str) -> str:
    # as from a fresh shell: `make gate PHASE=1` runs these tests, and hands its PHASE on
    env = {name: os.environ[name] for name in ("PATH", "HOME") if name in os.environ}
    done = subprocess.run(["make", "-n", *arguments], cwd=repo_root(), capture_output=True,
                          text=True, env=env)
    return done.stdout + done.stderr


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
@pytest.mark.parametrize("arguments, runs", [
    (["gate"], "backend/gates/phase_00.py"),
    (["gate", "PHASE=3"], "backend/gates/phase_03.py"),
    (["gate", "PHASE=r1"], "backend/gates/r1.py"),
    (["gate", "PHASE=R1"], "backend/gates/r1.py"),
    (["gate-r1"], "backend/gates/r1.py"),
    (["gates"], "backend/gates/run_all.py"),
    (["index", "SET=standard", "SPARSE=1"], "us_rag.ingest.chunksets standard --sparse"),
    (["serve-models"], "us_rag.models.serve_models"),
    (["serve-models", "PORT=8002", "MODELS=reranker"],
     "us_rag.models.serve_models --port 8002 --models reranker"),
    (["token-counts"], "us_rag.ingest.chunksets standard --token-counts"),
    (["check-quotes", "SET=golden_text"], "us_rag.eval.runner --set golden_text --check-quotes"),
    (["graph-extract", "TICKERS=CAT,DE", "LIST=1", "CHUNKS=5524,899"],
     "--tickers CAT DE --list --chunks 5524 899"),
])
def test_make_runs(arguments, runs, monkeypatch):
    monkeypatch.setenv("MAKEFLAGS", " -- PHASE=1 SET=other")
    monkeypatch.setenv("PHASE", "1")
    assert runs in " ".join(_make(*arguments).split())
