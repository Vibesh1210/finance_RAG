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
from decimal import Decimal

import psycopg
from common import ROOT, run_gate

sys.path.insert(0, str(ROOT / "backend" / "tests"))

from small_corpus import APPLE, AS_OF, LEAK, MICROSOFT, act, load  # noqa: E402
from throwaway_db import throwaway_database  # noqa: E402

from us_rag.agent import loop as agent_loop  # noqa: E402
from us_rag.agent.types import NumberResult, ResultList  # noqa: E402
from us_rag.configurations import VERSIONS, get_configuration, load_configurations  # noqa: E402
from us_rag.db import connect_ro  # noqa: E402
from us_rag.models.base import ModelBadReply, ModelError, ModelSet, ModelTimeout  # noqa: E402
from us_rag.models.stand_in import StandInEmbedder, StandInLLM, StandInReranker  # noqa: E402
from us_rag.query.ask import ask, search_only  # noqa: E402
from us_rag.query.stages import search as search_stage  # noqa: E402
from us_rag.query.stages.registry import REGISTRY, select_stages  # noqa: E402
from us_rag.query.stages.types import QuestionContext  # noqa: E402
from us_rag.query.types import AskResult  # noqa: E402
from us_rag.settings import Settings, SettingsError  # noqa: E402
from us_rag.store.chunksets import load_chunk_set  # noqa: E402
from us_rag.trace import NullTraceWriter, Trace  # noqa: E402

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


def check_unused_url_stops_the_start(_conn) -> None:
    base = {"LLM_MODEL": "m", "GEMINI_API_KEY": "not-a-key"}
    for name, provider in (("EMBED", "in_process"), ("RERANK", "in_process"), ("LLM", "gemini"),
                           ("LLM", "none")):
        Settings.from_env(base | {f"{name}_PROVIDER": provider})  # so the URL alone is the fault
        try:
            Settings.from_env(base | {f"{name}_PROVIDER": provider, f"{name}_URL": "http://localhost:1"})
        except SettingsError as error:
            assert f"{name}_URL" in str(error), error
        else:
            raise AssertionError(f"{name}_URL with {name}_PROVIDER={provider} was accepted")


def check_agent_figures(_conn) -> None:
    results = ResultList()
    for company, metric, value, unit in (
            ("AAPL", "revenue", "416161000000", "USD"), ("MSFT", "total_assets", "619003000000", "USD"),
            ("AAPL", "diluted_eps", "7.46", "USD/shares")):
        results.add_number(NumberResult(f"{company} {metric} FY2025", Decimal(value), unit, ("[c]",),
                                        company, metric, "FY2025"))

    def kinds(answer: str) -> list[str]:
        question = "How did the companies do in fiscal 2025?"
        found = agent_loop.check_agent_answer(answer, [], results, question, AS_OF)
        return [f.kind for f in found.failures]

    for right in ("Microsoft's total assets were $619.0 billion [r2].",
                  "Apple's diluted EPS was $7.46 [r3]."):
        assert kinds(right) == [], right
    for wrong in ("Microsoft's total assets were about $1 trillion [r2].",
                  "Apple's revenue was $619.0 billion [r1].",  # the value of r2
                  "Apple opened 7 factories [r3]."):           # not $7.46 per share
        assert "number" in kinds(wrong), f"accepted: {wrong}"


def check_agent_calculation_stands_for_its_inputs(conn) -> None:
    """The first answers of a real model: right, and once refused for the place of a citation."""
    steps = [act("get_series", company="NVDA", metric="revenue", last_n=2),
             act("calculate", operation="percent_change", inputs=["r1", "r2"])]

    def finish(answer: str) -> AskResult:
        done = act("finish", answer=answer, citations=["r1"])
        return _ask(conn, GROWTH, "with_agent", agent=True, llm=[*steps, done, done])

    for right in ("It grew by 114.2%, from $60.92 billion to $130.50 billion [r3].",
                  "It grew by 114.2%, from $60.92 billion [r1] to $130.50 billion [r2]."):
        result = finish(right)
        _expect(result, "answered", "agent")
        assert {n.result_id for n in result.numbers} == {"r1", "r2", "r3"}, result.numbers
    for wrong in ("It grew by 114.2% [r2].",             # one input does not stand for the result
                  "It was $130.50 billion [r1].",        # the value of r2
                  "It fell by 114.2% [r1, r2]."):
        _expect(finish(wrong), "abstained", "agent", "check_failed: number")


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


