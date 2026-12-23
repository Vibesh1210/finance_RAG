"""The MCP server, called through the library's own client. The five tool functions are fakes."""

from __future__ import annotations

import asyncio
import dataclasses
import os
import sys
from datetime import date, datetime, timezone
from decimal import Decimal

import psycopg
import pytest
from mcp.client.client import Client
from mcp.client.stdio import StdioServerParameters

from us_rag.agent import tools
from us_rag.agent.actions import ACTIONS
from us_rag.agent.types import NumberResult, ToolError
from us_rag.db import database_url_ro
from us_rag.models.base import ModelSet, ModelUnavailable
from us_rag.query.stages.types import Passage
from us_rag.serve.mcp_server import PassageResult, create_server
from us_rag.settings import Settings

AS_OF = "2026-03-01"
LOOKUP = {"company": "AAPL", "metric": "revenue", "period": "FY2025"}
ARGUMENTS = {
    "lookup_metric": LOOKUP,
    "get_series": {"company": "AAPL", "metric": "revenue", "last_n": 3},
    "compare_metrics": {"companies": ["AAPL", "MSFT"], "metric": "revenue", "period": "FY2025"},
    "search_filings": {"query": "gross margin", "companies": ["AAPL"]},
    "calculate": {"operation": "difference", "inputs": [LOOKUP, LOOKUP | {"period": "FY2024"}]},
}
PASSAGE = Passage("p1", "ACC-1", 1, "10-K", "Item 7", datetime(2025, 1, 1, tzinfo=timezone.utc),
                  "Margin rose.", (11, 12), 5)


class FakeConnection:
    closed = False

    def close(self):
        self.closed = True


def _number(company, metric, period):
    return NumberResult(f"{company} {metric} {period}", Decimal("416161000000.10"), "USD",
                        ("[ACC-1 · FY2025 · 2026-03-01]",), ticker=company, metric=metric,
                        period=period)


@pytest.fixture
def calls(monkeypatch):
    """Fakes for engineer G's functions. Each call is recorded with its connection and date."""
    seen = []

    def lookup_metric(conn, company, metric, period, *, as_of):
        seen.append(("lookup_metric", conn, as_of))
        return _number(company, metric, period)

    def get_series(conn, company, metric, last_n, *, as_of):
        seen.append(("get_series", conn, as_of))
        return [_number(company, metric, f"FY{2026 - n}") for n in range(last_n, 0, -1)]

    def compare_metrics(conn, companies, metric, period, *, as_of):
        seen.append(("compare_metrics", conn, as_of))
        return [_number(company, metric, period) for company in companies]

    def search_filings(ctx, query, companies):
        assert ctx.question == query and not ctx.strict
        seen.append(("search_filings", ctx.conn, ctx.as_of))
        return [PASSAGE]

    def calculate(operation, first, second):
        return dataclasses.replace(first, label=operation, value=second.value - first.value,
                                   computation=f"{second.period} - {first.period}")

    for fake in (lookup_metric, get_series, compare_metrics, search_filings, calculate):
        monkeypatch.setattr(tools, fake.__name__, fake)
    return seen


def _with_client(action, *, connect=FakeConnection, **settings):
    async def run():
        async with Client(create_server(Settings(**settings), ModelSet(), connect)) as client:
            return await action(client)

    return asyncio.run(run())


def _call(name, arguments, **options):
    return _with_client(lambda client: client.call_tool(name, arguments), **options)


def _message(result):
    assert result.is_error
    return result.content[0].text


def test_the_five_tools_are_the_agents_tools_and_all_require_the_date():
    listed = {tool.name: tool for tool in _with_client(lambda c: c.list_tools()).tools}
    assert set(listed) == set(ACTIONS) - {"finish", "clarify"} == set(ARGUMENTS)
    for name, tool in listed.items():
        assert set(tool.input_schema["required"]) == {*ACTIONS[name], "as_of"}
        assert set(tool.input_schema["properties"]) == {*ACTIONS[name], "as_of"}
        assert tool.input_schema["properties"]["as_of"]["format"] == "date"
        assert tool.description and tool.annotations.read_only_hint


@pytest.mark.parametrize("name", ARGUMENTS)
def test_a_call_without_a_good_date_never_reaches_the_tool(calls, name):
    assert "as_of" in _message(_call(name, ARGUMENTS[name]))
    for bad in ("today", "2026-02-30", 20260301, None):
        assert "as_of" in _message(_call(name, ARGUMENTS[name] | {"as_of": bad}))
    assert calls == []


