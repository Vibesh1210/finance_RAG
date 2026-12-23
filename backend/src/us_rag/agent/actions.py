"""The agent's action format: one JSON object per reply. Owner: engineer G.

ACTIONS is the complete list: action name -> its arguments. Every argument is required.
"""

from __future__ import annotations

from us_rag.agent.types import Action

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

# The $tools value of prompts/agent_step.txt
TOOL_LINES = """\
{"action": "lookup_metric", "company": "AAPL", "metric": "revenue", "period": "FY2025"}
    one exact value
{"action": "get_series", "company": "AAPL", "metric": "revenue", "last_n": 3}
    the last n fiscal years of a metric (n is 2 to 5)
{"action": "compare_metrics", "companies": ["AAPL", "MSFT"], "metric": "revenue", "period": "FY2025"}
    one metric for several companies
{"action": "search_filings", "query": "reasons for the change in gross margin", "companies": ["AAPL"]}
    passages of text from the filings
{"action": "calculate", "operation": "percent_change", "inputs": ["r1", "r2"]}
    difference (r2 - r1), percent_change (from r1 to r2), ratio (r1 / r2),
    growth_rate (average per year, from r1 to r2)"""


def parse_action(text: str) -> Action:
    """STUB. The LLM's reply -> an Action, or ActionError saying what is wrong.

    Accept one JSON object, also inside a ```json fence. Refuse: anything else, an unknown
    action, a missing or extra argument (so an invented "as_of" is refused by name), a wrong
    type, an operation outside OPERATIONS, or calculate inputs that are not exactly two result
    IDs (r1, r2, ...). Never repair a reply by guessing.
    """
    raise NotImplementedError("engineer G: parse_action")
