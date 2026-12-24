"""The five real model clients, without a network, a model or a Gemini call.

HTTP clients talk to an httpx.MockTransport; the Gemini client talks to a fake library client
(and, in two tests, to the real library over a MockTransport, to prove it never retries)."""

from __future__ import annotations

import json
import math
import sys
import traceback
from types import SimpleNamespace

import httpx
import pytest

import us_rag.models.in_process_reranker as reranker_module
import us_rag.models.model_server as http_module
from us_rag.models.base import (
    DENSE_DIMENSIONS,
    ModelBadReply,
    ModelError,
    ModelQuotaExceeded,
    ModelTimeout,
    ModelUnavailable,
)
from us_rag.models.gemini_llm import GeminiLLM
from us_rag.models.http_embedder import HttpEmbedder
from us_rag.models.http_reranker import HttpReranker
from us_rag.models.in_process_reranker import InProcessReranker
from us_rag.models.openai_llm import OpenAICompatibleLLM
from us_rag.tokens import estimate_tokens

KEY = "sk-very-secret-123"


class Server:
    """A fake server: records each request, answers from a list (the last one repeats)."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if callable(reply):
            reply = reply(request)
        if isinstance(reply, Exception):
            raise reply
        status, body = reply if isinstance(reply, tuple) else (200, reply)
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, text=json.dumps(body))  # json.dumps allows NaN

    def bodies(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests]


@pytest.fixture
def serve(monkeypatch):
    def start(*replies) -> Server:
        server = Server(*replies)
        monkeypatch.setattr(http_module, "TRANSPORT", httpx.MockTransport(server))
        return server
    return start


def _embedder(**kw):
    return HttpEmbedder(**{"url": "http://gpu:8001", "model": "bge", "max_tokens": 2048,
                           "timeout": 30.0} | kw)


def _reranker(**kw):
    return HttpReranker(**{"url": "http://gpu:8002", "model": "rr", "timeout": 60.0} | kw)


def _llm(**kw):
    return OpenAICompatibleLLM(**{"url": "http://gpu:8000/v1", "model": "gemma", "timeout": 120.0,
                                  "max_output_tokens": 1024, "api_key": KEY} | kw)


def _vector(position: int, size: float = 2.0) -> list[float]:
    vector = [0.0] * DENSE_DIMENSIONS
    vector[position] = size
    return vector


def _vectors_reversed(request: httpx.Request) -> dict:
    """Text "7" gets a vector pointing at position 7; items come back in reverse order."""
    texts = json.loads(request.content)["input"]
    return {"data": [{"index": i, "embedding": _vector(int(t))}
                     for i, t in reversed(list(enumerate(texts)))]}


def _chat(text="Hello", finish="stop", **extra) -> dict:
    return {"model": "gemma-served", "choices": [
        {"message": {"role": "assistant", "content": text}, "finish_reason": finish}]} | extra


# ---------------------------------------------------------------- errors, all HTTP clients

CALLS = {
    "embedder": lambda: _embedder().embed(["1"]),
    "reranker": lambda: _reranker().score("q", ["p"]),
    "llm": lambda: _llm().complete("hi"),
}


@pytest.mark.parametrize("call", CALLS.values(), ids=CALLS.keys())
@pytest.mark.parametrize("reply, error, words", [
    (httpx.ConnectError("refused"), ModelUnavailable, "SSH tunnel"),
    (httpx.ConnectTimeout("slow"), ModelUnavailable, "SSH tunnel"),
    (httpx.RemoteProtocolError("Server disconnected"), ModelUnavailable, "RemoteProtocolError"),
    (httpx.ReadTimeout("slow"), ModelTimeout, "seconds"),
    ((429, {"error": {"message": "slow down"}}), ModelQuotaExceeded, "slow down"),
    ((500, "Internal Server Error"), ModelBadReply, "HTTP 500: Internal Server Error"),
    ((400, {"message": "maximum context length is 2048 tokens"}), ModelBadReply,
     "maximum context length"),
    ((404, {"detail": "Not Found"}), ModelBadReply, "HTTP 404: Not Found"),
    ((307, ""), ModelBadReply, "HTTP 307"),
    ("<html>proxy page</html>", ModelBadReply, "not JSON"),
    ([], ModelBadReply, "reply"),
    ({}, ModelBadReply, "reply"),
    ({"data": None, "results": None, "choices": None}, ModelBadReply, "reply"),
    ({"data": [None], "results": [None], "choices": [None]}, ModelBadReply, "reply"),
])
def test_each_failure_becomes_one_of_the_four_errors(serve, call, reply, error, words):
    server = serve(reply)
    with pytest.raises(ModelError) as caught:
        call()
    assert type(caught.value) is error
    assert words in str(caught.value)
    assert "http://gpu:800" in str(caught.value)
    assert len(server.requests) == 1  # no hidden retry


def test_long_error_pages_are_shortened(serve):
    serve((500, "x" * 5000))
    with pytest.raises(ModelBadReply) as caught:
        _embedder().embed(["1"])
    assert len(str(caught.value)) < 500


def test_a_malformed_url_is_a_model_error():
    for url in ("gpu:8001", "http://[bad", ""):
        with pytest.raises(ModelUnavailable):
            _embedder(url=url).embed(["1"])


def test_url_with_or_without_v1_reaches_the_same_place(serve):
    server = serve(_vectors_reversed)
    for url in ("http://gpu:1", "http://gpu:1/", "http://gpu:1/v1", "http://gpu:1/v1/"):
        _embedder(url=url).embed(["1"])
    assert {str(r.url) for r in server.requests} == {"http://gpu:1/v1/embeddings"}


def test_a_password_in_the_url_stays_out_of_messages_and_health(serve):
    serve(httpx.ConnectError("no route to http://me:hunter2@gpu:1"))
    embedder = _embedder(url="http://me:hunter2@gpu:1")
    with pytest.raises(ModelUnavailable) as caught:
        embedder.embed(["1"])
    assert "gpu:1" in str(caught.value)
    assert "hunter2" not in str(caught.value) + str(embedder.health())


# ------------------------------------------------------------------------------- embedder


def test_embedder_sends_batches_and_keeps_the_input_order(serve):
    server = serve(_vectors_reversed)
    texts = [str(n) for n in (5, 3, 9, 1, 7)]
    result = _embedder(batch_size=2).embed(texts)
    assert server.bodies() == [{"model": "bge", "input": batch}
                               for batch in (["5", "3"], ["9", "1"], ["7"])]
    assert [e.dense.index(max(e.dense)) for e in result] == [5, 3, 9, 1, 7]
    assert all(math.isclose(sum(v * v for v in e.dense), 1.0) for e in result)
    assert all(e.sparse is None for e in result)


def test_embedder_uses_its_time_limit(serve):
    server = serve(_vectors_reversed)
    _embedder(timeout=30.0).embed(["1"])
    assert server.requests[0].extensions["timeout"]["read"] == 30.0


def test_embedder_makes_no_call_for_nothing(serve):
    server = serve(_vectors_reversed)
    assert _embedder().embed([]) == [] == _embedder().embed([], sparse=True)
    assert server.requests == []


def _sparse_reply(sparse) -> dict:
    return {"data": [{"index": 0, "embedding": _vector(1), "sparse_embedding": sparse}]}


def test_embedder_asks_for_sparse_vectors_only_when_wanted(serve):
    server = serve(_sparse_reply({"indices": [250001, 0], "values": [0.5, 1]}))
    assert _embedder().embed(["1"], sparse=True)[0].sparse == {250001: 0.5, 0: 1.0}
    assert _embedder().embed(["1"])[0].sparse is None
    assert server.bodies() == [{"model": "bge", "input": ["1"], "sparse": True},
                               {"model": "bge", "input": ["1"]}]


@pytest.mark.parametrize("sparse", [
    [], {}, {"5": 0.5},
    {"indices": [1, 2], "values": [0.5]},
    {"indices": [1, 1], "values": [0.5, 0.6]},
    {"indices": [250002], "values": [0.5]},
    {"indices": [-1], "values": [0.5]},
    {"indices": ["1"], "values": [0.5]},
    {"indices": [True], "values": [0.5]},
    {"indices": [1], "values": [0.0]},
    {"indices": [1], "values": [float("nan")]},
    {"indices": [1], "values": ["a"]},
])
def test_embedder_refuses_unusable_sparse_vectors(serve, sparse):
    serve(_sparse_reply(sparse))
    with pytest.raises(ModelBadReply, match="sparse vector"):
        _embedder().embed(["1"], sparse=True)


@pytest.mark.parametrize("reply", [
    _sparse_reply(None),                                          # the field was ignored
    (400, {"message": "extra fields not permitted: sparse"}),     # or refused
])
def test_a_server_without_sparse_vectors_is_found_at_the_start(serve, reply):
    serve(reply)
    with pytest.raises(ModelBadReply, match="no sparse vectors.*make serve-models"):
        _embedder().check_sparse()


def test_a_closed_tunnel_is_not_reported_as_missing_sparse_vectors(serve):
    serve(httpx.ConnectError("refused"))
    with pytest.raises(ModelUnavailable, match="SSH tunnel"):
        _embedder().check_sparse()


@pytest.mark.parametrize("data", [
    [{"index": 0, "embedding": [1.0] * 768}],
    [{"index": 0, "embedding": [0.0] * DENSE_DIMENSIONS}],
    [{"index": 0, "embedding": [float("nan")] * DENSE_DIMENSIONS}],
    [{"index": 0, "embedding": ["a"] * DENSE_DIMENSIONS}],
    [{"index": 0, "embedding": "AAAA"}],
    [{"index": 1, "embedding": _vector(1)}],
    [{"embedding": _vector(1)}],
    [{"index": 0, "embedding": _vector(1)}, {"index": 0, "embedding": _vector(2)}],
    [],
])
def test_embedder_refuses_unusable_vectors(serve, data):
    serve({"data": data})
    with pytest.raises(ModelBadReply):
        _embedder().embed(["1"])


# ------------------------------------------------------------------------------- reranker


@pytest.mark.parametrize("reply", [
    {"results": [{"index": 2, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.5},
                 {"index": 1, "relevance_score": 0.1}]},
    [{"index": 2, "score": 0.9}, {"index": 0, "score": 0.5}, {"index": 1, "score": 0.1}],
])
def test_reranker_puts_scores_back_into_input_order(serve, reply):
    server = serve(reply)
    assert _reranker().score("why?", ["a", "b", "c"]) == [0.5, 0.1, 0.9]
    assert str(server.requests[0].url) == "http://gpu:8002/v1/rerank"
    assert server.bodies() == [{"model": "rr", "query": "why?", "documents": ["a", "b", "c"]}]
    assert server.requests[0].extensions["timeout"]["read"] == 60.0


@pytest.mark.parametrize("results", [
    [{"index": 0, "relevance_score": 0.9}],                                       # one missing
    [{"index": 0, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.8}],  # twice
    [{"index": 0, "relevance_score": 0.9}, {"index": 5, "relevance_score": 0.8}],  # unknown
    [{"index": 0, "relevance_score": 0.9}, {"index": 1}],
    [{"index": 0, "relevance_score": 0.9}, {"index": 1, "relevance_score": float("nan")}],
])
def test_reranker_refuses_a_passage_without_a_score(serve, results):
    serve({"results": results})
    with pytest.raises(ModelBadReply):
        _reranker().score("q", ["a", "b"])


def test_reranker_makes_no_call_for_no_passages(serve):
    server = serve({"results": []})
    assert _reranker().score("q", []) == []
    assert server.requests == []


# ------------------------------------------------------------------ OpenAI-compatible LLM


def test_llm_request_and_reply(serve):
    server = serve(_chat("Hi there", usage={"prompt_tokens": 11, "completion_tokens": 3}))
    reply = _llm().complete("Question?", system="Be brief.", max_tokens=50, temperature=0.3)
    request = server.requests[0]
    assert (request.method, str(request.url)) == ("POST", "http://gpu:8000/v1/chat/completions")
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.extensions["timeout"]["read"] == 120.0
    assert server.bodies() == [{
        "model": "gemma", "max_tokens": 50, "temperature": 0.3,
        "messages": [{"role": "system", "content": "Be brief."},
                     {"role": "user", "content": "Question?"}]}]
    assert (reply.text, reply.model, reply.finish_reason) == ("Hi there", "gemma-served", "stop")
    assert (reply.prompt_tokens, reply.completion_tokens) == (11, 3)
    assert reply.latency_ms >= 0


def test_llm_defaults_send_nothing_optional(serve):
    server = serve(_chat())
    _llm(api_key=None).complete("Question?")
    assert "authorization" not in server.requests[0].headers
    assert server.bodies() == [{"model": "gemma", "max_tokens": 1024, "temperature": 0.0,
                                "messages": [{"role": "user", "content": "Question?"}]}]


@pytest.mark.parametrize("usage", [{}, {"usage": None}, {"usage": {"prompt_tokens": None}}])
def test_llm_estimates_tokens_the_server_does_not_report(serve, usage):
    serve(_chat("Some answer") | usage)
    reply = _llm().complete("A question", system="Rules")
    assert reply.prompt_tokens == estimate_tokens("Rules\n\nA question")
    assert reply.completion_tokens == estimate_tokens("Some answer")


def test_llm_reports_a_reply_cut_off_by_the_limit(serve):
    serve(_chat("Half an ans", finish="length"))
    assert _llm().complete("q").finish_reason == "length"


@pytest.mark.parametrize("text, finish, words", [
    ("", "stop", "empty"), (None, "stop", "empty"), (" \n", "stop", "empty"),
    (None, "length", "LLM_MAX_OUTPUT_TOKENS"), ("Part", "content_filter", "content_filter"),
])
def test_llm_empty_or_blocked_text_is_a_bad_reply(serve, text, finish, words):
    serve(_chat(text, finish=finish))
    with pytest.raises(ModelBadReply, match=words):
        _llm().complete("q")


def test_llm_json_mode_is_asked_for_only_when_wanted(serve):
    server = serve(_chat("{}"))
    _llm().complete("q", json_mode=True)
    assert server.bodies()[0]["response_format"] == {"type": "json_object"}


def test_llm_moves_system_text_into_the_prompt_when_the_role_is_rejected(serve):
    server = serve((400, {"error": {"message": "System role not supported"}}), _chat("ok"))
    reply = _llm().complete("Question?", system="Be brief.")
    assert (reply.text, reply.adjustments) == ("ok", ("system text moved into the prompt",))
    assert [b["messages"] for b in server.bodies()] == [
        [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Question?"}],
        [{"role": "user", "content": "Be brief.\n\nQuestion?"}]]


def test_llm_drops_json_mode_when_the_server_rejects_it(serve):
    server = serve((400, {"message": "response_format is not supported"}), _chat("{}"))
    reply = _llm().complete("q", json_mode=True)
    assert (reply.text, reply.adjustments) == ("{}", ("JSON mode dropped",))
    assert ["response_format" in b for b in server.bodies()] == [True, False]


def test_llm_can_need_both_corrections(serve):
    server = serve((400, {"message": "System role not supported"}),
                   (400, {"message": "json_object is not supported"}), _chat("{}"))
    assert _llm().complete("q", system="s", json_mode=True).text == "{}"
    last = server.bodies()[2]
    assert "response_format" not in last
    assert last["messages"] == [{"role": "user", "content": "s\n\nq"}]


def test_llm_corrects_each_thing_only_once(serve):
    server = serve((400, {"message": "System role not supported"}))
    with pytest.raises(ModelBadReply, match="System role") as caught:
        _llm().complete("q", system="s")
    assert len(server.requests) == 2
    assert caught.value.adjustments == ("system text moved into the prompt",)


def test_a_request_that_was_changed_and_sent_again_is_in_the_trace(serve):
    from datetime import date

    from us_rag.prompts import run_prompt
    from us_rag.trace import Trace

    refused = (400, {"message": "System role not supported"})
    serve(refused, _chat("fine"), refused, _chat("fine"), refused)
    trace, llm = Trace("q", date(2026, 3, 1)), _llm()
    for _ in range(2):
        run_prompt(llm, trace, "generate", question="q", as_of="d", passages="p", feedback="")
    with pytest.raises(ModelBadReply):
        run_prompt(llm, trace, "generate", question="q", as_of="d", passages="p", feedback="")
    assert [c["adjustments"] for c in trace.llm_calls] == [["system text moved into the prompt"]] * 3
    assert trace.fallbacks == [  # once, however many calls needed it
        "LLM request changed and sent again: system text moved into the prompt"]


@pytest.mark.parametrize("reply", [
    (400, {"message": "maximum context length is 8192 tokens"}),
    (401, {"message": "System role not supported"}),   # not a 400
])
def test_llm_other_refusals_are_not_retried(serve, reply):
    server = serve(reply)
    with pytest.raises(ModelBadReply):
        _llm().complete("q", system="s", json_mode=True)
    assert len(server.requests) == 1


def _full_text(error: BaseException) -> str:
    return "".join(traceback.format_exception(error))


@pytest.mark.parametrize("reply", [
    (401, {"error": {"message": f"Incorrect API key provided: {KEY}"}}),
    (429, f"limit reached for {KEY}"),
    httpx.ConnectError(f"cannot connect with {KEY}"),
    httpx.ReadTimeout(f"timeout with {KEY}"),
])
def test_llm_key_never_appears_in_an_error_or_health(serve, reply):
    serve(reply)
    with pytest.raises(ModelError) as caught:
        _llm().complete("q")
    assert KEY not in _full_text(caught.value)
    health = _llm().health()
    assert not health.ok and KEY not in str(health)


def test_a_request_the_library_refuses_points_at_the_settings(serve):
    serve(httpx.LocalProtocolError(f"Illegal header value b'Bearer {KEY}'"))
    with pytest.raises(ModelUnavailable, match="check the URL and the key") as caught:
        _llm().complete("q")
    assert KEY not in _full_text(caught.value)


@pytest.mark.parametrize("key", [KEY + "\nx", KEY + "é"])
def test_llm_key_with_impossible_characters_is_reported_without_it(monkeypatch, key):
    # no fake server here: the HTTP library itself must refuse the header
    monkeypatch.setattr(http_module, "TRANSPORT", None)
    with pytest.raises(ModelError) as caught:
        _llm(url="http://127.0.0.1:9", api_key=key).complete("q")
    assert KEY not in _full_text(caught.value)


# --------------------------------------------------------------------------------- health


def test_http_health_uses_a_tiny_request_with_a_short_limit(serve):
    server = serve(_vectors_reversed)
    server.replies = [{"data": [{"index": 0, "embedding": _vector(1)}]}]
    health = _embedder().health()
    assert (health.ok, health.name, health.address) == (True, "bge", "http://gpu:8001")
    assert server.bodies()[0]["input"] == ["health"]
    server.replies = [{"results": [{"index": 0, "relevance_score": 0.1}]}]
    assert _reranker().health().ok
    server.replies = [{"data": [{"id": "gemma"}]}]
    assert _llm().health().ok
    assert str(server.requests[2].url) == "http://gpu:8000/v1/models"
    assert server.requests[2].headers["authorization"] == f"Bearer {KEY}"
    assert [r.extensions["timeout"]["read"] for r in server.requests] == [5.0, 5.0, 5.0]


@pytest.mark.parametrize("reply", [
    httpx.ConnectError("x"), httpx.ReadTimeout("x"), (500, "x"), (429, "x"), "junk", {}, [],
    {"data": [None], "results": [None]}, {"data": 3, "results": 3},
])
def test_http_health_never_raises(serve, reply):
    serve(reply)
    for model in (_embedder(), _reranker(), _llm()):
        health = model.health()
        assert not health.ok and health.detail


def test_llm_health_says_when_the_model_is_not_served(serve):
    serve({"data": [{"id": "llama"}, {"id": "qwen"}]})
    health = _llm().health()
    assert not health.ok and "llama, qwen" in health.detail


# ---------------------------------------------------------------------- in-process reranker


class FakeCrossEncoder:
    """Score = the number in the passage; a token = a word, plus 4 markers per pair."""

    def __init__(self, error: Exception | None = None):
        self.error, self.calls = error, []

    def tokenizer(self, questions, passages, **options):
        assert options.get("truncation") is False
        return {"input_ids": [[0] * (len(q.split()) + len(p.split()) + 4)
                              for q, p in zip(questions, passages, strict=True)]}

    def predict(self, pairs, *, batch_size, show_progress_bar):
        self.calls.append((pairs, batch_size, show_progress_bar))
        if self.error:
            raise self.error
        return [float(p.split()[0]) for _, p in pairs]


def _in_process(**kw):
    return InProcessReranker(**{"model": "m", "device": "cpu", "max_tokens": 10,
                                "batch_size": 4} | kw)


def test_in_process_reranker_scores_in_order(monkeypatch):
    fake = FakeCrossEncoder()
    monkeypatch.setattr(reranker_module, "load_cross_encoder", lambda *a: fake)
    scores = _in_process().score("why", ["3 a", "1 b", "2 c"])
    assert scores == [3.0, 1.0, 2.0] and all(type(s) is float for s in scores)
    assert fake.calls == [([("why", "3 a"), ("why", "1 b"), ("why", "2 c")], 4, False)]


def test_in_process_reranker_refuses_a_pair_it_would_have_to_cut(monkeypatch):
    fake = FakeCrossEncoder()
    monkeypatch.setattr(reranker_module, "load_cross_encoder", lambda *a: fake)
    assert _in_process().score("why", ["1 b c d e"]) == [1.0]  # exactly 10
    with pytest.raises(ModelBadReply, match="11 tokens.*limit of 10.*RERANK_MAX_TOKENS"):
        _in_process().score("why", ["1 b", "1 b c d e f"])
    assert len(fake.calls) == 1


def test_in_process_reranker_loads_nothing_for_no_passages(monkeypatch):
    monkeypatch.setattr(reranker_module, "load_cross_encoder", lambda *a: pytest.fail("loaded"))
    assert _in_process().score("q", []) == []


@pytest.fixture
def fake_library(monkeypatch):
    """Stands in for sentence_transformers; records the order of lock and load."""
    events: list = []

    def cross_encoder(model, **options):
        events.append(("load", model, options))
        if model == "broken":
            raise OSError("no such model")
        return FakeCrossEncoder()

    monkeypatch.setitem(sys.modules, "sentence_transformers",
                        SimpleNamespace(CrossEncoder=cross_encoder))
    import us_rag.models.process_lock as lock
    monkeypatch.setattr(lock, "hold_model_lock", lambda model: events.append(("lock", model)))
    loader = reranker_module.load_cross_encoder  # a test may replace it on the module
    loader.cache_clear()
    yield events
    loader.cache_clear()


def test_in_process_reranker_takes_the_lock_then_loads_once(fake_library):
    reranker = _in_process()
    reranker.score("q", ["1"])
    reranker.score("q", ["1"])
    assert fake_library == [("lock", "m"), ("load", "m", {"device": "cpu", "max_length": 10})]


def test_in_process_reranker_load_and_run_failures(monkeypatch, fake_library):
    with pytest.raises(ModelUnavailable, match="no such model"):
        _in_process(model="broken").score("q", ["1"])
    broken = FakeCrossEncoder(RuntimeError("MPS out of memory"))
    monkeypatch.setattr(reranker_module, "load_cross_encoder", lambda *a: broken)
    with pytest.raises(ModelUnavailable, match="out of memory"):
        _in_process().score("q", ["1"])


def test_in_process_reranker_without_the_library(monkeypatch):
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)  # import now fails
    reranker_module.load_cross_encoder.cache_clear()
    with pytest.raises(ModelUnavailable):
        _in_process().score("q", ["1"])
    health = _in_process().health()
    assert not health.ok and "uv sync --group embed" in health.detail


def test_in_process_reranker_health_loads_nothing(monkeypatch):
    monkeypatch.setattr(reranker_module, "load_cross_encoder", lambda *a: pytest.fail("loaded"))
    monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
    assert _in_process().health().ok


# --------------------------------------------------------------------------------- Gemini


@pytest.fixture
def gemini(monkeypatch):
    """Replaces google.genai.Client. Set `state.reply` to a response or an exception."""
    from google import genai

    state = SimpleNamespace(reply=None, client_options=[], calls=[])

    class FakeClient:
        def __init__(self, **options):
            state.client_options.append(options)
            self.models = SimpleNamespace(generate_content=self._generate)

        def _generate(self, **call):
            state.calls.append(call)
            if isinstance(state.reply, Exception):
                raise state.reply
            return state.reply

    monkeypatch.setattr(genai, "Client", FakeClient)
    return state


def _gemini(**kw):
    return GeminiLLM(**{"model": "flash", "api_key": KEY, "timeout": 20.0,
                        "max_output_tokens": 1024} | kw)


def _gemini_reply(text="Hello", finish="STOP", usage=(12, 4, None), block=None):
    from google.genai import types

    prompt, output, thoughts = usage
    return types.GenerateContentResponse(
        candidates=[] if block else [types.Candidate(
            content=types.Content(role="model", parts=[types.Part(text=text)] if text else []),
            finish_reason=finish)],
        prompt_feedback=types.GenerateContentResponsePromptFeedback(block_reason=block)
        if block else None,
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=prompt, candidates_token_count=output,
            thoughts_token_count=thoughts))


def _gemini_error(code: int, status: str, message: str):
    from google.genai import errors

    return errors.APIError(code, {"error": {"code": code, "status": status, "message": message}})


def test_gemini_request_and_reply(gemini):
    gemini.reply = _gemini_reply(usage=(12, 4, 6))
    reply = _gemini().complete("Question?", system="Be brief.", max_tokens=50, temperature=0.2,
                               json_mode=True)
    options = gemini.client_options[0]
    assert options["api_key"] == KEY
    assert options["http_options"].timeout == 20_000  # milliseconds
    assert options["http_options"].retry_options.attempts == 1
    call = gemini.calls[0]
    assert (call["model"], call["contents"]) == ("flash", "Question?")
    config = call["config"]
    assert (config.system_instruction, config.max_output_tokens) == ("Be brief.", 50)
    assert (config.temperature, config.response_mime_type) == (0.2, "application/json")
    assert (reply.text, reply.finish_reason, reply.model) == ("Hello", "stop", "flash")
    assert (reply.prompt_tokens, reply.completion_tokens) == (12, 10)  # hidden thinking is billed


def test_gemini_defaults_and_missing_counts(gemini):
    gemini.reply = _gemini_reply(finish="MAX_TOKENS", usage=(None, None, None))
    reply = _gemini().complete("Question?")
    config = gemini.calls[0]["config"]
    assert (config.system_instruction, config.response_mime_type) == (None, None)
    assert (config.max_output_tokens, config.temperature) == (1024, 0.0)
    assert reply.finish_reason == "length"
    assert reply.prompt_tokens == estimate_tokens("Question?")
    assert reply.completion_tokens == estimate_tokens("Hello")


@pytest.mark.parametrize("error, expected, words", [
    ((429, "RESOURCE_EXHAUSTED", "quota: 20 per day"), ModelQuotaExceeded, "20 per day"),
    ((504, "DEADLINE_EXCEEDED", "too slow"), ModelTimeout, "too slow"),
    ((503, "UNAVAILABLE", "overloaded"), ModelUnavailable, "overloaded"),
    ((400, "INVALID_ARGUMENT", f"key {KEY} is not valid"), ModelBadReply, "not valid"),
    (httpx.ReadTimeout(KEY), ModelTimeout, "20 seconds"),
    (httpx.ConnectError(KEY), ModelUnavailable, "ConnectError"),
    (ValueError(KEY), ModelBadReply, "ValueError"),
])
def test_gemini_errors_without_retry_or_key(gemini, error, expected, words):
    gemini.reply = _gemini_error(*error) if isinstance(error, tuple) else error
    with pytest.raises(ModelError) as caught:
        _gemini().complete("q")
    assert type(caught.value) is expected
    assert words in str(caught.value) and "Gemini" in str(caught.value)
    assert KEY not in _full_text(caught.value)
    assert len(gemini.calls) == 1


@pytest.mark.parametrize("reply, words", [
    ({"text": ""}, "empty"), ({"text": "", "finish": "MAX_TOKENS"}, "LLM_MAX_OUTPUT_TOKENS"),
    ({"text": "Part", "finish": "RECITATION"}, "RECITATION"), ({"block": "SAFETY"}, "SAFETY"),
])
def test_gemini_empty_or_blocked_text_is_a_bad_reply(gemini, reply, words):
    gemini.reply = _gemini_reply(**reply)
    with pytest.raises(ModelBadReply, match=words):
        _gemini().complete("q")


def test_gemini_health_makes_no_call(gemini):
    assert _gemini().health().ok
    missing = _gemini(api_key=None).health()
    assert not missing.ok and "GEMINI_API_KEY" in missing.detail
    assert gemini.client_options == [] and gemini.calls == []


def test_gemini_without_a_key_makes_no_call(gemini):
    with pytest.raises(ModelUnavailable, match="GEMINI_API_KEY"):
        _gemini(api_key=None).complete("q")
    assert gemini.client_options == []


@pytest.mark.parametrize("reply, expected", [
    ((429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota"}}),
     ModelQuotaExceeded),
    (httpx.ReadTimeout("slow"), ModelTimeout),
])
def test_the_real_gemini_library_sends_one_request_only(monkeypatch, reply, expected):
    from google import genai

    server, real = Server(reply), genai.Client

    def over_fake_network(*, http_options, **options):
        http_options.client_args = {"transport": httpx.MockTransport(server)}
        return real(http_options=http_options, **options)

    monkeypatch.setattr(genai, "Client", over_fake_network)
    with pytest.raises(ModelError) as caught:
        _gemini().complete("q")
    assert type(caught.value) is expected
    assert len(server.requests) == 1
    assert KEY not in _full_text(caught.value)
