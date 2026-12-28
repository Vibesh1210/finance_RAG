"""`make models-check`: the real clients against servers that listen on this machine. The models
behind them are stand-ins, and the LLM server is a small imitation of an OpenAI-style one."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from local_server import running

from us_rag.models import check_servers
from us_rag.models.check_servers import check_all, longest_prompt, main, report
from us_rag.models.serve_models import create_app
from us_rag.models.stand_in import StandInEmbedder, StandInReranker
from us_rag.settings import Settings

MADE_UP_KEY = "made-up-key-for-this-test"


def _models_app(max_tokens: int = 50) -> FastAPI:
    return create_app(StandInEmbedder(), StandInReranker(), max_tokens=max_tokens,
                      count=lambda text: len(text.split()))


def _llm_app(*, context: int = 100_000, system: bool = True, json_mode: bool = True,
             cuts_at: int | None = None) -> FastAPI:
    """Counts a word as a token. Refuses, with HTTP 400, what it is told not to support. With
    `cuts_at` it reads only that many tokens of a prompt and says nothing about the rest."""
    app = FastAPI()

    def refuse(message: str) -> JSONResponse:
        return JSONResponse({"error": {"message": message}}, status_code=400)

    @app.get("/v1/models")
    def models() -> dict:
        return {"data": [{"id": "gemma-test"}]}

    @app.post("/v1/chat/completions")
    def chat(body: dict):
        messages = body["messages"]
        if not system and messages[0]["role"] == "system":
            return refuse("System role not supported")
        if not json_mode and "response_format" in body:
            return refuse("response_format is not supported by this server")
        words = sum(len(m["content"].split()) for m in messages)
        if words > context:
            return refuse(f"This model's maximum context length is {context} tokens")
        text = '{"company": "Apple"}' if "JSON" in messages[-1]["content"] else "ready"
        return {"model": "gemma-test",
                "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": min(words, cuts_at or words),
                          "completion_tokens": len(text.split())}}

    return app


def _settings(models: str | None = None, llm: str | None = None) -> Settings:
    env = {"EMBED_MODEL": "stand-in-embedder", "RERANK_MODEL": "stand-in-reranker",
           "US_RAG_EMBED_MAXLEN": "50", "CONTEXT_TOKEN_BUDGET": "100", "LLM_API_KEY": MADE_UP_KEY}
    if models:
        env |= {"EMBED_URL": models, "RERANK_URL": models}
    if llm:
        env |= {"LLM_URL": llm, "LLM_MODEL": "gemma-test"}
    return Settings.from_env(env)


def _failed(results) -> dict[tuple[str, str], str]:
    return {(r.role, r.check): r.detail for r in results if not r.ok}


@pytest.fixture(scope="module")
def models():
    with running(_models_app()) as url:
        yield url


@pytest.fixture(scope="module")
def llm():
    with running(_llm_app()) as url:
        yield url


def test_every_check_passes_against_servers_that_behave(models, llm):
    results = check_all(_settings(models, llm))
    assert _failed(results) == {}
    assert [r.role for r in results] == ["embedder"] * 4 + ["reranker"] * 4 + ["LLM"] * 6
    seen = {r.check: r.detail for r in results}
    assert seen["vectors and word weights"].startswith("1024 numbers each")
    assert seen["refuses a text that is too long"].startswith("refused: HTTP 400")
    assert "per second" in seen["speed"]


def test_a_role_without_a_server_is_left_out(models):
    assert {r.role for r in check_all(_settings(models))} == {"embedder", "reranker"}
    assert check_all(_settings()) == []


def test_a_server_that_takes_a_text_that_is_too_long_fails():
    with running(_models_app(max_tokens=10_000)) as generous:  # its limit is above ours of 50
        failed = _failed(check_all(_settings(generous)))
    assert list(failed) == [("embedder", "refuses a text that is too long")]
    assert "a part of the text only" in failed["embedder", "refuses a text that is too long"]


def test_an_llm_that_refuses_the_system_role_and_json_mode_passes_and_says_what_changed():
    with running(_llm_app(system=False, json_mode=False)) as plain:
        results = check_all(_settings(llm=plain))
    assert _failed(results) == {}
    seen = {r.check: r.detail for r in results}
    assert "system text moved into the prompt" in seen["takes a system text"]
    assert "JSON mode dropped" in seen["returns JSON"]


def test_a_context_that_is_too_short_fails_and_names_the_remedy():
    settings = _settings(llm="unused")
    with running(_llm_app(context=longest_prompt(settings) - 1)) as short:
        failed = _failed(check_all(_settings(llm=short)))
    assert list(failed) == [("LLM", "takes a prompt as long as the agent's")]
    detail = failed["LLM", "takes a prompt as long as the agent's"]
    assert "maximum context length" in detail and "longer context" in detail


def test_a_server_that_cuts_a_long_prompt_without_saying_so_fails():
    with running(_llm_app(cuts_at=400)) as cutting:
        failed = _failed(check_all(_settings(llm=cutting)))
    assert list(failed) == [("LLM", "takes a prompt as long as the agent's")]
    assert "counted only 400 tokens" in failed["LLM", "takes a prompt as long as the agent's"]


def test_the_longest_prompt_follows_the_context_budget():
    # twice the budget of estimated tokens, in real tokens of our filings, plus the instructions
    assert longest_prompt(Settings.from_env({})) == int(2 * 6000 * 3.5 / 4.17) + 1000


def test_a_server_that_is_not_there_fails_every_check_and_says_why():
    results = check_all(_settings(models="http://127.0.0.1:9", llm="http://127.0.0.1:9"))
    assert len(results) == 14 and not any(r.ok for r in results)
    assert all("cannot connect" in r.detail for r in results)


def test_the_command_writes_a_report_without_the_key(models, llm, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(check_servers, "load_settings", lambda: _settings(models, llm))
    page = tmp_path / "report.md"
    assert main(["--report", str(page)]) == 0
    printed, text = capsys.readouterr().out, page.read_text()
    assert "All 14 checks passed." in printed and "**All 14 checks passed.**" in text
    assert f"| Embedder | stand-in-embedder | {models} |" in text
    assert f"| LLM | gemma-test | {llm} |" in text
    assert "50 tokens (`US_RAG_EMBED_MAXLEN`)" in text
    assert text.count("| pass |") == 14
    assert MADE_UP_KEY not in printed and MADE_UP_KEY not in text


def test_the_command_fails_when_a_check_fails_and_when_nothing_is_named(monkeypatch, capsys):
    monkeypatch.setattr(check_servers, "load_settings",
                        lambda: _settings(models="http://127.0.0.1:9"))
    assert main([]) == 1
    assert "8 of 8 checks failed." in capsys.readouterr().out
    monkeypatch.setattr(check_servers, "load_settings", _settings)
    assert main([]) == 2
    assert "No model server is named" in capsys.readouterr().err


def test_a_report_keeps_its_table_when_a_detail_holds_a_bar():
    result = check_servers.Result("LLM", "writes", False, "a | b")
    assert "| LLM | writes | **FAIL** | a / b |" in report(_settings(), [result])
