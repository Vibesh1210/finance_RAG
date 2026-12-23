"""Which questions go to the relationship graph: only with `graph: on`, and only the shapes that
graph/answer.py can read."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest
from small_corpus import AS_OF, act, load

from us_rag.configurations import get_configuration
from us_rag.env import repo_root
from us_rag.eval.golden import load_bank
from us_rag.models.base import ModelSet
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query.ask import ask
from us_rag.query.router import classify, rules, scan_entities
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter

RELATIONSHIPS = [
    "Who are NVIDIA's suppliers?",
    "What are Apple's main competitors?",
    "List Microsoft's competitors",
    "Who are the largest customers of Deere?",
    "Who competes with Apple?",
    "Who does Caterpillar compete with?",
    "Who supplies Apple?",
    "Which competitors do Caterpillar and Deere both name?",
    "Which competitors are named by Deere?",
    "Which companies does Caterpillar name as competitors?",
    "Which of our companies name Amazon as a competitor?",
    "Which companies does TSMC supply?",
    "Is Caterpillar a supplier of Deere?",
    "What is the relationship between Caterpillar and Deere?",
]
OTHERS = [
    "What risks does NVIDIA describe about its suppliers?",
    "What does Apple tell customers about privacy?",
    "What did Microsoft disclose about its competitors?",
    "What was NVIDIA's revenue from its largest customers in fiscal 2025?",
    "How many customers does Costco have?",
    "Which suppliers did Apple's CEO say on the earnings call were late?",
    "Which companies compete on price?",  # no company is named
    "What was Apple's total net sales for fiscal year 2025?",
    "Why did Apple's gross margin change?",
    "What is Apple's CUSIP number?",
    "Tell me about Apple",
]


def _route(conn, question, configuration):
    return rules(SimpleNamespace(conn=conn, question=question,
                                 configuration=get_configuration(configuration))).route


@pytest.mark.parametrize("question", RELATIONSHIPS)
def test_relationship_questions_go_to_the_graph_when_it_is_on(conn, question):
    assert _route(conn, question, "with_graph") == "graph"


@pytest.mark.parametrize("question", OTHERS)
def test_other_questions_keep_their_lane_when_it_is_on(conn, question):
    assert _route(conn, question, "with_graph") == _route(conn, question, "today") != "graph"


@pytest.mark.parametrize("question", RELATIONSHIPS + OTHERS)
def test_with_the_graph_off_the_rule_does_not_exist(conn, question):
    assert _route(conn, question, "today") == classify(question, scan_entities(conn, question)).route


def test_known_examples_before_the_rule(conn):
    """The two the engineer of the graph reported: as they are today, with the graph off."""
    assert _route(conn, "Who are NVIDIA's suppliers?", "today") == "hybrid"
    assert _route(conn, RELATIONSHIPS[10], "today") == "unanswerable"


def test_the_question_bank_keeps_its_routes_with_the_graph_on(conn):
    questions = [q for name in ("factual", "quant")
                 for q in load_bank(repo_root() / "golden" / f"{name}_v0.yaml", name)]
    assert len(questions) == 60
    for q in questions:
        assert _route(conn, q.question, "with_graph") == _route(conn, q.question, "today"), q.id


@pytest.mark.parametrize("version", ["rules", "model"])
def test_ask_answers_from_the_links(conn, version):
    load(conn)
    llm = StandInLLM([act("-", route="graph", confidence=0.9, reason="-")])
    r = ask(conn, "Who are Apple's competitors?", as_of=AS_OF, settings=Settings(), strict=True,
            configuration=replace(get_configuration("with_graph"), router=version),
            models=ModelSet(embedder=StandInEmbedder(), llm=llm), writer=NullTraceWriter())
    assert (r.route, r.status) == ("graph", "answered")
    assert "Microsoft" in r.text and "NVIDIA" not in r.text  # NVIDIA: only in the later filing
    assert r.citations == ["[0000320193-25-000079 · Item 1]"]
