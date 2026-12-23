"""The "where things are" side: .env files -> Settings. Pure; no real .env is read."""

from __future__ import annotations

import os

import pytest

from us_rag.env import load_env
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


def test_a_url_selects_the_http_provider():
    s = Settings.from_env({
        "EMBED_URL": "http://localhost:8081/", "RERANK_URL": "http://localhost:8082",
        "LLM_URL": "http://localhost:8083/v1", "LLM_MODEL": "gemma",
    })
    assert (s.embed_provider, s.rerank_provider, s.llm_provider) == ("http", "http", "openai_compatible")
    assert s.embed_url == "http://localhost:8081"  # trailing slash removed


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
