"""The HTTP API on stand-in models: request rules, statuses, errors, health, no leaks."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date

import psycopg
import pytest
import yaml
from fastapi.testclient import TestClient

import us_rag.serve.api as api
from us_rag.configurations import ConfigurationError, load_configurations
from us_rag.db import database_url_ro
from us_rag.env import repo_root
from us_rag.models.base import (
    Health,
    ModelBadReply,
    ModelQuotaExceeded,
    ModelSet,
    ModelTimeout,
    ModelUnavailable,
)
from us_rag.models.stand_in import StandInEmbedder, StandInLLM, StandInReranker
from us_rag.query.types import AskResult
from us_rag.serve.common import LEFT_OUT
from us_rag.settings import Settings, SettingsError
from us_rag.store.chunksets import ChunkSetError
from us_rag.trace import NullTraceWriter, Trace

AS_OF = "2026-03-01"
RISK = "What risks did Apple disclose about its supply chain?"
SECRETS = ("sk-secret", "hunter2", "gpu.internal", "/Users/someone", "Traceback")


class FakeConnection:
    closed = False

    def execute(self, *_):
        return self

    def close(self):
        self.closed = True


def _client(*, models=ModelSet(), connect=FakeConnection, **settings):
    app = api.create_app(Settings(**settings), models, connect, NullTraceWriter())
    return TestClient(app, raise_server_exceptions=False)


def _query(client, **changes):
    return client.post("/query", json={"question": RISK, "as_of": AS_OF} | changes)


@pytest.fixture
def fake_ask(monkeypatch):
    """Replaces ask(): returns the given status, or raises the given error."""
    calls = []

    def install(outcome="answered", *, reason=None, fallback=None):
        def fake(conn, question, **options):
            calls.append({"conn": conn, "question": question, **options})
            if isinstance(outcome, Exception):
                raise outcome
            trace = Trace(question, options["as_of"])
            if fallback:
                trace.fallbacks.append(fallback)
            return AskResult(outcome, "narrative", "text", ["[A · Item 7]"], reason, trace)

        monkeypatch.setattr(api, "ask", fake)
        return calls

    return install


# ---- the request ----


def test_the_date_is_required(fake_ask):
    calls = fake_ask()
    reply = _client().post("/query", json={"question": RISK})
    assert reply.status_code == 422
    assert reply.json()["error"] == "invalid_request"
    assert "as_of is required" in reply.json()["detail"] and "YYYY-MM-DD" in reply.json()["detail"]
    assert calls == []


@pytest.mark.parametrize("bad", ["", "today", "03/01/2026", "2026-02-30", "2026-3-1",
                                 "2026-03-01T00:00:00", "20260301", 20260301, 1.5, None, True])
def test_a_malformed_date_is_refused_and_never_guessed(fake_ask, bad):
    calls = fake_ask()
    reply = _query(_client(), as_of=bad)
    assert reply.status_code == 422 and "as_of" in reply.json()["detail"]
    assert "YYYY-MM-DD" in reply.json()["detail"]
    assert calls == []


@pytest.mark.parametrize("changes", [
    {"question": ""}, {"question": "   "}, {"question": "x" * 2001}, {"question": "a\x00b"},
    {"question": 7}, {"config": "today"}, {"configuration": "x" * 101}])
def test_other_bad_requests_are_client_errors(fake_ask, changes):
    calls = fake_ask()
    reply = _query(_client(), **changes)
    assert reply.status_code == 422 and next(iter(changes)) in reply.json()["detail"]
    assert calls == []


def test_a_body_that_is_not_json_or_not_text_is_a_client_error(fake_ask):
    fake_ask()
    client = _client()
    headers = {"content-type": "application/json"}
    assert "not valid JSON" in client.post("/query", content="{", headers=headers).json()["detail"]
    half_character = '{"question": "\\ud800", "as_of": "2026-03-01"}'
    assert client.post("/query", content=half_character, headers=headers).status_code == 422
    for body in ("[" * 60_000, b'{"question": "\xff", "as_of": "2026-03-01"}'):
        reply = client.post("/query", content=body, headers=headers)
        assert reply.status_code == 400 and reply.json()["error"] == "invalid_request"


def test_the_request_size_is_bounded_with_and_without_a_declared_length(fake_ask):
    calls = fake_ask()
    client, headers = _client(), {"content-type": "application/json"}
    too_big = b"x" * (api.MAX_BODY_BYTES + 1)
    for content in (too_big, iter([too_big[:40_000], too_big[40_000:]])):
        reply = client.post("/query", content=content, headers=headers)
        assert reply.status_code == 413 and reply.json()["error"] == "request_too_large"
    assert calls == []
    assert _query(client, question="\N{GRINNING FACE}" * 2000).status_code == 200


# ---- the reply ----


@pytest.mark.parametrize("status", ["answered", "abstained", "refused", "clarify"])
def test_all_four_statuses_are_successful_replies(fake_ask, status):
    calls = fake_ask(status, reason="why")
    reply = _query(_client())
    assert reply.status_code == 200
    body = reply.json()
    assert (body["status"], body["reason"], body["trace"]) == (status, "why", None)
    assert body["citations"] == ["[A · Item 7]"] and body["trace_id"]
    (call,) = calls
    assert call["as_of"] == date(2026, 3, 1) and call["configuration"].name == "today"
    assert call["conn"].closed


def test_the_trace_is_included_only_when_asked_for(fake_ask):
    fake_ask(fallback="generate: written -> passages (gemma at http://u:hunter2@gpu.internal:1: "
                      "key sk-secret refused, see /Users/someone/log.txt)")
    client = _client(llm_api_key="sk-secret")
    assert _query(client).json()["trace"] is None
    reply = _query(client, include_trace=True)
    trace = reply.json()["trace"]
    assert trace["question"] == RISK and trace["trace_id"] == reply.json()["trace_id"]
    assert trace["fallbacks"][0].startswith("generate: written -> passages")
    assert not [secret for secret in SECRETS if secret in reply.text]


def test_an_unknown_configuration_lists_the_valid_names(fake_ask):
    calls = fake_ask()
    client = _client()
    reply = _query(client, configuration="nope")
    assert reply.status_code == 400 and reply.json()["error"] == "bad_configuration"
    assert all(name in reply.json()["detail"] for name in load_configurations())
    assert calls == []
    assert _query(client, configuration="passages_only").status_code == 200
    assert calls[0]["configuration"].name == "passages_only"


def test_an_unknown_default_configuration_stops_the_start():
    with pytest.raises(ConfigurationError, match="RAG_CONFIGURATION"):
        _client(configuration="nope")


def _with_llm(conn, replies, configuration, **changes):
    class KeptOpen:  # the test's uncommitted rows are visible on this one connection only
        close = staticmethod(lambda: None)
        __getattr__ = staticmethod(lambda name: getattr(conn, name))

    client = _client(models=ModelSet(embedder=StandInEmbedder(), llm=StandInLLM(replies)),
                     connect=KeptOpen, agent_enabled=True)
    return _query(client, configuration=configuration, include_trace=True, **changes)


TYPED = "$999 billion"  # as written: "999" alone is sometimes in a random trace ID


def test_a_rejected_draft_is_not_in_the_trace_of_the_reply(conn, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk", accession="A-1")
    reply = _with_llm(conn, ["It lost $999 billion [p1].", "Supply is a risk [p1]."], "today")
    body = reply.json()
    assert body["status"] == "answered" and TYPED not in reply.text
    trace = body["trace"]
    assert [call["reply"] for call in trace["llm_calls"]] == [LEFT_OUT] * 2
    assert [c["ok"] for c in trace["checks"]] == [False, True]
    assert trace["checks"][0]["failures"] == [{"kind": "number", "detail": LEFT_OUT}]
    assert trace["outcome"]["text"] == body["text"] and trace["llm_calls"][0]["purpose"] == "generate"


def test_what_the_agent_typed_is_not_in_the_trace_of_the_reply(conn, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk", accession="A-1")
    act = [{"action": "lookup_metric", "company": "lost $999 billion", "metric": "revenue", "period": "FY2025"},
           {"action": "search_filings", "query": "a loss of $999 billion", "companies": ["AAPL"]},
           {"action": "finish", "answer": "It lost $999 billion [p1].", "citations": ["p1"]},
           {"action": "clarify", "question": "Is it $999 billion?"}]
    reply = _with_llm(conn, [json.dumps(a) for a in act], "with_agent",
                      question="Why did Apple's gross margin change in fiscal 2025?")
    steps = reply.json()["trace"]["agent_steps"]
    assert reply.json()["status"] == "clarify" and TYPED not in reply.text
    assert [s["action"] for s in steps] == ["lookup_metric", "search_filings", "finish", "clarify"]
    assert steps[2]["error"] == "check failed: number" and steps[1]["result_ids"] == ["p1"]


def test_what_a_model_router_wrote_is_not_in_the_trace_of_the_reply(conn, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk", accession="A-1")
    route = json.dumps({"route": "narrative", "confidence": 0.9, "reason": f"it lost {TYPED} \ud800"})
    reply = _with_llm(conn, [route, "Supply is a risk [p1]."], "with_model_router")
    assert reply.status_code == 200 and TYPED not in reply.text
    assert reply.json()["trace"]["routing"]["reason"] == LEFT_OUT
    assert reply.json()["trace"]["routing"]["route"] == "narrative"


@pytest.mark.parametrize("include_trace", [True, False])
@pytest.mark.parametrize("odd", ["\ud800", "\udfff", "\x00"])
def test_a_character_that_cannot_be_sent_does_not_fail_the_reply(fake_ask, odd, include_trace):
    fake_ask(reason=f"why{odd}", fallback=f"rewrite: a{odd}b")
    asked = api.ask

    def with_odd_text(*args, **options):
        result = asked(*args, **options)
        result.trace.routing = {"route": "narrative", "tickers": [f"x{odd}"], f"key{odd}": 1}
        return replace(result, text=f"text{odd}", citations=[f"[A{odd}]"])

    api.ask = with_odd_text  # fake_ask's monkeypatch puts the real one back
    reply = _query(_client(), include_trace=include_trace)
    assert reply.status_code == 200, reply.text
    shown = "\x00" if odd == "\x00" else "\ufffd"
    body = reply.json()
    assert (body["text"], body["reason"], body["citations"]) == (
        f"text{shown}", f"why{shown}", [f"[A{shown}]"])
    if include_trace:
        assert body["trace"]["fallbacks"] == [f"rewrite: a{shown}b"]
        assert body["trace"]["routing"]["tickers"] == [f"x{shown}"]


def test_a_draft_with_half_a_character_does_not_fail_the_reply(conn, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk", accession="A-1")
    reply = _with_llm(conn, ["Supply \ud800 is a risk [p1]."], "today")
    assert reply.status_code == 200 and "Supply \ufffd is a risk" in reply.json()["text"]


def test_the_reason_says_when_only_the_weaker_check_ran(conn, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk", accession="A-1")
    answer = "Supply is a risk [p1]."
    reply = _with_llm(conn, [answer, "not json"], "with_groundedness")
    assert (reply.json()["status"], reply.json()["reason"]) == ("answered", "groundedness_not_checked")
    good = json.dumps({"claims": [{"claim": "Supply is a risk", "supported": True, "passage": "p1"}]})
    assert _with_llm(conn, [answer, good], "with_groundedness").json()["reason"] is None


# ---- failures ----

ADDRESS = "http://u:hunter2@gpu.internal:8001"


@pytest.mark.parametrize("error, status, code, says", [
    (ModelUnavailable("bge-m3", ADDRESS, "key sk-secret"), 503, "model_unavailable", "bge-m3"),
    (ModelTimeout("gemma", ADDRESS, "x"), 503, "model_unavailable", "time limit"),
    (ModelQuotaExceeded("gemini", ADDRESS, "x"), 503, "model_unavailable", "usage limit"),
    (ModelBadReply("gemma", ADDRESS, "x"), 503, "model_unavailable", "cannot be used"),
    (ChunkSetError("no chunk set 'small'; build it with `make index SET=small`"), 503,
     "not_ready", "make index SET=small"),
    (psycopg.OperationalError(f"connection to {ADDRESS} failed"), 503, "database_unavailable",
     "database"),
    (RuntimeError(f"{ADDRESS} sk-secret /Users/someone/x.py"), 500, "internal_error", "server log"),
    (NotImplementedError("engineer X: /Users/someone/x.py"), 500, "internal_error", "server log"),
])
def test_failures_name_the_part_and_leak_nothing(fake_ask, error, status, code, says):
    calls = fake_ask(error)
    reply = _query(_client(llm_api_key="sk-secret"))
    assert reply.status_code == status and reply.json()["error"] == code
    assert says in reply.json()["detail"]
    assert not [secret for secret in SECRETS if secret in reply.text]
    assert calls[0]["conn"].closed


def test_an_unreachable_database_is_503():
    def refuse():
        raise psycopg.OperationalError("password authentication failed for hunter2")

    client = _client(connect=refuse)
    reply = _query(client)
    assert reply.status_code == 503 and reply.json()["error"] == "database_unavailable"
    assert "hunter2" not in reply.text
    assert client.get("/health").json() == {"database": False, "models": []}


# ---- health ----


def test_health_reports_each_configured_model_and_runs_none():
    class Broken(StandInLLM):
        def health(self):
            raise RuntimeError("sk-secret")

    class Down(StandInReranker):
        def health(self):
            return Health(self.name, ADDRESS, False, f"HTTP 500: <html>{ADDRESS} oops")

    embedder, llm = StandInEmbedder(), Broken()
    client = _client(models=ModelSet(embedder=embedder, reranker=Down(), llm=llm, judge=llm))
    reply = client.get("/health")
    assert reply.status_code == 200 and reply.json()["database"] is True
    assert [(m["role"], m["ok"]) for m in reply.json()["models"]] == [
        ("embedder", True), ("reranker", False), ("llm", False)]
    assert reply.json()["models"][1]["detail"] == "HTTP 500"  # not what the server wrote
    assert not [secret for secret in SECRETS if secret in reply.text]
    assert embedder.calls == [] and llm.prompts == []


# ---- starting ----


@pytest.fixture
def started(monkeypatch):
    seen = {}
    monkeypatch.setattr(api, "load_env", lambda: None)
    monkeypatch.setattr(api, "create_app", lambda: "app")
    monkeypatch.setattr(api.uvicorn, "run", lambda app, **options: seen.update(options))
    monkeypatch.delenv("API_HOST", raising=False)
    monkeypatch.delenv("API_PORT", raising=False)
    return seen


def test_the_server_listens_on_this_machine_only_by_default(started, monkeypatch):
    api.main()
    assert started == {"host": "127.0.0.1", "port": 8000}
    monkeypatch.setenv("API_HOST", "0.0.0.0")
    monkeypatch.setenv("API_PORT", "8123")
    api.main()
    assert started == {"host": "0.0.0.0", "port": 8123}
    monkeypatch.setenv("API_PORT", "many")
    with pytest.raises(SettingsError, match="API_PORT"):
        api.main()


def test_compose_publishes_the_api_on_this_machine_only_and_leaves_the_database_alone():
    services = yaml.safe_load((repo_root() / "docker-compose.yml").read_text())["services"]
    api_service, db = services["api"], services["db"]
    assert all(port.startswith("127.0.0.1:") for port in api_service["ports"])
    assert api_service["profiles"] == ["api"] and "profiles" not in db  # `make up`: only db
    assert "DATABASE_URL" not in api_service["environment"]  # the owner's address
    assert "usrag_ro:" in api_service["environment"]["DATABASE_URL_RO"]
    assert (db["container_name"], db["ports"]) == ("us_rag_db", ["127.0.0.1:5433:5432"])
    assert "db_data:/var/lib/postgresql/data" in db["volumes"]


# ---- with the real database and the real ask() ----


@pytest.fixture
def read_only_url(db_url, monkeypatch):
    """The API's own default connection, pointed at the test database."""
    url = f"{database_url_ro().rsplit('/', 1)[0]}/{db_url.rsplit('/', 1)[1]}"
    monkeypatch.setenv("DATABASE_URL_RO", url)
    return url


