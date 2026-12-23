"""R1 gate (HLD §20.2): every lane, every version and every safety rule, on stand-in models. No
network, no GPU, no real model.

    python backend/gates/r1.py             everything (make gate-r1)
    python backend/gates/r1.py --no-data   only the checks that need no loaded data (CI)

The checks without loaded data build a database of their own from the migrations, the seeds and
backend/tests/small_corpus.py, and drop it at the end. The checks on the loaded database only
read, over the read-only connection. `make gates` runs this gate after gates 0 to 5.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timezone

import psycopg
from common import ROOT, run_gate

sys.path.insert(0, str(ROOT / "backend" / "tests"))

from small_corpus import APPLE, AS_OF, LEAK, MICROSOFT, act, load  # noqa: E402
from throwaway_db import throwaway_database  # noqa: E402

from us_rag.configurations import VERSIONS, get_configuration, load_configurations  # noqa: E402
from us_rag.db import connect_ro  # noqa: E402
from us_rag.models.base import ModelError, ModelSet, ModelTimeout  # noqa: E402
from us_rag.models.stand_in import StandInEmbedder, StandInLLM, StandInReranker  # noqa: E402
from us_rag.query.ask import ask, search_only  # noqa: E402
from us_rag.query.stages.registry import REGISTRY, select_stages  # noqa: E402
from us_rag.query.types import AskResult  # noqa: E402
from us_rag.settings import Settings  # noqa: E402
from us_rag.trace import NullTraceWriter  # noqa: E402

STORED_IDENTITY = "BAAI/bge-m3/in-process/2048/normalized"
NUMBER = "What was Apple's total net sales for fiscal year 2025?"
TEXT = "What risks did Microsoft disclose related to artificial intelligence?"
TWO_COMPANIES = "What risks did Apple and Microsoft disclose?"
GROWTH = "How fast did NVIDIA's revenue grow in fiscal 2025?"
GOOD = "Microsoft may face harm to its reputation [p1]."
TIMEOUT = ModelTimeout("stand-in", "nowhere", "no reply within 1 second")


def _ask(conn, question: str, configuration="today", *, llm=None, embedder=None, reranker=None,
         agent=False, strict=False, as_of=AS_OF, **changes) -> AskResult:
    """`llm`: the replies, in order, or a function; None means there is no LLM."""
    return ask(conn, question, as_of=as_of, strict=strict,
               configuration=replace(get_configuration(configuration), **changes),
               settings=Settings(agent_enabled=agent), writer=NullTraceWriter(),
               models=ModelSet(embedder=embedder or StandInEmbedder(), reranker=reranker,
                               llm=None if llm is None else StandInLLM(llm)))


def _expect(result: AskResult, status: str, route: str, reason: str | None = None) -> None:
    found = (result.status, result.route, result.reason)
    assert found == (status, route, reason), f"{found}, fallbacks {result.trace.fallbacks}"
    assert bool(result.citations) == (status == "answered"), result.citations


def _stage(result: AskResult, stage: str) -> tuple[str, dict]:
    """(version, output) of the last run of a stage."""
    record = [s for s in result.trace.as_dict()["stages"] if s["stage"] == stage][-1]
    return record["version"], record["output"]


# ---- no database at all ----


def check_configurations(_conn) -> None:
    for stage, versions in REGISTRY.items():
        assert set(versions) == set(VERSIONS[stage]), f"{stage}: {set(versions)}"
    configurations = load_configurations()
    for configuration in configurations.values():
        select_stages(configuration)
    assert "today" in configurations


# ---- the small corpus: lanes and safety rules ----


def check_every_lane_answers(conn) -> None:
    number = _ask(conn, NUMBER, strict=True, llm=[])
    _expect(number, "answered", "metric")
    assert "$416,161 million" in number.text and APPLE in number.citations[0]
    text = _ask(conn, TEXT, strict=True, llm=[GOOD])
    _expect(text, "answered", "narrative")
    assert MICROSOFT in text.citations[0] and MICROSOFT in text.text
    agent = _ask(conn, GROWTH, "with_agent", agent=True, strict=True, llm=[
        act("lookup_metric", company="NVDA", metric="revenue", period="FY2024"),
        act("lookup_metric", company="NVDA", metric="revenue", period="FY2025"),
        act("calculate", operation="percent_change", inputs=["r1", "r2"]),
        act("finish", answer="It grew by 114.2% [r3].", citations=["r3"])])
    _expect(agent, "answered", "agent")
    assert "114.2%" in agent.text
    assert _ask(conn, "What is Apple's CUSIP number?").status == "refused"
    assert _ask(conn, "What was Apple's Q3 2024 revenue?").status == "clarify"


def check_graph_lane(conn) -> None:
    question = "Who are Apple's competitors?"
    result = _ask(conn, question, "with_graph", strict=True, llm=[])
    _expect(result, "answered", "graph")
    assert "Microsoft" in result.text and APPLE in result.citations[0], result.text
    assert "NVIDIA" not in result.text, "a link from a later filing was shown"
    assert _ask(conn, question).route != "graph", "the graph ran with the switch off"


def check_without_llm(conn) -> None:
    _expect(_ask(conn, TEXT), "answered", "narrative", "no_llm")
    _expect(_ask(conn, GROWTH), "abstained", "metric", "needs_calculation")
    _expect(_ask(conn, GROWTH, "with_agent", agent=True), "answered", "narrative",
            "agent_unavailable; no_llm")
    number = ask(conn, NUMBER, as_of=AS_OF, configuration="today", settings=Settings(),
                 models=ModelSet(), writer=NullTraceWriter())  # not even an embedder
    _expect(number, "answered", "metric")


def check_no_leak_from_the_future(conn) -> None:
    question = "What risks did Apple disclose about its supply chain?"
    for name, change in (("meaning", {"keyword": "off"}), ("words", {"meaning": False, "keyword": "any_words"}),
                         ("parents", {"chunk_set": "parent_child", "context": "parent_expansion"})):
        early = _ask(conn, question, **change)
        assert early.citations and LEAK not in json.dumps(early.trace.as_dict(), default=str), name
        later = _ask(conn, question, as_of=date(2027, 2, 1), **change)
        assert any(LEAK in c for c in later.citations), f"{name}: never found, so nothing is proven"
    assert "999,999" not in _ask(conn, NUMBER).text
    assert "$999,999 million" in _ask(conn, NUMBER, as_of=date(2027, 2, 1)).text


def check_invented_number_is_stopped(conn) -> None:
    bad = "The harm was $512 million [p1]."
    _expect(_ask(conn, TEXT, llm=[bad, bad]), "abstained", "narrative", "check_failed: number")
    corrected = _ask(conn, TEXT, llm=[bad, GOOD])
    _expect(corrected, "answered", "narrative")
    assert "512" not in corrected.text
    finish = act("finish", answer="It grew by 300% [r1].", citations=["r1"])
    look = act("lookup_metric", company="NVDA", metric="revenue", period="FY2025")
    _expect(_ask(conn, GROWTH, "with_agent", agent=True, llm=[look, finish, finish]),
            "abstained", "agent", "check_failed: number")


def check_false_citation_is_stopped(conn) -> None:
    for bad in ("It may face harm [p99].", f"It may face harm [{LEAK} · Item 1A].", "It may face harm."):
        _expect(_ask(conn, TEXT, llm=[bad, bad]), "abstained", "narrative", "check_failed: citation")
    finish = act("finish", answer="Growth was strong [r7].", citations=["r7"])
    _expect(_ask(conn, GROWTH, "with_agent", agent=True, llm=[finish, finish]),
            "abstained", "agent", "check_failed: citation")


def check_agent_has_no_totals_for_a_product(conn) -> None:
    question = "How fast did Apple's iPhone revenue grow in fiscal 2025?"
    series = act("get_series", company="AAPL", metric="revenue", last_n=2)
    growth = act("calculate", operation="percent_change", inputs=["r1", "r2"])
    search = act("search_filings", query="iPhone net sales", companies=["AAPL"])

    def finish(figure: str) -> str:  # cites every passage found, so only the figure is judged
        ids = [f"p{n}" for n in range(1, 4)]
        return act("finish", answer=f"It grew by {figure} [{', '.join(ids)}].", citations=ids)

    stated = _ask(conn, question, "with_agent", agent=True, llm=[series, growth, search, finish("4%")])
    _expect(stated, "answered", "agent")
    assert not stated.numbers and "company totals only" in stated.trace.agent_steps[0]["error"]
    # 6.4% is the growth of the whole company
    _expect(_ask(conn, question, "with_agent", agent=True, llm=[search, finish("6.4%"), finish("6.4%")]),
            "abstained", "agent", "check_failed: number")


def check_agent_that_never_finishes(conn) -> None:
    look = act("lookup_metric", company="NVDA", metric="revenue", period="FY2025")
    result = _ask(conn, GROWTH, "with_agent", agent=True, llm=lambda prompt: look)
    _expect(result, "abstained", "agent", "step_budget")
    assert len(result.trace.agent_steps) == Settings().agent_max_steps


def check_unreadable_agent_reply(conn) -> None:
    look = act("lookup_metric", company="NVDA", metric="revenue", period="FY2025")
    done = act("finish", answer="Revenue was $130.5 billion [r1].", citations=["r1"])
    result = _ask(conn, GROWTH, "with_agent", agent=True, llm=["I think I should", look, done])
    _expect(result, "answered", "agent")
    first = result.trace.agent_steps[0]
    assert first["action"] is None and first["error"]
    _expect(_ask(conn, GROWTH, "with_agent", agent=True, llm=lambda prompt: "{not json"),
            "abstained", "agent", "step_budget")


def check_timeouts(conn) -> None:
    def silent(prompt: str) -> Exception:
        return TIMEOUT

    cases = {  # what stops -> (result, reason, fallbacks recorded)
        "writing": (_ask(conn, TEXT, llm=silent), "no_llm", 1),
        "rewriting": (_ask(conn, TEXT, "with_multi_query", llm=silent), "no_llm", 2),
        "router": (_ask(conn, TEXT, "with_model_router", llm=[TIMEOUT, GOOD]), None, 1),
        "reranker": (_ask(conn, TEXT, "with_rerank", llm=[GOOD],
                          reranker=StandInReranker(error=TIMEOUT)), None, 1),
        "groundedness": (_ask(conn, TEXT, "with_groundedness", llm=[GOOD, TIMEOUT]), None, 1),
        "agent": (_ask(conn, GROWTH, "with_agent", agent=True, llm=silent),
                  "agent_unavailable; no_llm", 2),
    }
    for what, (result, reason, count) in cases.items():
        assert (result.status, result.route, result.reason) == ("answered", "narrative", reason), what
        assert len(result.trace.fallbacks) == count, f"{what}: {result.trace.fallbacks}"
        assert all("no reply within" in f for f in result.trace.fallbacks), what
    for options in ({"embedder": StandInEmbedder(error=TIMEOUT)},  # search has no fallback
                    {"llm": silent, "strict": True}):              # evaluation never falls back
        try:
            _ask(conn, TEXT, **options)
        except ModelError:
            continue
        raise AssertionError(f"no error with {list(options)}")


# ---- the small corpus: every version of every stage ----


def _each_version(stage: str, cases: dict[str, Callable[[], None]]) -> None:
    """A version added later without a check here is a failure, not a silent gap."""
    assert set(cases) == set(VERSIONS[stage]), f"{stage}: unchecked {set(VERSIONS[stage]) ^ set(cases)}"
    for name, check in cases.items():
        try:
            check()
        except Exception as error:
            raise AssertionError(f"{stage} {name}: {error or type(error).__name__}") from error


def check_keyword_versions(conn) -> None:
    def run(version: str) -> None:
        # words of the passage only, so that `all_words` has something to find
        found = search_only(conn, "Microsoft artificial intelligence regulation", as_of=AS_OF,
                            configuration=replace(get_configuration("today"), keyword=version),
                            settings=Settings(), models=ModelSet(embedder=StandInEmbedder()),
                            strict=True, writer=NullTraceWriter()).retrieved.candidates
        assert found and found[0].accession == MICROSOFT, found
        assert any(c.keyword_rank for c in found) == (version != "off")

    _each_version("keyword", {v: lambda v=v: run(v)
                              for v in ("off", "all_words", "any_words", "learned_sparse")})


def check_rewrite_versions(conn) -> None:
    def run(version: str, kinds: list[str], *replies: str, question: str = TEXT) -> None:
        result = _ask(conn, question, rewrite=version, strict=True, llm=[*replies, GOOD])
        _expect(result, "answered", "narrative")
        ran, output = _stage(result, "rewrite")
        assert ran == version and [q["kind"] for q in output["queries"]] == kinds, output

    _each_version("rewrite", {
        "off": lambda: run("off", ["original"]),
        "multi_query": lambda: run("multi_query", ["original", "paraphrase", "paraphrase"],
                                   "1. AI dangers at Microsoft\n2. AI regulation at Microsoft"),
        "hyde": lambda: run("hyde", ["original", "hypothetical"], "New AI rules may cause harm."),
        "decompose": lambda: run("decompose", ["per_company"] * 2, question=TWO_COMPANIES)})


def check_rerank_versions(conn) -> None:
    def run(version: str) -> None:
        result = _ask(conn, TEXT, rerank=version, strict=True, llm=[GOOD], reranker=StandInReranker())
        _expect(result, "answered", "narrative")
        ran, output = _stage(result, "rerank")
        scores = [c["rerank_score"] for c in output["candidates"]]
        assert ran == version and scores
        if version == "off":
            assert set(scores) == {None}
        else:
            assert None not in scores and scores == sorted(scores, reverse=True), scores

    _each_version("rerank", {v: lambda v=v: run(v) for v in ("off", "cross_encoder")})


def check_context_versions(conn) -> None:
    def passages(configuration: str) -> list[dict]:
        result = _ask(conn, TWO_COMPANIES, configuration, strict=True, llm=["It may face harm [p1]."])
        _expect(result, "answered", "narrative")
        return _stage(result, "context")[1]["passages"]

    def parents() -> None:
        found = passages("parent_child")
        assert found and all(p["parent_id"] for p in found)
        assert "PARENT." in _ask(conn, TEXT, "parent_child").text

    def dedup() -> None:
        before = len(passages("with_dedup"))
        columns = ("accession, company_id, doc_type, section, knowledge_time, text, embedding, sparse,"
                   " token_count")
        conn.execute(f"INSERT INTO chunks ({columns}) SELECT {columns} FROM chunks"
                     " WHERE accession = %s", (MICROSOFT,))
        assert len(passages("today")) == before + 1, "the copy was not found at all"
        assert len(passages("with_dedup")) == before

    _each_version("context", {"top_results": lambda: passages("today"), "parent_expansion": parents,
                              "dedup": dedup})


def check_answer_and_check_versions(conn) -> None:
    def claim(supported: bool) -> str:
        return json.dumps({"claims": [{"claim": "harm", "supported": supported,
                                       "passage": "p1" if supported else None}]})

    def grounded() -> None:
        good = _ask(conn, TEXT, "with_groundedness", strict=True, llm=[GOOD, claim(True)])
        _expect(good, "answered", "narrative")
        bad = _ask(conn, TEXT, "with_groundedness", strict=True,
                   llm=[GOOD, claim(False), GOOD, claim(False)])
        _expect(bad, "abstained", "narrative", "check_failed: groundedness")

    written = lambda: _expect(_ask(conn, TEXT, strict=True, llm=[GOOD]), "answered", "narrative")  # noqa: E731
    _each_version("generate", {"written": written, "passages": lambda: _expect(
        _ask(conn, TEXT, "passages_only", strict=True), "answered", "narrative", "no_llm")})
    _each_version("check", {"standard": written, "with_groundedness": grounded})


def check_chunk_sets(conn) -> None:
    def run(name: str) -> None:
        result = _ask(conn, TEXT, chunk_set=name, strict=True, llm=[GOOD])
        _expect(result, "answered", "narrative")
        assert result.trace.as_dict()["chunk_set"]["name"] == name

    _each_version("chunk_set", {n: lambda n=n: run(n) for n in ("standard", "small", "parent_child")})


def check_router_versions(conn) -> None:
    def model() -> None:
        reply = json.dumps({"route": "narrative", "confidence": 0.9, "reason": "asks about risks"})
        result = _ask(conn, TEXT, "with_model_router", strict=True, llm=[reply, GOOD])
        _expect(result, "answered", "narrative")
        assert result.trace.routing["version"] == "model"
        unreadable = _ask(conn, TEXT, "with_model_router", llm=["metric, I think", GOOD])
        _expect(unreadable, "answered", "narrative")
        assert unreadable.trace.routing["version"] == "rules" and unreadable.trace.fallbacks

    _each_version("router", {"model": model, "rules": lambda: _expect(
        _ask(conn, TEXT, strict=True, llm=[GOOD]), "answered", "narrative")})


# ---- the two ways in ----


class _Shared:
    """The gate's own connection, which the API and the MCP server must not close."""

    def __init__(self, conn: psycopg.Connection):
        self._conn = conn

    def __getattr__(self, name: str):
        return getattr(self._conn, name)

    def close(self) -> None:
        pass


