"""The question files, and the pipeline that writes the generated set."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date

import pytest

from us_rag.eval import generate_questions as gen
from us_rag.eval.question_sets import (
    Quote,
    check_quotes,
    load_question_set,
    question_set_sha256,
    set_state,
    written_by,
)
from us_rag.models.base import ModelQuotaExceeded
from us_rag.models.stand_in import StandInLLM
from us_rag.query.router import ROUTES

# ---------- the real files ----------


def test_the_hand_written_sets_load_with_their_keys():
    text = load_question_set("golden_text")
    scored = [q for q in text if q.sections]
    assert (len(text), len(scored)) == (40, 26)
    assert all(q.quotes for q in scored)              # every scored question has a quote
    assert not any(q.quotes for q in text if not q.sections)
    assert Counter(q.expected_status for q in text) == {
        "answered": 26, "abstained": 6, "refused": 4, "clarify": 4}
    numbers = load_question_set("golden_numbers")
    assert len(numbers) == 20 and sum(bool(q.numbers) for q in numbers) == 18
    steps = load_question_set("multi_step")
    links = load_question_set("relationships")
    assert len(links) == 4 and all(q.entities and q.quotes and q.route == "graph" for q in links)
    assert 10 <= len(steps) <= 15 and {q.route for q in steps} == {"agent"}


def test_every_question_has_a_route_label_and_the_recorded_state_decides():
    for name in ("golden_text", "golden_numbers", "multi_step", "relationships"):
        for q in load_question_set(name):
            assert q.route in ROUTES - {"hybrid"}, q.id
            assert q.confirmed == (set_state(name).state == "confirmed"), q.id


# ---------- loading ----------

BANK = """
- {id: F1, question: "What?", category: narrative, as_of: 2025-01-01, gold: [{accession: A, section: S}]}
- {id: F2, question: "CUSIP?", category: unanswerable, as_of: 2025-01-01, expected: abstain, status: confirmed}
"""


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "factual_v0.yaml").write_text(BANK)
    return tmp_path


def test_side_files_are_optional_and_merged_by_id(folder):
    first, second = load_question_set("golden_text", folder)
    assert (first.quotes, first.route, first.confirmed) == ((), None, False)
    assert second.expected_status == "abstained"
    assert not second.confirmed  # a `status: confirmed` typed into the file means nothing
    before = question_set_sha256("golden_text", folder)
    (folder / "quotes_v0.yaml").write_text("- {id: F1, quotes: [{accession: A, section: S, quote: yes it is}]}")
    (folder / "routes_v0.yaml").write_text("- {id: F1, route: agent, route_without_agent: narrative}")
    first, _ = load_question_set("golden_text", folder)
    assert first.quotes == (Quote("A", "S", "yes it is"),)
    assert (first.route, first.route_without_agent) == ("agent", "narrative")
    assert question_set_sha256("golden_text", folder) != before


def test_mistakes_in_the_files_are_errors(folder):
    with pytest.raises(ValueError, match="unknown question set"):
        load_question_set("golden", folder)
    (folder / "quotes_v0.yaml").write_text("- {id: F9, quotes: []}")
    with pytest.raises(ValueError, match="F9"):
        load_question_set("golden_text", folder)
    (folder / "quotes_v0.yaml").write_text("- {id: F1, quotes: [")
    with pytest.raises(ValueError, match="quotes_v0.yaml"):
        load_question_set("golden_text", folder)


def test_quotes_are_looked_for_in_the_stored_text(conn, stand_in_chunks, folder):
    stand_in_chunks("AAPL", "S", "In short,  yes\nit is.", known="2024-06-01", accession="A")
    (folder / "quotes_v0.yaml").write_text(
        "- {id: F1, quotes: [{accession: A, section: S, quote: Yes it is}, {accession: A, section: S,"
        " quote: no it is not}, {accession: B, section: S, quote: Yes it is}]}")
    checks = check_quotes(conn, load_question_set("golden_text", folder))
    assert [c.found for c in checks] == [True, False, False]
    assert "not in the stored text" in checks[1].problem and "no such filing" in checks[2].problem


# ---------- the generated set ----------


def _passage(i=1, text=None, **changes):
    text = text or f"Company number {i} said that demand for product {i} grew because prices fell sharply."
    return gen.SampledPassage(**({
        "ticker": "AAPL", "accession": f"ACC-{i}", "doc_type": "10-K", "section": "Item 7",
        "public_date": date(2025, 1, 10), "text": text, "company": "Apple", "period": "FY2024"} | changes))


def _reply(p, question="Why did Apple's sales change in fiscal 2024?", quote=None, **changes):
    return json.dumps({"question": question, "quote": quote or p.text, "accession": p.accession,
                       "section": p.section} | changes)


def test_code_sets_the_date_and_checks_the_source():
    p = _passage()
    q = gen.write_question(StandInLLM([_reply(p)]), p)
    assert (q.as_of, q.rejected, q.quotes[0].accession) == (date(2025, 1, 11), None, "ACC-1")
    for reply in ("no json", "[1]", _reply(p, accession="OTHER"), _reply(p, question="")):
        assert gen.write_question(StandInLLM([reply]), p).rejected == "bad_reply"


def _written(passages, **changes):
    return [gen.write_question(StandInLLM([_reply(p, **changes)]), p) for p in passages]


def test_each_filter(conn, stand_in_chunks):
    shared = "Supply was tight because one factory closed for repairs in the spring."
    passages = [_passage(i) for i in range(1, 7)]
    passages[1] = _passage(2, text=shared)
    stand_in_chunks("AAPL", "Item 7", shared, known="2024-12-20", accession="SAME-REPORT")
    stand_in_chunks("AAPL", "Item 7", shared, known="2024-10-11", accession="QUARTER-BEFORE")
    stand_in_chunks("AAPL", "Item 7", shared, known="2025-01-11", accession="TOO-LATE")
    ask = ["Why did Apple's sales change in fiscal 2024?", "What limited Apple's supply?",
           "Why did Apple's sales change in fiscal 2024 ?", "Why did Apple's sales change in fiscal 2023?",
           f"Is it so that {passages[4].text}", "What did Apple's customers buy?"]
    questions = [gen.write_question(StandInLLM([_reply(p, question=q)]), p)
                 for p, q in zip(passages, ask)]
    questions[5] = gen.write_question(
        StandInLLM([_reply(passages[5], question=ask[5], quote="this was never said by anyone")]), passages[5])
    done = gen.filter_questions(conn, questions, passages)
    assert [q.rejected for q in done] == [None, None, "near_duplicate", None, "leaks_answer",
                                          "quote_not_found"]
    # the questions name a period: a press release and its 10-Q both answer, last quarter's does not
    assert [q.accession for q in done[1].quotes] == ["ACC-2", "SAME-REPORT"]


def test_copied_wording_is_kept_as_its_own_group(conn, company_id):
    p = _passage(text="The board said that demand for new phones in the north fell because prices rose.")
    q = _written([p], question="Is it true that demand for new phones in the north fell this year?")
    assert gen.filter_questions(conn, q, [p])[0].group == "copied_wording"


def test_no_company_gets_more_than_its_share(conn, company_id):
    passages = [_passage(i) for i in range(14)]
    questions = [gen.write_question(StandInLLM([_reply(p, question=f"What happened to item {i}?")]), p)
                 for i, p in enumerate(passages)]
    reasons = Counter(q.rejected for q in gen.filter_questions(conn, questions, passages))
    assert reasons == {None: 12, "over_company_share": 2}


def test_writing_stops_at_the_limit_continues_and_is_frozen_once(conn, company_id, tmp_path):
    passages = [_passage(i) for i in range(1, 5)]

    def writer(prompt):
        n = int(re.search(r"Filing: ACC-(\d+)", prompt)[1])
        return _reply(passages[n - 1], question=f"What happened to product {n} at Apple?")

    llm = StandInLLM(writer)
    with pytest.raises(ModelQuotaExceeded):
        gen.write_all(gen.CappedLLM(llm, 3), passages, tmp_path / "work")
    assert gen.write_all(llm, passages, tmp_path / "work") == 1 and len(llm.prompts) == 4
    data = gen.freeze(conn, tmp_path / "work", tmp_path)
    assert (len(data["questions"]), data["rejected_counts"], data["status"]) == (4, {}, "draft")
    assert "spot_check" not in data  # the owner's sample is drawn later, from the whole set
    assert written_by("generated", tmp_path) == data["model"]
    loaded = load_question_set("generated", tmp_path)
    assert [q.id for q in loaded] == ["G001", "G002", "G003", "G004"]
    assert loaded[0].sections == (("ACC-1", "Item 7"),) and not loaded[0].confirmed
    with pytest.raises(ValueError, match="never changed"):
        gen.freeze(conn, tmp_path / "work", tmp_path)


def test_the_sample_is_repeatable_and_spread(conn, company_id, tmp_path, monkeypatch):
    prose = [f"Paragraph {i} explains at length why the business changed during the year, " * 4
             for i in range(20)]
    monkeypatch.setattr(gen, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(gen, "sections_for_document", lambda form, folder, path: (
        {"EX-99.1": prose} if form == "8-K" else {"Item 1": prose, "Item 1A": prose, "Item 7": prose}))
    (tmp_path / "x.htm").write_text("x")
    for ticker in ("AAPL", "MSFT"):
        for i, form in enumerate(["10-K", "10-K", "10-K", "8-K", "8-K", "8-K"]):
            conn.execute(
                "INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime,"
                " blob_path, status, corpus) VALUES (%s, %s, %s, '2025-01-10', '2025-01-10 23:30+00',"
                " 'x.htm', 'fetched', true)", (f"{ticker}-{i}", company_id(ticker), form))
    sample = gen.sample_passages(conn, per_company=5, seed=3)
    assert sample == gen.sample_passages(conn, per_company=5, seed=3)
    saved = [gen.saved_sample(conn, tmp_path / "work", per_company=5, seed=3) for _ in range(2)]
    assert saved == [sample, sample]
    assert [p.ticker for p in sample[:4]] == ["AAPL", "MSFT", "AAPL", "MSFT"]
    assert Counter(p.ticker for p in sample) == {"AAPL": 5, "MSFT": 5}
    assert {p.doc_type for p in sample} == {"10-K", "8-K"}
    assert sample[0].public_date == date(2025, 1, 10)
    assert all(p.text in "\n".join(prose) for p in sample)  # a piece of the section as it is
