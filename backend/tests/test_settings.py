"""The "where things are" side: .env files -> Settings. Pure; no real .env is read."""

from __future__ import annotations

import os

import pytest

from us_rag.env import load_env, repo_root
from us_rag.settings import Settings, SettingsError


@pytest.fixture
def clean_env(monkeypatch):
    for key in ("R1_TEST_A", "R1_TEST_B", "R1_TEST_C"):
        # setenv first, so monkeypatch also removes whatever load_env adds
        monkeypatch.setenv(key, "x")
        monkeypatch.delenv(key)


def test_env_dev_beats_env_and_real_environment_beats_both(tmp_path, monkeypatch, clean_env):
    (tmp_path / ".env").write_text("R1_TEST_A=env\nR1_TEST_B=env\nR1_TEST_C=env\n")
    (tmp_path / ".env.dev").write_text("R1_TEST_A=dev\nR1_TEST_B=dev\n")
    monkeypatch.setattr("us_rag.env.repo_root", lambda: tmp_path)
    monkeypatch.setenv("R1_TEST_A", "shell")
    load_env()
    assert os.environ["R1_TEST_A"] == "shell"
    assert os.environ["R1_TEST_B"] == "dev"
    assert os.environ["R1_TEST_C"] == "env"


def test_blank_value_in_env_dev_does_not_hide_the_value_in_env(tmp_path, monkeypatch, clean_env):
    (tmp_path / ".env").write_text("R1_TEST_A=real\n")
    (tmp_path / ".env.dev").write_text("R1_TEST_A=\n")
    monkeypatch.setattr("us_rag.env.repo_root", lambda: tmp_path)
    load_env()
    assert os.environ["R1_TEST_A"] == "real"


def test_nothing_set_means_today_in_process_and_no_llm():
    s = Settings.from_env({})
    assert (s.embed_provider, s.rerank_provider, s.llm_provider) == ("in_process", "none", "none")
    assert s.configuration == "today"
    assert s.agent_enabled is False
    assert s.agent_max_steps == 6


URLS = {"EMBED_URL": "http://localhost:8081/", "RERANK_URL": "http://localhost:8082",
        "LLM_URL": "http://localhost:8083", "LLM_MODEL": "gemma"}


def test_a_url_selects_the_http_provider():
    s = Settings.from_env(URLS)
    assert (s.embed_provider, s.rerank_provider, s.llm_provider) == ("http", "http", "openai_compatible")
    assert s.embed_url == "http://localhost:8081"  # trailing slash removed


def _shipped_example(tmp_path, monkeypatch, **filled_in) -> Settings:
    """What a user gets who copies .env.dev.example and fills in some lines, read by the real
    loader."""
    text = (repo_root() / ".env.dev.example").read_text()
    for name, value in filled_in.items():
        assert text.count(f"\n{name}=\n") == 1, f"{name} is not a blank line in the example"
        text = text.replace(f"\n{name}=\n", f"\n{name}={value}\n")
    (tmp_path / ".env.dev").write_text(text)
    monkeypatch.setattr(os, "environ", {})
    load_env(tmp_path / ".env.dev")
    return Settings.from_env(os.environ)


def test_the_shipped_example_as_it_is_gives_the_defaults(tmp_path, monkeypatch):
    assert _shipped_example(tmp_path, monkeypatch) == Settings.from_env({})


def test_the_shipped_example_with_the_urls_filled_in_uses_them(tmp_path, monkeypatch):
    s = _shipped_example(tmp_path, monkeypatch, **URLS)
    assert (s.embed_provider, s.rerank_provider, s.llm_provider) == ("http", "http", "openai_compatible")
    assert (s.rerank_url, s.llm_url, s.llm_model) == (URLS["RERANK_URL"], URLS["LLM_URL"], "gemma")


@pytest.mark.parametrize("url, provider, value, use", [
    ("EMBED_URL", "EMBED_PROVIDER", "in_process", "http"),
    ("RERANK_URL", "RERANK_PROVIDER", "none", "http"),
    ("RERANK_URL", "RERANK_PROVIDER", "in_process", "http"),
    ("LLM_URL", "LLM_PROVIDER", "none", "openai_compatible"),
    ("LLM_URL", "LLM_PROVIDER", "gemini", "openai_compatible"),
])
def test_a_url_that_would_be_ignored_stops_the_start(url, provider, value, use):
    env = {url: "http://user:hunter2@localhost:1", provider: value, "GEMINI_API_KEY": "k"}
    with pytest.raises(SettingsError) as stopped:
        Settings.from_env(env)
    message = str(stopped.value)
    assert url in message and f"{provider}={value}" in message and use in message
    assert "hunter2" not in message
    assert Settings.from_env(env | {url: " "})  # blank means not set


def test_a_gemini_key_alone_never_switches_an_llm_on():
    s = Settings.from_env({"GEMINI_API_KEY": "k", "GEMINI_MODEL": "gemini-x"})
    assert s.llm_provider == "none"
    s = Settings.from_env({"GEMINI_API_KEY": "k", "GEMINI_MODEL": "gemini-x", "LLM_PROVIDER": "gemini"})
    assert (s.llm_provider, s.llm_model, s.judge_model) == ("gemini", "gemini-x", "gemini-x")


@pytest.mark.parametrize(
    ("env", "names"),
    [
        ({"LLM_PROVIDER": "magic"}, "LLM_PROVIDER"),
        ({"EMBED_PROVIDER": "http"}, "EMBED_URL"),
        ({"RERANK_PROVIDER": "http"}, "RERANK_URL"),
        ({"LLM_PROVIDER": "openai_compatible", "LLM_URL": "http://x/v1"}, "LLM_MODEL"),
        ({"LLM_PROVIDER": "gemini"}, "GEMINI_API_KEY"),
        ({"AGENT_MAX_STEPS": "many"}, "AGENT_MAX_STEPS"),
        ({"AGENT_MAX_STEPS": "0"}, "AGENT_MAX_STEPS"),
        ({"AGENT_ENABLED": "maybe"}, "AGENT_ENABLED"),
        ({"LLM_PRICE_PROMPT_PER_MILLION": "-1"}, "LLM_PRICE_PROMPT_PER_MILLION"),
    ],
)
def test_bad_settings_stop_with_a_message_naming_the_setting(env, names):
    with pytest.raises(SettingsError, match=names):
        Settings.from_env(env)


def test_llm_prices_are_unknown_until_set_and_may_be_zero():
    assert Settings.from_env({}).llm_price_prompt is None
    s = Settings.from_env({"LLM_PRICE_PROMPT_PER_MILLION": "0",
                           "LLM_PRICE_COMPLETION_PER_MILLION": "0.4"})
    assert (s.llm_price_prompt, s.llm_price_completion) == (0.0, 0.4)


def test_timeouts_share_one_default_and_can_differ():
    s = Settings.from_env({"MODEL_TIMEOUT_SECONDS": "10", "LLM_TIMEOUT_SECONDS": "90"})
    assert (s.embed_timeout, s.rerank_timeout, s.llm_timeout) == (10.0, 10.0, 90.0)


def test_secrets_never_appear_in_repr_or_public_dict():
    s = Settings.from_env({
        "GEMINI_API_KEY": "SECRET1", "LLM_API_KEY": "SECRET2", "LLM_PROVIDER": "gemini",
    })
    assert "SECRET" not in repr(s)
    assert "SECRET" not in str(s.public_dict())
