"""The agent's action format: one JSON object per reply. Owner: engineer G.

ACTIONS is the complete list: action name -> its arguments. Every argument is required.
"""

from __future__ import annotations

import json
import re
import unicodedata

from us_rag.agent.types import Action, ActionError

ACTIONS: dict[str, tuple[str, ...]] = {
    "lookup_metric": ("company", "metric", "period"),
    "get_series": ("company", "metric", "last_n"),
    "compare_metrics": ("companies", "metric", "period"),
    "search_filings": ("query", "companies"),
    "calculate": ("operation", "inputs"),
    "finish": ("answer", "citations"),
    "clarify": ("question",),
}
OPERATIONS = ("difference", "percent_change", "ratio", "growth_rate")

METRIC_TOOLS = frozenset(("lookup_metric", "get_series", "compare_metrics"))  # company totals only

_TOOL_HELP = {
    "lookup_metric": """\
{"action": "lookup_metric", "company": "AAPL", "metric": "revenue", "period": "FY2025"}
    one exact value""",
    "get_series": """\
{"action": "get_series", "company": "AAPL", "metric": "revenue", "last_n": 3}
    the last n fiscal years of a metric (n is 2 to 5)""",
    "compare_metrics": """\
{"action": "compare_metrics", "companies": ["AAPL", "MSFT"], "metric": "revenue", "period": "FY2025"}
    one metric for several companies""",
    "search_filings": """\
{"action": "search_filings", "query": "reasons for the change in gross margin", "companies": ["AAPL"]}
    passages of text from the filings""",
    "calculate": """\
{"action": "calculate", "operation": "percent_change", "inputs": ["r1", "r2"]}
    difference (r2 - r1), percent_change (from r1 to r2), ratio (r1 / r2),
    growth_rate (average per year, from r1 to r2)""",
}
# The $tools value of prompts/agent_step.txt; the second is for a product's or segment's figure
TOOL_LINES = "\n".join(_TOOL_HELP.values())
TOOL_LINES_WITHOUT_METRICS = "\n".join(
    text for name, text in _TOOL_HELP.items() if name not in METRIC_TOOLS)


_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)
_THINK = re.compile(r"\s*<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_NUMBER_ID = re.compile(r"r[1-9]\d*")
_ANY_ID = re.compile(r"[rp][1-9]\d*")


def parse_action(text: str) -> Action:
    """The LLM's reply -> an Action, or ActionError saying what is wrong.

    Accepted: one JSON object, alone or as the only content of one ``` or ```json fence. One
    <think>...</think> block in front is removed first: many local models print their
    reasoning there, and it is marked, so nothing has to be guessed.
    Refused: anything else, an unknown action, a missing or extra argument (so an invented
    "as_of" is refused by name), a wrong type, an operation outside OPERATIONS, or calculate
    inputs that are not exactly two result IDs (r1, r2, ...), or a control character or lone
    surrogate anywhere (the database and the trace cannot store them). A reply is never repaired by
    guessing. In particular, prose around the object is refused: a reply that quotes a filing
    could contain an object the LLM did not mean as its action.
    """
    body = _THINK.sub("", text, count=1) if _THINK.match(text) else text
    body = body.strip()
    if body.lower().startswith("<think>") and "</think>" not in body.lower():
        raise ActionError("the <think> block was never closed, so there is no action; reply "
                          "with the JSON object only")
    if fenced := _FENCE.fullmatch(body):
        body = fenced.group(1)
    try:
        reply = json.loads(body, object_pairs_hook=_object, parse_constant=_no_constant)
    except ActionError:
        raise
    except (ValueError, RecursionError):
        raise ActionError("the reply must be exactly one JSON object, with no text before or "
                          "after it") from None
    if not isinstance(reply, dict):
        raise ActionError("the reply must be one JSON object, not a list or a single value")
    if _has_unusable_character(reply):
        raise ActionError("the reply contains a control character or half of a character pair "
                          "(such as \\u0000 or \\ud800); use ordinary text only")

    name = reply.pop("action", None)
    if not isinstance(name, str) or name not in ACTIONS:
        raise ActionError(f"unknown action {name!r}; use one of: {', '.join(ACTIONS)}")
    _check_names(name, reply)
    for argument, value in reply.items():
        _check_value(name, argument, value)
    return Action(name, reply)


def _object(pairs: list[tuple[str, object]]) -> dict:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ActionError("the JSON object uses the same key twice")
    return found


def _has_unusable_character(value: object) -> bool:
    """In any text of the reply, names included. Line breaks and tabs are ordinary text."""
    waiting = [value]  # a list and not recursion: a reply may be nested deeply
    while waiting:
        item = waiting.pop()
        if isinstance(item, str):
            if any(unicodedata.category(c) in ("Cc", "Cs") and c not in "\n\r\t" for c in item):
                return True
        elif isinstance(item, dict):
            waiting += [*item, *item.values()]
        elif isinstance(item, list):
            waiting += item
    return False


def _no_constant(value: str) -> None:
    raise ActionError(f"{value} is not allowed")


def _check_names(name: str, arguments: dict) -> None:
    expected = f"{name} takes exactly: {', '.join(ACTIONS[name])}"
    extra = [argument for argument in arguments if argument not in ACTIONS[name]]
    if dates := [a for a in extra if "as_of" in a.lower() or "date" in a.lower()]:
        raise ActionError(f"{', '.join(dates)} is not accepted: the date is fixed by the system "
                          f"and cannot be changed. {expected}")
    if extra:
        raise ActionError(f"unknown argument: {', '.join(extra)}. {expected}")
    if missing := [argument for argument in ACTIONS[name] if argument not in arguments]:
        raise ActionError(f"missing argument: {', '.join(missing)}. {expected}")


def _check_value(name: str, argument: str, value: object) -> None:
    if argument == "last_n":
        if type(value) is not int:  # bool is an int too
            raise ActionError("last_n must be a whole number from 2 to 5")
    elif argument in ("companies", "citations", "inputs"):
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise ActionError(f"{argument} must be a list of texts")
        if argument == "inputs" and (
                len(value) != 2 or not all(_NUMBER_ID.fullmatch(v) for v in value)):
            raise ActionError('inputs must be exactly two IDs of number results, for example '
                              '["r1", "r2"]; a number cannot be typed in')
        if argument == "citations" and not all(_ANY_ID.fullmatch(v) for v in value):
            raise ActionError('citations must be result IDs, for example ["r1", "p2"]')
    elif not isinstance(value, str) or not value.strip():
        raise ActionError(f"{argument} must be a text that is not empty")
    elif argument == "operation" and value not in OPERATIONS:
        raise ActionError(f"unknown operation {value!r}; use one of: {', '.join(OPERATIONS)}")
