"""The commands a person types: the gate order, and what `make` would run (shown, not run)."""

from __future__ import annotations

import importlib.util
import os
import runpy
import shutil
import subprocess
import sys
import types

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
    (["models-check"], "us_rag.models.check_servers"),
    (["models-check", "REPORT=report.md"], "us_rag.models.check_servers --report report.md"),
    (["token-counts"], "us_rag.ingest.chunksets standard --token-counts"),
    (["check-quotes", "SET=golden_text"], "us_rag.eval.runner --set golden_text --check-quotes"),
    (["keys-states"], "us_rag.eval.check_keys --states"),
    (["keys-source", "SET=golden_text", "DRY_RUN=1"], "us_rag.eval.check_keys --source golden_text --dry-run"),
    (["keys-tasks", "SET=golden_text"], "us_rag.eval.check_keys --tasks golden_text"),
    (["keys-take", "HANDOVER=ab", "CHECKER=claude-code:b", "WRITER=claude-code:a"],
     '--take ab --checker "claude-code:b" --writer "claude-code:a"'),
    (["spot-sheet", "SET=golden_text"], "us_rag.eval.spot_check --sheet golden_text"),
    (["spot-result", "SET=golden_text", "RIGHT=24", "WRONG=F12"], '--result golden_text --right 24 --wrong "F12"'),
    (["records-tasks", "KIND=facts", "DRY_RUN=1"], "us_rag.eval.check_records --tasks facts --dry-run"),
    (["records-take", "HANDOVER=ab", "CHECKER=claude-code:b"], 'check_records --take ab --checker "claude-code:b"'),
    (["judge-test", "SET=golden_text", "SEED=2"], "us_rag.eval.planted --keys golden_text --seed 2"),
    (["judge-test", "RUN=r1", "SET=x"], "us_rag.eval.planted --run r1"),
    (["judge-test-take", "HANDOVER=ab", "JUDGE=claude-code:b"], 'planted --take ab --judge "claude-code:b"'),
    (["judge", "RUN=r1"], "us_rag.eval.judge --run r1"),
    (["graph-extract", "TICKERS=CAT,DE", "LIST=1", "CHUNKS=5524,899"],
     "--tickers CAT DE --list --chunks 5524 899"),
    (["readme-pictures"], "uv run --script docs/tools/readme_pictures.py"),
    (["readme-pictures", "CHECK=1"], "docs/tools/readme_pictures.py --check"),
    (["docs-pdf"], "--out docs/hld.pdf"),
    (["docs-pdf"], "--out docs/lld.pdf"),
    (["docs-pdf"], "--style records --out docs/adr.pdf"),
    (["docs-pdf"], "docs/adr/README.md docs/adr/ADR-0002-pgvector-docker-image.md "
                   "docs/adr/ADR-0003-universe-json-derived.md"),
    (["docs-pdf"], "--out docs/status.pdf"),
    (["docs-pdf"], "--out docs/runbook.pdf"),
    (["docs-pdf"], "--out docs/GPU/gpu_server_setup.pdf"),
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
    assert "--out docs/learning/" not in _make("docs-pdf", folder=tmp_path)

    for name in ("chunking", "recall_at_k"):
        (notes / f"{name}.md").write_text(f"# {name}\n")
    shown = _make("docs-pdf", folder=tmp_path)
    for name in ("chunking", "recall_at_k"):
        assert f"--style reading --out docs/learning/{name}.pdf docs/learning/{name}.md" in shown
    assert "docs/learning/README" not in shown


@pytest.fixture
def build_pdf(monkeypatch):
    """The program that builds the PDFs. The browser and the PDF library are its own, not ours."""
    pytest.importorskip("markdown_it")
    for name in ("pymupdf", "playwright", "playwright.sync_api"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    sys.modules["pymupdf"].Document = object
    sys.modules["playwright.sync_api"].sync_playwright = None
    tools = repo_root() / "docs/tools"
    monkeypatch.syspath_prepend(str(tools))
    spec = importlib.util.spec_from_file_location("build_pdf", tools / "build_pdf.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("style", ["book", "records", "reading"])
def test_good_practice_is_a_box_of_its_own_in_every_style(build_pdf, tmp_path, style):
    page = tmp_path / "page.md"
    page.write_text("# Title\n\n## Part\n\n> **Good practice.** Store a quote.\n>\n> Second line.\n\n"
                    "> **Note.** Something else.\n\n> **Worked example.** One of two.\n")
    book = build_pdf.Book([page], style)
    assert not book.problems
    assert book.body.count('<blockquote class="box practice">') == 1
    assert book.body.count('<blockquote class="note">') == (1 if style == "reading" else 2)
    assert 'class="box practice">\n<p><strong>Good practice.</strong> Store a quote.' in book.body
    assert "\n.practice {" in (repo_root() / "docs/tools/build_pdf.css").read_text()
