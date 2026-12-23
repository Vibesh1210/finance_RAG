"""The reviewed registry file (fixtures/metric_mappings.yaml), loaded as it is into the test
database: companies that tag a line differently from the default. Figures and tags are from the
companies' own annual reports; each test failed before its row was added."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from us_rag.query.metrics import MetricResult, metric_value, seed_metric_mappings
from us_rag.query.numbers import answer_metric
from us_rag.query.router import RouteDecision

AS_OF = date(2026, 3, 1)
YEARS = {"CAT": (date(2025, 1, 1), date(2025, 12, 31)),
         "WMT": (date(2024, 2, 1), date(2025, 1, 31)),
         "NVDA": (date(2024, 1, 29), date(2025, 1, 26))}


@pytest.fixture
def filing(conn, company_id):
    """filing(ticker, accession, {tag: value}) stores one FY2025 annual report."""
    seed_metric_mappings(conn, commit=False)

    def store(ticker, accession, values):
        start, end = YEARS[ticker]
        known = datetime(2026, 2, 13, tzinfo=timezone.utc)
        conn.execute(
            "INSERT INTO fiscal_calendars (company_id, fiscal_year, fiscal_period, period_start,"
            " period_end) VALUES (%s, 2025, 'FY', %s, %s)"
            " ON CONFLICT (company_id, fiscal_year, fiscal_period) DO UPDATE"
            " SET period_start = EXCLUDED.period_start, period_end = EXCLUDED.period_end",
            (company_id(ticker), start, end))
        conn.execute(
            "INSERT INTO documents (accession, company_id, form, filed_date, acceptance_datetime)"
            " VALUES (%s, %s, '10-K', %s, %s)", (accession, company_id(ticker), known.date(), known))
        for tag, value in values.items():
            conn.execute(
                "INSERT INTO facts (company_id, concept, value, unit, period_start, period_end,"
                " period_kind, knowledge_time, accession, source)"
                " VALUES (%s, %s, %s, 'USD', %s, %s, 'duration', %s, %s, '10-K')",
                (company_id(ticker), tag, Decimal(value), start, end, known, accession))

    return store


@pytest.mark.parametrize("ticker, accession, metric, values, expected", [
    # the default tag exists too, for a small part of the costs: 49 million
    ("CAT", "0000018230-26-000008", "cost_of_revenue",
     {"CostOfGoodsAndServicesSold": 49_000_000, "CostOfRevenue": 44_752_000_000}, 44_752_000_000),
    ("CAT", "0000018230-26-000008", "net_income",
     {"ProfitLoss": 8_882_000_000, "NetIncomeLossAttributableToNoncontrollingInterest": -2_000_000,
      "NetIncomeLossAvailableToCommonStockholdersBasic": 8_884_000_000}, 8_884_000_000),
    ("WMT", "0000104169-25-000021", "cost_of_revenue",
     {"CostOfRevenue": 511_753_000_000}, 511_753_000_000),
    ("NVDA", "0001045810-25-000023", "cost_of_revenue",
     {"CostOfRevenue": 32_639_000_000}, 32_639_000_000),
])
def test_a_company_that_tags_the_line_differently(conn, filing, ticker, accession, metric, values,
                                                  expected):
    filing(ticker, accession, values)
    result = metric_value(conn, ticker, metric, "FY2025", as_of=AS_OF)
    assert isinstance(result, MetricResult), result
    assert (result.value, result.citation.accession) == (expected, accession)


def test_the_caterpillar_question(conn, filing):
    filing("CAT", "0000018230-26-000008",
           {"CostOfGoodsAndServicesSold": 49_000_000, "CostOfRevenue": 44_752_000_000})
    answer = answer_metric(conn, "What was Caterpillar's cost of revenue for fiscal 2025?",
                           RouteDecision("metric", 0.85, ["CAT"]), AS_OF).answer
    assert answer.status == "answered" and "$44,752 million" in answer.text
