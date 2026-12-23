"""The agent's action format: what is accepted, and that nothing else is. Pure."""

from __future__ import annotations

import json

import pytest

from us_rag.agent.actions import ACTIONS, TOOL_LINES, parse_action
from us_rag.agent.types import ActionError

LOOKUP = {"action": "lookup_metric", "company": "AAPL", "metric": "revenue", "period": "FY2025"}
CALCULATE = {"action": "calculate", "operation": "ratio", "inputs": ["r1", "r2"]}
FINISH = {"action": "finish", "answer": "It rose [r1].", "citations": ["r1", "p2"]}


def test_every_example_shown_to_the_llm_is_accepted():
    examples = [line for line in TOOL_LINES.splitlines() if line.startswith("{")]
    names = {parse_action(line).name for line in examples}
    names |= {parse_action(json.dumps(FINISH)).name,
              parse_action('{"action": "clarify", "question": "Which year?"}').name}
    assert names == set(ACTIONS)


def test_arguments_are_kept_as_written():
    action = parse_action(json.dumps(LOOKUP))
    assert action.arguments == {"company": "AAPL", "metric": "revenue", "period": "FY2025"}


@pytest.mark.parametrize("wrapped", ["```json\n{}\n```", "```\n{}\n```", "  \n{}\n ", "```JSON {} ```"])
def test_a_code_fence_or_blank_space_around_the_object_is_accepted(wrapped):
    assert parse_action(wrapped.replace("{}", json.dumps(LOOKUP))).name == "lookup_metric"


@pytest.mark.parametrize("reply", [
    "", "I would look up the revenue.", "[]", '"finish"', "null", "{",
    "Sure! " + json.dumps(LOOKUP),
    json.dumps(LOOKUP) + "\nThis gets the revenue.",
    json.dumps(LOOKUP) + "\n" + json.dumps(CALCULATE),
    "Here it is:\n```json\n" + json.dumps(LOOKUP) + "\n```",
    json.dumps([LOOKUP]),
])
def test_anything_but_one_object_is_refused(reply):
    with pytest.raises(ActionError, match="one JSON object"):
        parse_action(reply)


@pytest.mark.parametrize("bad", ["a\x00b", "a\ud800b", "a\x1bb"])
def test_characters_that_cannot_be_stored_are_refused_everywhere(bad):
    search = {"action": "search_filings", "query": "margin", "companies": ["AAPL"]}
    for reply in (LOOKUP | {"company": bad}, search | {"query": bad}, search | {"companies": [bad]},
                  FINISH | {"answer": bad}, {"action": "clarify", "question": bad},
                  LOOKUP | {bad: 1}, {"action": bad}):
        with pytest.raises(ActionError, match="control character") as error:
            parse_action(json.dumps(reply))
        assert str(error.value).isascii()  # the message goes into the trace


def test_line_breaks_and_whole_character_pairs_are_ordinary_text():
    answer = "Revenue:\n\t$1 billion [r1] \N{GRINNING FACE}"
    assert parse_action(json.dumps(FINISH | {"answer": answer})).arguments["answer"] == answer


@pytest.mark.parametrize("depth", [500, 100_000])
def test_a_deeply_nested_reply_is_a_bad_action(depth):
    with pytest.raises(ActionError):
        parse_action('{"action": "finish", "answer": ' + "[" * depth + "]" * depth + "}")


@pytest.mark.parametrize("name", ["as_of", "as_of_date", "date", "knowledge_date"])
def test_the_llm_cannot_set_the_date(name):
    with pytest.raises(ActionError, match=f"{name} is not accepted: the date is fixed"):
        parse_action(json.dumps(LOOKUP | {name: "2027-01-01"}))


@pytest.mark.parametrize(("reply", "message"), [
    ({"action": "run_sql", "sql": "SELECT 1"}, "unknown action 'run_sql'"),
    ({"company": "AAPL"}, "unknown action None"),
    ({"action": ["finish"]}, "unknown action"),
    ({"action": "lookup_metric", "company": "AAPL", "metric": "revenue"}, "missing argument: period"),
    ({"action": "lookup_metric", "arguments": {}}, "unknown argument: arguments"),
    (LOOKUP | {"note": "x"}, "unknown argument: note"),
    (LOOKUP | {"company": 5}, "company must be a text"),
    (LOOKUP | {"company": " "}, "company must be a text"),
    ({"action": "get_series", "company": "AAPL", "metric": "revenue", "last_n": "3"}, "last_n"),
    ({"action": "get_series", "company": "AAPL", "metric": "revenue", "last_n": True}, "last_n"),
    ({"action": "search_filings", "query": "x", "companies": "AAPL"}, "companies must be a list"),
    ({"action": "search_filings", "query": "x", "companies": [1]}, "companies must be a list"),
    (CALCULATE | {"operation": "sum"}, "unknown operation 'sum'"),
    (FINISH | {"citations": ["[r1]"]}, "citations must be result IDs"),
    ({"action": "clarify", "question": ""}, "question must be a text"),
])
def test_wrong_names_and_types_are_refused(reply, message):
    with pytest.raises(ActionError, match=message):
        parse_action(json.dumps(reply))


@pytest.mark.parametrize("inputs", [
    [416161000000, 391035000000], ["416161000000", "391035000000"], ["r1", "1000"], ["r1", 2],
    ["r1"], ["r1", "r2", "r3"], ["r1", "p1"], ["r0", "r1"], [], "r1,r2"])
def test_a_number_cannot_be_typed_into_a_calculation(inputs):
    with pytest.raises(ActionError, match="inputs"):
        parse_action(json.dumps(CALCULATE | {"inputs": inputs}))


def test_a_repeated_key_is_refused_instead_of_keeping_the_last():
    with pytest.raises(ActionError, match="twice"):
        parse_action('{"action": "clarify", "action": "clarify", "question": "Which year?"}')


def test_absurdly_nested_json_is_refused_like_any_other_bad_reply():
    with pytest.raises(ActionError):
        parse_action("[" * 100_000)


# ---- the reasoning block that some local models print first ----


@pytest.mark.parametrize("before", [
    "<think>I need the revenue.</think>", "\n <THINK>\nline\nline\n</Think>\n\n", "<think></think>",
    '<think>maybe {"action": "clarify", "question": "Which year?"}</think>'])
def test_one_leading_reasoning_block_is_removed(before):
    assert parse_action(before + json.dumps(LOOKUP)).name == "lookup_metric"
    assert parse_action(f"{before}```json\n{json.dumps(LOOKUP)}\n```").name == "lookup_metric"


@pytest.mark.parametrize("reply", [
    "<think>a</think><think>b</think>{}", "<think>a</think>Sure: {}", "{}<think>a</think>",
    "Hm. <think>a</think>{}", "a</think>{}", "<think>a</think>"])
def test_nothing_else_around_the_object_is_removed(reply):
    with pytest.raises(ActionError, match="one JSON object"):
        parse_action(reply.replace("{}", json.dumps(LOOKUP)))


@pytest.mark.parametrize("reply", ["<think>still thinking", "<Think>x " + json.dumps(LOOKUP)])
def test_an_unclosed_reasoning_block_is_named(reply):
    with pytest.raises(ActionError, match="<think> block was never closed"):
        parse_action(reply)


def test_think_inside_an_argument_is_kept():
    action = parse_action(json.dumps(FINISH | {"answer": "<think>x</think> [r1]"}))
    assert action.arguments["answer"] == "<think>x</think> [r1]"