@pytest.mark.parametrize("name", ARGUMENTS)
def test_every_tool_passes_the_date_on_and_closes_its_connection(calls, name):
    result = _call(name, ARGUMENTS[name] | {"as_of": AS_OF})
    assert not result.is_error, result.content
    assert calls and all(as_of == date(2026, 3, 1) for _, _, as_of in calls)
    assert all(conn.closed for _, conn, _ in calls)


def test_numbers_keep_the_agents_shape_and_every_digit(calls):
    one = _call("lookup_metric", LOOKUP | {"as_of": AS_OF}).structured_content
    assert set(one) == {field.name for field in dataclasses.fields(NumberResult)}
    assert one["value"] == "416161000000.10"  # text, because JSON numbers may lose digits
    many = _call("compare_metrics", ARGUMENTS["compare_metrics"] | {"as_of": AS_OF})
    many = many.structured_content
    many = many["result"] if isinstance(many, dict) else many
    assert [n["ticker"] for n in many] == ["AAPL", "MSFT"] and set(many[0]) == set(one)


def test_passages_keep_the_agents_shape_and_add_the_citation(calls):
    fields = {field.name for field in dataclasses.fields(Passage)}
    assert set(PassageResult.model_fields) == fields | {"citation"}
    found = _call("search_filings", ARGUMENTS["search_filings"] | {"as_of": AS_OF})
    found = found.structured_content
    (passage,) = found["result"] if isinstance(found, dict) else found
    assert passage["citation"] == "[ACC-1 · Item 7]" and passage["text"] == "Margin rose."


def test_calculate_looks_both_numbers_up_in_order(calls):
    result = _call("calculate", ARGUMENTS["calculate"] | {"as_of": AS_OF}).structured_content
    assert [name for name, _, _ in calls] == ["lookup_metric"] * 2
    assert result["computation"] == "FY2024 - FY2025"  # second - first


@pytest.mark.parametrize("change", [
    {"inputs": [LOOKUP]}, {"inputs": [LOOKUP] * 3}, {"inputs": ["r1", "r2"]},
    {"inputs": [LOOKUP, LOOKUP | {"value": 5}]}, {"operation": "multiply"}])
def test_calculate_refuses_typed_numbers_and_wrong_inputs(calls, change):
    assert _message(_call("calculate", ARGUMENTS["calculate"] | {"as_of": AS_OF} | change))
    assert calls == []


ADDRESS = "http://u:hunter2@gpu.internal:8001"


@pytest.mark.parametrize("error, says", [
    (ToolError("no data for AAPL revenue FY1990"), "no data for AAPL revenue FY1990"),
    (ToolError(f"bge-m3 at {ADDRESS}: refused sk-secret"), "bge-m3"),
    (ModelUnavailable("bge-m3", ADDRESS, "sk-secret"), "bge-m3 is not available"),
    (psycopg.OperationalError(f"{ADDRESS} failed"), "database cannot be reached"),
    (RuntimeError(f"{ADDRESS} sk-secret /Users/someone/x.py"), "lookup_metric"),
])
def test_errors_reach_the_caller_without_internal_detail(monkeypatch, error, says):
    def fail(*args, **options):
        raise error

    monkeypatch.setattr(tools, "lookup_metric", fail)
    text = _message(_call("lookup_metric", LOOKUP | {"as_of": AS_OF}, llm_api_key="sk-secret"))
    assert says in text
    assert not [s for s in ("hunter2", "gpu.internal", "sk-secret", "/Users") if s in text]


def test_the_default_connection_is_the_read_only_role(db_url, monkeypatch):
    url = f"{database_url_ro().rsplit('/', 1)[0]}/{db_url.rsplit('/', 1)[1]}"
    monkeypatch.setenv("DATABASE_URL_RO", url)

    def write(conn, *args, **options):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("INSERT INTO companies (cik, name) VALUES ('0', 'x')")
        raise ToolError("the write was refused")

    monkeypatch.setattr(tools, "lookup_metric", write)

    async def run():
        async with Client(create_server(Settings(), ModelSet())) as client:
            return await client.call_tool("lookup_metric", LOOKUP | {"as_of": AS_OF})

    assert "the write was refused" in _message(asyncio.run(run()))


def test_it_starts_over_stdio_and_prints_only_protocol_messages():
    """The real program in its own process. A stray print would break the client."""
    server = StdioServerParameters(command=sys.executable, args=["-m", "us_rag.serve.mcp_server"],
                                   env=dict(os.environ))

    async def run():
        async with Client(server) as client:
            return await client.list_tools()

    assert len(asyncio.run(asyncio.wait_for(run(), 60)).tools) == 5