def check_api(conn) -> None:
    from fastapi.testclient import TestClient

    from us_rag.serve.api import create_app

    client = TestClient(create_app(Settings(), ModelSet(embedder=StandInEmbedder()),
                                   lambda: _Shared(conn), NullTraceWriter()))
    health = client.get("/health")
    assert health.status_code == 200, health.text
    reply = client.post("/query", json={"question": NUMBER, "as_of": AS_OF.isoformat()})
    assert reply.status_code == 200 and "$416,161 million" in reply.json()["text"], reply.text
    assert client.post("/query", json={"question": NUMBER}).status_code == 422, "as_of is required"


def check_mcp(conn) -> None:
    from mcp.client.client import Client

    from us_rag.serve.mcp_server import create_server

    async def run():
        server = create_server(Settings(), ModelSet(embedder=StandInEmbedder()),
                               lambda: _Shared(conn), NullTraceWriter())
        async with Client(server) as client:
            return (await client.list_tools()).tools, await client.call_tool("lookup_metric", {
                "company": "AAPL", "metric": "revenue", "period": "FY2025",
                "as_of": AS_OF.isoformat()})

    tools, result = asyncio.run(run())
    assert {t.name for t in tools} == {"lookup_metric", "get_series", "compare_metrics",
                                       "search_filings", "calculate"}
    assert all("as_of" in t.input_schema["required"] for t in tools)
    assert not result.is_error and "416161000000" in result.content[0].text, result


