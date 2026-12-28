"""Scores computed by code, the judge's arithmetic, and the comparison of two rows."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest

from us_rag.agent.types import NumberResult
from us_rag.eval.judge import CappedLLM, Judgement, agreement, judge_answer
from us_rag.eval.question_sets import EvalQuestion, ExpectedNumber, Quote
from us_rag.eval.scoring import (
    answer_hit_at_k,
    compare,
    contains_quote,
    is_correct,
    percentile,
    route_matches,
    search_scores,
)
from us_rag.models.base import ModelBadReply, ModelQuotaExceeded
from us_rag.models.stand_in import StandInLLM
from us_rag.query.types import AskResult
from us_rag.trace import Trace

AS_OF = date(2026, 3, 1)


def _question(**changes) -> EvalQuestion:
    return EvalQuestion(**({"id": "X1", "question": "q", "as_of": AS_OF, "group": "g",
                            "expected_status": "answered"} | changes))


def _result(status="answered", numbers=()) -> AskResult:
    return AskResult(status, "metric", "text", [], None, Trace("q", AS_OF), list(numbers))


def test_the_worked_example_of_the_design():
    """HLD §12.3: recall 0.50, reciprocal rank 0.33, answer-hit@5 0.00, answer-hit@10 0.50."""
    key_1 = Quote("ANNUAL", "Item 7", "fuel prices raised our delivery costs")
    key_2 = Quote("Q2", "MD&A", "a new carrier contract increased rates")
    question = _question(quotes=(key_1, key_2), sections=(("ANNUAL", "Item 7"), ("Q2", "MD&A")))
    chunks = [
        ("ANNUAL", "Item 1A", "risks"), ("Q3", "MD&A", "other"),
        ("ANNUAL", "Item 7", "the right section, without the sentence"),
        ("ANNUAL", "Item 1", "business"), ("RELEASE", "EX-99.1", "january"),
        ("ANNUAL", "Item 7", "In 2025 fuel  prices raised our\ndelivery costs."),
        *[("OTHER", f"Item {i}", "wrong") for i in range(4)]]
    s = search_scores(question, chunks)
    assert s.recall_at_10 == 0.5
    assert s.mrr == pytest.approx(1 / 3)
    assert (s.answer_hit_at_5, s.answer_hit_at_10) == (0.0, 0.5)


def test_a_quote_matches_word_for_word_but_not_character_for_character():
    text = "The Company’s “gross profit rate”\nrose 40 basis points — to $\n35.1 billion.\u200b Net"
    assert contains_quote(text, "the company's \"gross profit rate\" rose 40 basis points - to $ 35.1 billion")
    assert contains_quote(text, "35.1 billion. Net")          # an invisible character is spacing
    assert not contains_quote(text, "gross profit rose")       # a word is missing
    assert not contains_quote(text, "5.1 billion")             # part of a larger number
    assert not contains_quote(text, "1 billion")
    assert not contains_quote("sales of $15.81 billion", "sales of $15.8")
    assert not contains_quote(text, "ros")
    assert not contains_quote(text, "  ")


def test_a_chunk_counts_only_from_the_quotes_own_filing():
    quote = Quote("A", "Item 7", "sales rose")
    assert answer_hit_at_k([("B", "sales rose"), ("A", "sales rose")], [quote], 1) == 0.0
    assert answer_hit_at_k([("B", "sales rose"), ("A", "sales rose")], [quote], 2) == 1.0


def test_the_same_sentence_in_two_filings_is_one_answer():
    quotes = (Quote("A", "Item 7", "Sales rose."), Quote("B", "Item 7", "sales  rose."))
    question = _question(quotes=quotes, sections=(("A", "Item 7"), ("B", "Item 7")))
    s = search_scores(question, [("B", "Item 7", "Sales rose.")])
    assert (s.recall_at_10, s.mrr, s.ndcg_at_10, s.answer_hit_at_5) == (1.0, 1.0, 1.0, 1.0)


def test_a_question_without_a_key_is_not_scored():
    assert set(vars(search_scores(_question(), [("A", "Item 7", "x")])).values()) == {None}


def _number(value, unit="USD"):
    return NumberResult("x", Decimal(value), unit, ())


def test_a_number_must_be_exact_and_among_the_results():
    question = _question(numbers=(ExpectedNumber("416161000000", "USD"),))
    assert is_correct(question, _result(numbers=[_number("1"), _number("416161000000.0")]))
    assert not is_correct(question, _result(numbers=[_number("416161000001")]))
    assert not is_correct(question, _result(numbers=[_number("416161000000", "USD/shares")]))
    assert not is_correct(question, _result())  # the text is never searched
    assert not is_correct(question, _result("abstained", [_number("416161000000")]))


def test_ratios_use_the_precision_of_the_key_and_differences_may_have_either_sign():
    ratio = _question(numbers=(ExpectedNumber("0.4691", "ratio"),))
    assert is_correct(ratio, _result(numbers=[_number("0.46905164107", "ratio")]))
    assert not is_correct(ratio, _result(numbers=[_number("0.4692", "ratio")]))
    gap = (ExpectedNumber("5", "USD", either_sign=True),)
    assert is_correct(_question(numbers=gap), _result(numbers=[_number("-5")]))
    assert not is_correct(_question(numbers=(ExpectedNumber("5", "USD"),)), _result(numbers=[_number("-5")]))


def test_refusing_and_abstaining_both_decline_but_a_clarification_does_not():
    declined = _question(expected_status="abstained")
    assert is_correct(declined, _result("refused"))
    assert not is_correct(declined, _result("clarify"))
    assert not is_correct(declined, _result("answered"))


def test_hybrid_reaches_the_text_lane():
    assert route_matches("narrative", "hybrid")
    assert not route_matches("metric", "hybrid")


def test_percentile_is_nearest_rank():
    assert percentile([1, 2, 3, 4], 50) == 2
    assert percentile([4, 1, 3, 2], 95) == 4
    assert percentile([7], 50) == 7
    with pytest.raises(ValueError):
        percentile([], 50)


# ---------- two rows, question by question ----------


def _rows(won: int, lost: int, tied: int):
    ids = [f"Q{i}" for i in range(won + lost + tied)]
    mine = {q: 1.0 if i < won or i >= won + lost else 0.0 for i, q in enumerate(ids)}
    other = {q: 0.0 if i < won else 1.0 for i, q in enumerate(ids)}
    return mine, other


@pytest.mark.parametrize(("won", "lost", "verdict"), [
    (0, 0, "no difference"), (1, 0, "within noise"), (4, 1, "within noise"),
    (5, 0, "within noise"), (6, 0, "better"), (0, 6, "worse"), (8, 1, "better")])
def test_a_difference_is_noise_unless_the_questions_support_it(won, lost, verdict):
    c = compare(*_rows(won, lost, 10))
    assert (len(c.better), len(c.worse), c.same) == (won, lost, 10)
    assert c.verdict == verdict


def test_only_questions_scored_in_both_rows_are_compared():
    c = compare({"a": 1.0, "b": 1.0}, {"b": 0.5, "c": 1.0})
    assert (c.better, c.worse, c.same) == (("b",), (), 0)
    assert compare(*_rows(5, 0, 0)).p_value == pytest.approx(2 / 32)


# ---------- the judge ----------

REPLY = {"claims": [{"claim": "fuel", "supported": True}, {"claim": "carrier", "supported": False},
                    {"claim": "forecast", "supported": False}], "relevance": "yes", "comment": "c"}


def test_faithfulness_of_the_worked_example():
    llm = StandInLLM([json.dumps(REPLY)])
    j = judge_answer(llm, "why?", ["passage one", "passage two"], "the answer")
    assert j.faithfulness == pytest.approx(1 / 3)
    assert (j.relevance, j.prompt_version[:6], j.judge_model) == ("yes", "judge.", "stand-in-llm")
    assert "passage two" in llm.prompts[0] and "the answer" in llm.prompts[0]


@pytest.mark.parametrize("reply", [
    pytest.param("[" * 100_000, id="nested too deeply"),
    "not json", "[]", json.dumps(REPLY | {"relevance": "maybe"}), json.dumps(REPLY | {"claims": []}),
    json.dumps(REPLY | {"claims": [{"claim": "x", "supported": "yes"}]})])
def test_an_unusable_judge_reply_is_an_error_and_never_a_score(reply):
    with pytest.raises(ModelBadReply):
        judge_answer(StandInLLM([reply]), "q", ["p"], "a")


def test_agreement_needs_both_grades_to_match():
    good, bad = (Judgement(2, 2, "yes", "", "v", "m"), Judgement(1, 2, "yes", "", "v", "m"))
    assert agreement([(True, "yes"), (True, "yes"), (True, "no")], [good, bad, good]) == "1 of 3"
    with pytest.raises(ValueError):
        agreement([(True, "yes")], [])


def test_the_call_limit_is_never_passed():
    real = StandInLLM(["a", "b", "c"])
    capped = CappedLLM(real, 2)
    assert [capped.complete("x").text, capped.complete("x").text] == ["a", "b"]
    with pytest.raises(ModelQuotaExceeded, match="--max-calls 2"):
        capped.complete("x")
    assert len(real.prompts) == 2


def test_expected_companies_count_only_in_the_result_of_the_graph_lane():
    from types import SimpleNamespace

    from us_rag.eval.scoring import entities_found

    text = ("Competitors of Costco, in filings public by 2026-03-01: BJ’s Wholesale Club, Target\n\n"
            "- Costco's 10-K names them: “Target and Kroger compete with us”")
    graph = SimpleNamespace(route="graph", text=text)
    assert entities_found(["BJ's Wholesale Club", "Target"], graph) == 1.0
    assert entities_found(["Target", "Kroger"], graph) == 0.5   # Kroger: only in the sentence
    assert entities_found(["Costco"], graph) == 0.0             # only repeated from the question
    assert entities_found(["Kroger"], SimpleNamespace(route="narrative", text=text)) == 1.0
