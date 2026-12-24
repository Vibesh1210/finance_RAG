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


def _make(*arguments: str, folder=None) -> str:
    # as from a fresh shell: `make gate PHASE=1` runs these tests, and hands its PHASE on
    env = {name: os.environ[name] for name in ("PATH", "HOME") if name in os.environ}
    done = subprocess.run(["make", "-n", "-f", str(repo_root() / "Makefile"), *arguments],
                          cwd=folder or repo_root(), capture_output=True, text=True, env=env)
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
    (["docs-pdf"], "--out docs/hld.pdf"),
    (["docs-pdf"], "--out docs/lld.pdf"),
    (["docs-pdf"], "--style records --out docs/adr.pdf"),
    (["docs-pdf"], "docs/adr/README.md docs/adr/ADR-0002-pgvector-docker-image.md "
                   "docs/adr/ADR-0003-universe-json-derived.md"),
    (["docs-pdf"], "--out docs/status.pdf"),
    (["docs-pdf"], "--out docs/runbook.pdf"),
    (["docs-pdf"], "--out docs/plans/EV1_evaluation_experiments.pdf"),
    (["docs-pdf"], "--out frontend/docs/showcase_site_plan.pdf"),
])
def test_make_runs(arguments, runs, monkeypatch):
    monkeypatch.setenv("MAKEFLAGS", " -- PHASE=1 SET=other")
    monkeypatch.setenv("PHASE", "1")
    assert runs in " ".join(_make(*arguments).split())


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_a_learning_note_becomes_a_pdf_without_editing_the_makefile(tmp_path):
    notes = tmp_path / "docs/learning"
    notes.mkdir(parents=True)
    (notes / "README.md").write_text("# Learning notes\n")
    assert "--style reading" not in _make("docs-pdf", folder=tmp_path)

    for name in ("chunking", "recall_at_k"):
        (notes / f"{name}.md").write_text(f"# {name}\n")
    shown = _make("docs-pdf", folder=tmp_path)
    for name in ("chunking", "recall_at_k"):
        assert f"--style reading --out docs/learning/{name}.pdf docs/learning/{name}.md" in shown
    assert "docs/learning/README" not in shown