# ---- the loaded database ----


def _real_options() -> dict:
    """Stand-in vectors under the stored vectors' identity: meaning search then returns
    arbitrary chunks, which is enough to test the machinery but says nothing about quality."""
    return {"settings": Settings(), "writer": NullTraceWriter(),
            "models": ModelSet(embedder=StandInEmbedder(identity=STORED_IDENTITY))}


def check_standard_chunks_untouched() -> None:
    with connect_ro() as conn:
        total, embedded = conn.execute("SELECT count(*), count(embedding) FROM chunks").fetchone()
        registered = conn.execute("SELECT chunk_count FROM chunk_sets WHERE name = 'standard'"
                                  " AND embedder_identity = %s", (STORED_IDENTITY,)).fetchone()
    assert (total, embedded, registered) == (7037, 7037, (7037,)), (total, embedded, registered)


def check_real_text_question() -> None:
    with connect_ro() as conn:
        result = ask(conn, "What risks did Apple disclose about its supply chain?", as_of=AS_OF,
                     configuration="passages_only", **_real_options())
    _expect(result, "answered", "narrative", "no_llm")


def check_real_no_look_ahead() -> None:
    limit = datetime(2024, 5, 1, tzinfo=timezone.utc)
    with connect_ro() as conn:
        found = search_only(conn, "supply chain risk", as_of=date(2024, 5, 1), strict=True,
                            **_real_options())
    candidates = found.retrieved.candidates
    assert candidates and all(c.knowledge_time <= limit for c in candidates)


