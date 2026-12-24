"""Net sales, sales and total revenue are three metrics for the agent too. Where a company's filing
gives net sales apart from total revenue (Walmart), or only its text has them (Costco), revenue is
never handed out in their place. The LLM is a stand-in with fixed replies."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from mcp.client.client import Client
from small_corpus import AS_OF, SALES, act, load

from us_rag.agent import tools
from us_rag.agent.types import NumberResult, ToolError
from us_rag.models.base import ModelSet
from us_rag.models.stand_in import StandInEmbedder, StandInLLM
from us_rag.query.ask import ask
from us_rag.query.numbers import HELD_METRICS, read_metrics
from us_rag.serve.mcp_server import create_server
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter

WALMART = "How fast did Walmart's net sales grow in fiscal 2025?"
COSTCO = "How fast did Costco's net sales grow in fiscal 2025?"
YEARS = [("WMT", 2024, "2023-02-01", "2024-01-31"), ("WMT", 2025, "2024-02-01", "2025-01-31"),
         ("COST", 2024, "2023-09-04", "2024-09-01"), ("COST", 2025, "2024-09-02", "2025-08-31")]
FIGURES = [("WMT", 2024, SALES, 642_637), ("WMT", 2025, SALES, 674_538),
           ("WMT", 2024, "Revenues", 648_125), ("WMT", 2025, "Revenues", 680_985),
           ("COST", 2024, "Revenues", 254_453), ("COST", 2025, "Revenues", 275_235)]


@pytest.fixture
def corpus(conn, company_id, stand_in_chunks):
    load(conn)
    for ticker, year, first, last in YEARS:
        conn.execute("INSERT INTO fiscal_calendars (company_id, fiscal_year, fiscal_period,"
                     " period_start, period_end) VALUES (%s, %s, 'FY', %s, %s)"
                     " ON CONFLICT DO NOTHING", (company_id(ticker), year, first, last))
    for ticker, year, tag, millions in FIGURES:
        first, last = conn.execute(
            "SELECT period_start, period_end FROM fiscal_calendars WHERE company_id = %s"
            " AND fiscal_year = %s AND fiscal_period = 'FY'", (company_id(ticker), year)).fetchone()
        known, accession = datetime(year, 11, 1, tzinfo=timezone.utc), f"{ticker}-10K-{year}"
        conn.execute("INSERT INTO documents (accession, company_id, form, filed_date,"
                     " acceptance_datetime) VALUES (%s, %s, '10-K', %s, %s) ON CONFLICT DO NOTHING",
                     (accession, company_id(ticker), known.date(), known))
        conn.execute("INSERT INTO facts (company_id, concept, value, unit, period_start, period_end,"
                     " period_kind, knowledge_time, accession, source)"
                     " VALUES (%s, %s, %s, 'USD', %s, %s, 'duration', %s, %s, '10-K')",
                     (company_id(ticker), tag, Decimal(millions) * 10**6, first, last, known, accession))
    stand_in_chunks("COST", "Item 7", "Costco net sales increased 8% to $269,912 million in 2025.",
                    accession="COST-10K-2025", known="2025-11-01")
    return conn


@pytest.fixture
def run(corpus):
    def call(question, *replies):
        llm = StandInLLM(replies)
        result = ask(corpus, question, as_of=AS_OF, configuration="with_agent", strict=True,
                     settings=Settings(agent_enabled=True), writer=NullTraceWriter(),
                     models=ModelSet(embedder=StandInEmbedder(), llm=llm))
        assert result.route == "agent"
        return result, llm
    return call


def look(company, metric, period):
    return act("lookup_metric", company=company, metric=metric, period=period)


GROWTH = act("calculate", operation="percent_change", inputs=["r1", "r2"])


def finish(answer, *citations):
    return act("finish", answer=answer, citations=list(citations))


# ---- the tools ----


def test_the_agents_metrics_are_the_lanes_metrics():
    assert tools.METRICS is HELD_METRICS and {"revenue", "net_sales", "sales"} <= set(HELD_METRICS)
    for key in HELD_METRICS:
        assert read_metrics(f"What was the {key.replace('_', ' ')}?") == [(key, key.replace("_", " "))]


def test_net_sales_and_revenue_are_two_figures(corpus):
    found = {m: tools.lookup_metric(corpus, "WMT", m, "FY2025", as_of=AS_OF).value
             for m in ("net_sales", "sales", "revenue")}
    assert found == {"net_sales": 674_538 * 10**6, "sales": 674_538 * 10**6,
                     "revenue": 680_985 * 10**6}
    series = tools.get_series(corpus, "WMT", "net_sales", 2, as_of=AS_OF)
    assert [r.value for r in series] == [642_637 * 10**6, 674_538 * 10**6]


def test_a_result_says_which_other_metric_names_mean_the_same_line(corpus):
    def also(company, metric):
        return tools.lookup_metric(corpus, company, metric, "FY2025", as_of=AS_OF).also_called

    assert set(also("AAPL", "revenue")) == {"net_sales", "sales"}
    assert also("WMT", "revenue") == () and also("COST", "revenue") == ()
    assert also("WMT", "net_sales") == ("sales",)
    series = tools.get_series(corpus, "WMT", "net_sales", 2, as_of=AS_OF)
    assert [s.also_called for s in tools.calculate("percent_change", *series).subjects] == [("sales",)] * 2


def test_total_revenue_is_not_presented_as_net_sales_when_the_question_names_both(run):
    wrong = finish("Walmart's net sales were $681.0 billion in fiscal 2025 [r1].", "r1")
    result, llm = run("What was the difference between Walmart's net sales and total revenue in fiscal 2025?",
                      look("WMT", "revenue", "FY2025"), wrong, wrong)
    assert (result.status, result.reason) == ("abstained", "check_failed: number")
    assert "$681.0 billion is r1, which is revenue, not net sales" in llm.prompts[-1]


@pytest.mark.parametrize("metric", ["net_sales", "sales"])
def test_where_the_lane_abstains_every_tool_does_with_the_plain_reason(corpus, metric):
    for call in (lambda: tools.lookup_metric(corpus, "COST", metric, "FY2025", as_of=AS_OF),
                 lambda: tools.lookup_metric(corpus, "COST", metric, "Q4 FY2025", as_of=AS_OF),
                 lambda: tools.get_series(corpus, "COST", metric, 2, as_of=AS_OF),
                 lambda: tools.compare_metrics(corpus, ["COST"], metric, "FY2025", as_of=AS_OF)):
        with pytest.raises(ToolError, match="Costco has no figure held here that its filings call "
                                            f"{metric.replace('_', ' ')}.*is not given in its place"):
            call()
    (walmart,) = tools.compare_metrics(corpus, ["WMT", "COST"], metric, "FY2025", as_of=AS_OF)
    assert walmart.value == 674_538 * 10**6 and "COST (Costco has no figure" in walmart.caveat


@pytest.mark.parametrize("metric", ["netsales", "net sales", "total_revenue", "Revenue", "turnover"])
def test_an_unknown_metric_is_never_mapped_to_a_near_one(corpus, metric):
    for call in (lambda: tools.lookup_metric(corpus, "WMT", metric, "FY2025", as_of=AS_OF),
                 lambda: tools.get_series(corpus, "WMT", metric, 2, as_of=AS_OF),
                 lambda: tools.compare_metrics(corpus, ["WMT"], metric, "FY2025", as_of=AS_OF)):
        with pytest.raises(ToolError) as error:
            call()
        assert str(error.value) == (f"unknown metric {metric!r}; use one of: "
                                    f"{', '.join(HELD_METRICS)}")


def test_a_change_from_one_metric_to_another_is_not_a_change():
    def number(metric, period):
        return NumberResult(f"WMT {metric} {period}", Decimal(5), "USD", ("[c]",), "WMT", metric, period)

    for operation in ("difference", "percent_change"):
        with pytest.raises(ToolError, match="different metrics.*different periods"):
            tools.calculate(operation, number("revenue", "FY2024"), number("net_sales", "FY2025"))
        assert tools.calculate(operation, number("net_sales", "FY2025"), number("revenue", "FY2025"))


def test_the_mcp_tools_have_the_same_metrics_and_abstentions(corpus):
    class KeptOpen:
        close = staticmethod(lambda: None)
        __getattr__ = staticmethod(lambda name: getattr(corpus, name))

    async def go():
        server = create_server(Settings(), ModelSet(embedder=StandInEmbedder()), KeptOpen,
                               NullTraceWriter())
        async with Client(server) as client:
            listed = {t.name: t for t in (await client.list_tools()).tools}
            replies = [await client.call_tool("lookup_metric", {
                "company": company, "metric": metric, "period": "FY2025", "as_of": AS_OF.isoformat()})
                for company, metric in (("WMT", "net_sales"), ("COST", "net_sales"), ("WMT", "turnover"))]
            return listed, replies

    listed, (walmart, costco, unknown) = asyncio.run(go())
    said = listed["lookup_metric"].input_schema["properties"]["metric"]["description"]
    assert all(key in said for key in HELD_METRICS) and "not the same as revenue" in said
    assert "674538000000" in walmart.content[0].text
    assert costco.is_error and "is not given in its place" in costco.content[0].text
    assert unknown.is_error and ", ".join(HELD_METRICS) in unknown.content[0].text


# ---- whole questions ----


def test_walmarts_growth_is_computed_from_net_sales(run):
    result, llm = run(WALMART, look("WMT", "net_sales", "FY2024"), look("WMT", "net_sales", "FY2025"),
                      GROWTH, finish("Net sales grew 4.96% in FY2025 [r3].", "r3"))
    assert result.status == "answered" and "4.96%" in result.text
    assert result.numbers[0].value == Decimal(674_538 - 642_637) / Decimal(642_637)
    assert "net_sales, sales" in llm.prompts[0]
    assert result.trace.agent_steps[-1]["metrics_not_looked_up"] == []


def test_revenue_is_refused_when_only_net_sales_were_asked_for(run):
    result, llm = run(
        WALMART, act("get_series", company="WMT", metric="revenue", last_n=2), GROWTH,
        act("compare_metrics", companies=["WMT", "AAPL"], metric="revenue", period="FY2025"),
        finish("Net sales grew 5.07% in FY2025 [r3].", "r3"),
        finish("Net sales grew 5.07% in FY2025 [r3].", "r3"))
    assert result.status == "abstained" and "5.07" not in result.text and result.numbers == []
    errors = [s["error"] for s in result.trace.agent_steps]
    for error in (errors[0], errors[2]):
        assert "the question asks for net sales, and revenue is a different figure for WMT" in error
    assert "look up net_sales" in llm.prompts[1]


def test_net_sales_are_not_given_as_revenue_either(run):
    result, _ = run("How fast did Walmart's revenue grow in fiscal 2025?",
                    look("WMT", "net_sales", "FY2025"), act("clarify", question="Which year?"))
    assert "asks for revenue, and net_sales is a different figure for WMT: look up revenue" in (
        result.trace.agent_steps[0]["error"])


def test_costcos_revenue_is_not_used_and_the_agent_may_abstain(run):
    wrong = finish("Net sales grew 8.2% [r3].", "r3")
    result, _ = run(COSTCO, look("COST", "net_sales", "FY2025"), look("COST", "revenue", "FY2024"),
                    look("COST", "revenue", "FY2025"), wrong, wrong)
    assert result.status == "abstained" and result.numbers == []
    errors = [s["error"] for s in result.trace.agent_steps]
    assert "is not given in its place" in errors[0]
    assert all("revenue is a different figure for COST" in e for e in errors[1:3])


def test_costcos_growth_may_be_cited_from_the_filing_text(run):
    result, _ = run(COSTCO, look("COST", "net_sales", "FY2025"),
                    act("search_filings", query="Costco net sales increased", companies=["COST"]),
                    finish("Net sales increased 8% [p1].", "p1"))
    assert result.status == "answered" and result.citations == ["[COST-10K-2025 · Item 7]"]
    assert result.numbers == []


@pytest.mark.parametrize("question, company", [
    ("How fast did Apple's net sales grow in fiscal 2025?", "AAPL"),    # one line, two names
    ("How fast did Walmart's revenue grow in fiscal 2025?", "WMT"),
    ("What was the difference between Walmart's net sales and total revenue in fiscal 2025?", "WMT"),
    ("How fast did Walmart's sales and revenues grow in fiscal 2025?", "WMT"),
])
def test_revenue_is_allowed_where_it_is_asked_for_or_is_the_same_line(run, question, company):
    result, _ = run(question, look(company, "revenue", "FY2025"), act("clarify", question="Which year?"))
    assert result.trace.agent_steps[0]["error"] is None


# ---- a metric that was asked for and never looked up is recorded ----


@pytest.mark.parametrize("question, metric, missing", [
    ("What was the difference between Walmart's net sales and total revenue in fiscal 2025?",
     "revenue", ["net sales"]),
    ("How fast did Walmart's net income grow in fiscal 2025?", "revenue", ["net income"]),
    ("How fast did Walmart's sales grow in fiscal 2025?", "net_sales", []),   # the same line
    ("How fast did Apple's sales grow in fiscal 2025?", "revenue", []),
])
def test_the_trace_names_metrics_that_were_not_looked_up(run, question, metric, missing):
    company = "AAPL" if "Apple" in question else "WMT"
    figure = {"revenue": "$681.0 billion", "net_sales": "$674.5 billion"}[metric]
    figure = "$416.2 billion" if company == "AAPL" else figure
    result, _ = run(question, look(company, metric, "FY2025"), finish(f"It was {figure} [r1].", "r1"))
    assert result.status == "answered"
    assert result.trace.as_dict()["agent_steps"][-1]["metrics_not_looked_up"] == missing
