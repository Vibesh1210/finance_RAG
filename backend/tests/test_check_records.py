"""Figures that a person was to check: now code and a second agent (ADR-0032)."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from us_rag.eval import check_records, filing_text, second_agent
from us_rag.eval.second_agent import Item

CHECKER = "claude-code:claude-opus-5-6"
ROW = {"ticker": "AAPL", "accession": "P-1", "metric": "revenue", "concept": "Revenues", "unit": "USD",
       "period_start": "2023-10-01", "period_end": "2023-12-30", "fiscal": "FY2024 Q1",
       "value": "119575000000", "value_text": "$119,575 million", "quote": "Total net sales 119,575 117,154"}
RELEASE = "(In millions)\nThree months ended\nTotal net sales\n119,575\n117,154\nCost of sales"


def test_a_copied_figure_must_stand_in_the_release():
    assert check_records.release_problem(ROW, RELEASE) == ""
    assert "not in the press release" in check_records.release_problem(ROW, "something else")
    assert "does not hold the figure" in check_records.release_problem(ROW | {"value_text": "$9,575 million"}, RELEASE)
    assert "is not 119575000001" in check_records.release_problem(ROW | {"value": "119575000001"}, RELEASE)
    assert check_records.release_problem(ROW | {"value_text": "119,575"}, RELEASE)  # no scale: never guessed


def _take(tmp_path, claims, verdict):
    runs = tmp_path / "runs"
    work = second_agent.prepare(runs, "releases", check_records.WHAT, [Item(i, json.dumps(c)) for i, c in claims.items()],
                                {"records": "releases", "claims": claims, "writer": "a model"}).save(runs)
    for path in work.files:
        ids = re.findall(r"^===== TASK (\S+) =====$", path.read_text(), re.MULTILINE)
        path.with_name("replies_1.jsonl").write_text("".join(json.dumps({"id": i} | verdict) + "\n" for i in ids))
    return check_records.take(runs, tmp_path, work.id, CHECKER)


def test_a_verdict_counts_for_exactly_the_claim_that_was_checked(tmp_path):
    name, claim = check_records.release_claim(ROW)
    assert "no second agent" in check_records.problem(tmp_path, "releases", name, claim)
    _take(tmp_path, {name: claim}, {"verdict": "agrees"})
    assert check_records.problem(tmp_path, "releases", name, claim) is None
    assert check_records.problem(tmp_path, "releases", name, claim | {"value": "1"})
    assert check_records.problem(tmp_path, "facts", name, claim)
    assert check_records.read_checks(tmp_path)["releases"][name]["by"] == CHECKER


def test_a_refused_figure_does_not_pass(tmp_path):
    name, claim = check_records.release_claim(ROW)
    _take(tmp_path, {name: claim}, {"verdict": "disagrees", "reason": "that is the full year"})
    assert "that is the full year" in check_records.problem(tmp_path, "releases", name, claim)


def test_insert_refuses_rows_that_nobody_checked(monkeypatch, tmp_path):
    from us_rag.eval import question_sets
    from us_rag.ingest import headline

    broken = {k: v for k, v in ROW.items() if k != "value"} | {"error": "not extracted"}
    monkeypatch.setattr(headline, "load_staged", lambda: [ROW | {"exhibit_path": "x"}, broken])
    monkeypatch.setattr(headline, "release_text", lambda path: RELEASE)
    monkeypatch.setattr(question_sets, "golden_folder", lambda: tmp_path)
    with pytest.raises(SystemExit, match="1 of 1 staged rows have not passed both checks"):
        headline.cmd_insert()
    name, claim = check_records.release_claim(ROW)
    _take(tmp_path, {name: claim}, {"verdict": "agrees"})
    assert headline.unchecked_rows([ROW | {"exhibit_path": "x"}]) == []


def test_a_stored_fact_is_looked_up_in_its_filing(conn, company_id, monkeypatch):
    from us_rag.store.asof import insert_fact

    public = datetime(2025, 10, 31, tzinfo=timezone.utc)
    conn.execute("INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime, blob_path)"
                 " VALUES ('K-1', %s, '10-K', '2025-10-31', %s, 'x.htm')", (company_id("AAPL"), public))
    insert_fact(conn, company_id=company_id("AAPL"), concept="Revenues", axis=None, member=None,
                value=Decimal("416161000000"), unit="USD", period_start=date(2024, 9, 29), period_end=date(2025, 9, 27),
                period_kind="duration", knowledge_time=public, accession="K-1", source="10-K", preliminary=False,
                human_verified=False)
    slot = {"ticker": "AAPL", "concept": "Revenues", "unit": "USD", "period_start": "2024-09-29",
            "period_end": "2025-09-27", "value": None, "source_accession": "K-1"}
    monkeypatch.setattr(filing_text, "filing_blocks", lambda path: ("2025", "Net sales", "416,161"))
    record = check_records._fact(conn, slot)
    assert record.problem == "" and record.claim["value"] == "416161000000" and "Net sales | 416,161" in record.text
    monkeypatch.setattr(filing_text, "filing_blocks", lambda path: ("2025", "Net sales", "416,162"))
    assert "does not print" in check_records._fact(conn, slot).problem
    assert "exactly one" in check_records._fact(conn, slot | {"concept": "Sales"}).problem