def check_number_in_words_is_stopped(conn) -> None:
    bad = "Microsoft lost nine hundred billion dollars [p1]."
    _expect(_ask(conn, TEXT, llm=[bad, bad]), "abstained", "narrative", "check_failed: number")
    finish = act("finish", answer="Revenue was nine hundred billion dollars [r1].", citations=["r1"])
    look = act("lookup_metric", company="NVDA", metric="revenue", period="FY2025")
    _expect(_ask(conn, GROWTH, "with_agent", agent=True, llm=[look, finish, finish]),
            "abstained", "agent", "check_failed: number")


def check_clarifying_question_repeats_no_figure(conn) -> None:
    asked = act("clarify", question="Apple's revenue reached $500 billion. Which year do you mean?")
    result = _ask(conn, "Why did Apple's revenue reach $500 billion?", "with_agent", agent=True,
                  llm=[asked])
    _expect(result, "clarify", "agent", "agent_question")
    assert result.text == agent_loop.SAFE_QUESTION, result.text


def check_nul_in_an_agent_argument(conn) -> None:
    look = act("lookup_metric", company="NVDA", metric="revenue", period="FY2025")
    done = act("finish", answer="Revenue was $130.5 billion [r1].", citations=["r1"])
    result = _ask(conn, GROWTH, "with_agent", agent=True, llm=[
        act("search_filings", query="a\x00b", companies=["NVDA"]), look, done])
    _expect(result, "answered", "agent")
    steps = result.trace.agent_steps
    assert len(steps) == 3 and steps[0]["action"] is None, steps[0]
    assert "control character" in steps[0]["error"], steps[0]


def check_agent_net_sales_are_not_revenue(conn) -> None:
    """Microsoft has no net sales figure here, so its revenue must not come in their place."""
    look = act("lookup_metric", company="MSFT", metric="revenue", period="FY2025")
    held = act("lookup_metric", company="MSFT", metric="net_sales", period="FY2025")
    result = _ask(conn, "How fast did Microsoft's net sales grow in fiscal 2025?", "with_agent",
                  agent=True, llm=lambda prompt: held if '"net_sales"' not in prompt else look)
    _expect(result, "abstained", "agent", "step_budget")
    assert not result.numbers and all(s["error"] for s in result.trace.agent_steps)


def check_future_chunk_by_its_id(conn) -> None:
    ids = dict(conn.execute("SELECT accession, chunk_id FROM chunks WHERE accession = ANY(%s)",
                            ([LEAK, MICROSOFT],)).fetchall())
    chunk_set = load_chunk_set(conn, "standard", StandInEmbedder().identity)

    def fetched(as_of: date) -> set[str]:
        ctx = QuestionContext(conn=conn, question=TEXT, as_of=as_of, settings=Settings(),
                              configuration=get_configuration("today"), models=ModelSet(),
                              trace=Trace(TEXT, as_of))
        fused = [(ids[LEAK], 0.9), (ids[MICROSOFT], 0.5)]
        return {c.accession for c in search_stage._hydrate(ctx, chunk_set, fused, {}, {})}

    assert fetched(AS_OF) == {MICROSOFT}
    assert fetched(date(2027, 2, 1)) == {MICROSOFT, LEAK}


def check_strict_mode_on_a_useless_rewrite(conn) -> None:
    for name in ("with_multi_query", "with_hyde"):
        lenient = _ask(conn, TEXT, name, llm=["...", GOOD])
        _expect(lenient, "answered", "narrative")
        assert len(lenient.trace.fallbacks) == 1, lenient.trace.fallbacks
        try:
            _ask(conn, TEXT, name, strict=True, llm=["...", GOOD])
        except ModelBadReply:
            continue
        raise AssertionError(f"{name}: strict mode went on without the rewrite")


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
        "groundedness": (_ask(conn, TEXT, "with_groundedness", llm=[GOOD, TIMEOUT]),
                         "groundedness_not_checked", 1),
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
        _ask(conn, TEXT, "passages_only", strict=True), "answered", "narrative", "passages_only")})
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