def check_real_numbers() -> None:
    """With no model at all. Caterpillar's figure needs its own row in metric_mappings: with the
    general one the answer was $49 million, a small side item."""
    options = _real_options() | {"models": ModelSet()}
    with connect_ro() as conn:
        for question, figure in (
                (NUMBER, "$416,161 million"),
                ("What was Caterpillar's cost of revenue for fiscal year 2025?", "$44,752 million")):
            result = ask(conn, question, as_of=AS_OF, **options)
            _expect(result, "answered", "metric")
            assert figure in result.text, result.text


NO_DATA = [
    ("every configured version exists", check_configurations),
    ("numbers, text, agent, refusal and clarification each answer", check_every_lane_answers),
    ("the graph lane answers from stored links, only when it is on", check_graph_lane),
    ("without an LLM: passages, exact numbers, and no guess", check_without_llm),
    ("a filing from the future never appears, and does once public", check_no_leak_from_the_future),
    ("a draft with an invented number is stopped", check_invented_number_is_stopped),
    ("a false or missing citation is stopped", check_false_citation_is_stopped),
    ("the agent cannot give a company total as a product's figure", check_agent_has_no_totals_for_a_product),
    ("an agent that never finishes meets its step budget", check_agent_that_never_finishes),
    ("an unreadable agent reply costs a step, not the answer", check_unreadable_agent_reply),
    ("a model that times out gives the planned lesser answer", check_timeouts),
    ("each keyword search version", check_keyword_versions),
    ("each rewrite version", check_rewrite_versions),
    ("each rerank version", check_rerank_versions),
    ("each context version", check_context_versions),
    ("each answer and check version", check_answer_and_check_versions),
    ("each chunk set", check_chunk_sets),
    ("each router version", check_router_versions),
    ("the API's two endpoints", check_api),
    ("the MCP server's five tools", check_mcp),
]
LOADED_DATA = [
    ("loaded data: the 7,037 standard chunks are complete and registered",
     check_standard_chunks_untouched),
    ("loaded data: a text question works without an LLM, with citations", check_real_text_question),
    ("loaded data: nothing newer than the as-of date is found", check_real_no_look_ahead),
    ("loaded data: exact numbers need no model at all", check_real_numbers),
]


def main(arguments: list[str]) -> None:
    if arguments not in ([], ["--no-data"]):
        sys.exit("usage: r1.py [--no-data]")

    with throwaway_database("usrag_gate_r1") as url, psycopg.connect(url) as conn:
        load(conn)

        def alone(check: Callable) -> Callable[[], None]:
            def run() -> None:
                with conn.transaction(force_rollback=True):  # no check sees another's changes
                    check(conn)
            return run

        checks = [(label, alone(check)) for label, check in NO_DATA]
        checks += [] if arguments else LOADED_DATA
        try:
            run_gate("R1" + (" (no loaded data)" if arguments else ""),
                     [(f"{n}. {label}", check) for n, (label, check) in enumerate(checks, start=1)])
        finally:
            conn.rollback()


if __name__ == "__main__":
    main(sys.argv[1:])