def _real_client(models):
    return TestClient(api.create_app(Settings(), models, writer=NullTraceWriter()),
                      raise_server_exceptions=False)


def test_the_default_connection_cannot_write(read_only_url, fake_ask, monkeypatch):
    seen = []

    def write(conn, question, **options):
        for statement in ("INSERT INTO companies (cik, name) VALUES ('0', 'x')",
                          "UPDATE documents SET form = 'x'", "CREATE TABLE public.x (a int)"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(statement)
            conn.rollback()
        seen.append(conn.execute("SELECT current_user").fetchone()[0])
        return AskResult("refused", "x", "", [], None, Trace(question, options["as_of"]))

    monkeypatch.setattr(api, "ask", write)
    assert _query(_real_client(ModelSet())).status_code == 200
    assert seen == ["usrag_ro"]


def test_a_refusal_goes_through_the_real_pipeline_without_a_model(read_only_url):
    reply = _query(_real_client(ModelSet()), question="What is Apple's CUSIP number?")
    assert reply.status_code == 200 and reply.json()["status"] == "refused"


def test_an_embedder_that_is_down_is_named_and_numbers_do_not_need_it(read_only_url):
    down = StandInEmbedder(identity="BAAI/bge-m3/in-process/2048/normalized",  # set `standard`
                           error=ModelUnavailable("bge-m3", ADDRESS, "tunnel closed"))
    client = _real_client(ModelSet(embedder=down))
    reply = _query(client)
    assert reply.status_code == 503 and "bge-m3" in reply.json()["detail"]
    assert "gpu.internal" not in reply.text
    number = _query(client, question="What was Apple's revenue for fiscal year 2025?")
    assert number.status_code == 200 and number.json()["route"] == "metric"


def test_an_llm_that_is_down_gives_the_passages_and_says_why(conn, stand_in_chunks):
    stand_in_chunks("AAPL", "Item 1A", "supply chain risk", accession="A-1")

    class KeptOpen:  # the test's uncommitted rows are visible on this one connection only
        close = staticmethod(lambda: None)
        __getattr__ = staticmethod(lambda name: getattr(conn, name))

    llm = StandInLLM([ModelUnavailable("gemma", ADDRESS, "tunnel closed sk-secret")])
    client = _client(models=ModelSet(embedder=StandInEmbedder(), llm=llm), connect=KeptOpen,
                     llm_api_key="sk-secret")
    reply = _query(client, include_trace=True)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert (body["status"], body["reason"]) == ("answered", "no_llm")
    assert body["citations"] == ["[A-1 · Item 1A]"]
    assert "gemma" in body["trace"]["fallbacks"][0]
    assert not [secret for secret in SECRETS if secret in reply.text]