def check_api_trace_holds_no_rejected_draft(conn) -> None:
    from fastapi.testclient import TestClient

    from us_rag.serve.api import create_app

    models = ModelSet(embedder=StandInEmbedder(),
                      llm=StandInLLM(["The harm was $512 million [p1].", GOOD]))
    client = TestClient(create_app(Settings(), models, lambda: _Shared(conn), NullTraceWriter()))
    reply = client.post("/query", json={"question": TEXT, "as_of": AS_OF.isoformat(),
                                        "include_trace": True})
    assert reply.status_code == 200 and reply.json()["status"] == "answered", reply.text
    checks = [s for s in reply.json()["trace"]["stages"] if s["stage"] == "check"]
    assert len(checks) == 2, "no draft was rejected, so nothing is proven"
    assert "$512" not in reply.text and "512 million" not in reply.text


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
    _expect(result, "answered", "narrative", "passages_only")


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


def _real(question: str) -> AskResult:
    with connect_ro() as conn:
        return ask(conn, question, as_of=AS_OF, **_real_options())


def check_real_net_sales() -> None:
    for words, figure, other in (("net sales", "$674,538 million", "680,985"),
                                 ("total revenue", "$680,985 million", "674,538")):
        result = _real(f"What was Walmart's {words} for fiscal 2025?")
        _expect(result, "answered", "metric")
        assert figure in result.text and other not in result.text, result.text
    costco = _real("What was Costco's net sales for fiscal 2025?")
    _expect(costco, "abstained", "metric", "no_comparable_mapping")
    assert not costco.numbers and "275,235" not in costco.text, costco.text


def check_real_period_ends() -> None:
    quarter = _real("What was Apple's revenue for the 13 weeks ended June 28, 2025?")
    _expect(quarter, "answered", "metric")
    assert "$94,036 million" in quarter.text and "416,161" not in quarter.text, quarter.text
    year = _real("What was Microsoft's revenue for the year ended December 31, 2024?")
    _expect(year, "abstained", "metric", "unresolved_period")
    assert not year.numbers


def check_real_company_not_covered() -> None:
    result = _real("Compare Broadcom and NVIDIA revenue for fiscal 2025")
    assert result.status == "clarify" and "Broadcom" in result.text, result.text
    assert not result.numbers and not result.citations and "130,497" not in result.text


def check_real_total_is_not_given_for_something_else() -> None:
    for question in ("What was Apple's revenue excluding iPhone for fiscal 2025?",
                     "How much did Apple's revenue climb in fiscal 2025?"):
        result = _real(question)
        assert not result.numbers and "$416,161 million" not in result.text, f"{question} {result.text}"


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
    ("a server URL that its provider ignores stops the start", check_unused_url_stops_the_start),
    ("the agent's figure must be the value of the result it cites", check_agent_figures),
    ("an invented number in words is stopped in both lanes", check_number_in_words_is_stopped),
    ("a clarifying question never repeats a figure", check_clarifying_question_repeats_no_figure),
    ("a NUL character in an agent's argument costs a step", check_nul_in_an_agent_argument),
    ("the agent cannot use revenue for net sales", check_agent_net_sales_are_not_revenue),
    ("a filing from the future is not fetched even by its ID", check_future_chunk_by_its_id),
    ("strict mode stops at a rewrite reply without a use", check_strict_mode_on_a_useless_rewrite),
    ("the API's trace holds no rejected draft", check_api_trace_holds_no_rejected_draft),
    ("a cited calculation stands for its inputs, and one input for nothing else",
     check_agent_calculation_stands_for_its_inputs),
]
LOADED_DATA = [
    ("loaded data: the 7,037 standard chunks are complete and registered",
     check_standard_chunks_untouched),
    ("loaded data: a text question works without an LLM, with citations", check_real_text_question),
    ("loaded data: nothing newer than the as-of date is found", check_real_no_look_ahead),
    ("loaded data: exact numbers need no model at all", check_real_numbers),
    ("loaded data: net sales and total revenue are not mixed up", check_real_net_sales),
    ("loaded data: a period named by its last day is that period or none", check_real_period_ends),
    ("loaded data: a company not covered is named, and no lone figure given",
     check_real_company_not_covered),
    ("loaded data: a company total never answers for a part or a change",
     check_real_total_is_not_given_for_something_else),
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
