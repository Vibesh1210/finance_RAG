"""Settings: WHERE things are (addresses, providers, model names, limits, folders).

WHICH version of each stage runs is a configuration (`configurations.py`), never a setting.
Every setting is documented in `.env.dev.example`; R1_lld.md §4 is the reference table.

`Settings.from_env(mapping)` is pure, so tests pass a plain dict. `load_settings()` is the
only function that reads the real `.env.dev` / `.env` / environment.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from us_rag.env import load_env, repo_root

EMBED_PROVIDERS = ("in_process", "http")
RERANK_PROVIDERS = ("none", "in_process", "http")
LLM_PROVIDERS = ("none", "openai_compatible", "gemini")

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-lite"  # ADR-0008
_SECRET_FIELDS = ("llm_api_key", "gemini_api_key")


class SettingsError(ValueError):
    """A setting is missing or impossible. The message names the setting."""


@dataclass(frozen=True)
class Settings:
    # embedder (turns text into vectors)
    embed_provider: str = "in_process"
    embed_url: str | None = None
    embed_model: str = "BAAI/bge-m3"
    embed_max_tokens: int = 2048
    embed_device: str = "cpu"
    embed_batch: int = 8
    embed_timeout: float = 30.0
    # reranker (re-reads the best results)
    rerank_provider: str = "none"
    rerank_url: str | None = None
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_max_tokens: int = 2048
    rerank_device: str = "cpu"
    rerank_batch: int = 4
    rerank_timeout: float = 60.0
    # working LLM (writes, rewrites, plans)
    llm_provider: str = "none"
    llm_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = field(default=None, repr=False)
    llm_timeout: float = 120.0
    llm_max_output_tokens: int = 1024
    # USD per million tokens, for the cost of an evaluation run; None = not known
    llm_price_prompt: float | None = None
    llm_price_completion: float | None = None
    # judge: used only with JUDGE=gemini; by default a Claude Code agent grades (ADR-0031)
    judge_model: str = DEFAULT_GEMINI_MODEL
    gemini_api_key: str | None = field(default=None, repr=False)
    # behaviour that depends on the machine or the model, not on the experiment
    configuration: str = "today"
    agent_enabled: bool = False
    agent_max_steps: int = 6
    context_token_budget: int = 6000
    # folders
    trace_dir: Path = Path("traces")
    eval_dir: Path = Path("evaluation_results")

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        def text(name: str, default: str | None = None) -> str | None:
            return (env.get(name) or "").strip() or default

        def url(name: str) -> str | None:
            value = text(name)
            return value.rstrip("/") if value else None

        def number(name: str, default: float, kind: type = int):
            raw = text(name)
            if raw is None:
                return default
            try:
                value = kind(raw)
            except ValueError:
                raise SettingsError(f"{name}={raw!r} is not a number") from None
            if value <= 0:
                raise SettingsError(f"{name}={raw!r} must be greater than zero")
            return value

        def price(name: str) -> float | None:
            return 0.0 if text(name) in ("0", "0.0") else number(name, None, float)

        def flag(name: str, default: bool) -> bool:
            raw = (text(name) or "").lower()
            if not raw:
                return default
            if raw in ("true", "1", "yes", "on"):
                return True
            if raw in ("false", "0", "no", "off"):
                return False
            raise SettingsError(f"{name}={raw!r} must be true or false")

        def choice(name: str, allowed: tuple[str, ...], default: str) -> str:
            value = text(name, default)
            if value not in allowed:
                raise SettingsError(f"{name}={value!r} must be one of {', '.join(allowed)}")
            return value

        def folder(name: str, default: str) -> Path:
            path = Path(text(name, default))
            return path if path.is_absolute() else repo_root() / path

        shared_timeout = number("MODEL_TIMEOUT_SECONDS", 0.0, float) or None
        gemini_model = text("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        embed_url, rerank_url, llm_url = url("EMBED_URL"), url("RERANK_URL"), url("LLM_URL")
        llm_provider = choice(
            "LLM_PROVIDER", LLM_PROVIDERS, "openai_compatible" if llm_url else "none")
        settings = cls(
            embed_provider=choice(
                "EMBED_PROVIDER", EMBED_PROVIDERS, "http" if embed_url else "in_process"),
            embed_url=embed_url,
            embed_model=text("EMBED_MODEL", cls.embed_model),
            # the three US_RAG_EMBED_* names are the ones ingestion already uses (ADR-0011)
            embed_max_tokens=number("US_RAG_EMBED_MAXLEN", cls.embed_max_tokens),
            embed_device=text("US_RAG_EMBED_DEVICE", cls.embed_device),
            embed_batch=number("US_RAG_EMBED_BATCH", cls.embed_batch),
            embed_timeout=number("EMBED_TIMEOUT_SECONDS", shared_timeout or cls.embed_timeout, float),
            rerank_provider=choice(
                "RERANK_PROVIDER", RERANK_PROVIDERS, "http" if rerank_url else "none"),
            rerank_url=rerank_url,
            rerank_model=text("RERANK_MODEL", cls.rerank_model),
            rerank_max_tokens=number("RERANK_MAX_TOKENS", cls.rerank_max_tokens),
            rerank_device=text("RERANK_DEVICE", cls.rerank_device),
            rerank_batch=number("RERANK_BATCH", cls.rerank_batch),
            rerank_timeout=number("RERANK_TIMEOUT_SECONDS", shared_timeout or cls.rerank_timeout, float),
            llm_provider=llm_provider,
            llm_url=llm_url,
            llm_model=text("LLM_MODEL", gemini_model if llm_provider == "gemini" else None),
            llm_api_key=text("LLM_API_KEY"),
            llm_timeout=number("LLM_TIMEOUT_SECONDS", shared_timeout or cls.llm_timeout, float),
            llm_max_output_tokens=number("LLM_MAX_OUTPUT_TOKENS", cls.llm_max_output_tokens),
            llm_price_prompt=price("LLM_PRICE_PROMPT_PER_MILLION"),
            llm_price_completion=price("LLM_PRICE_COMPLETION_PER_MILLION"),
            judge_model=text("JUDGE_MODEL", gemini_model),
            gemini_api_key=text("GEMINI_API_KEY"),
            configuration=text("RAG_CONFIGURATION", cls.configuration),
            agent_enabled=flag("AGENT_ENABLED", cls.agent_enabled),
            agent_max_steps=number("AGENT_MAX_STEPS", cls.agent_max_steps),
            context_token_budget=number("CONTEXT_TOKEN_BUDGET", cls.context_token_budget),
            trace_dir=folder("TRACE_DIR", "traces"),
            eval_dir=folder("EVAL_DIR", "evaluation_results"),
        )
        settings._validate()
        return settings

    def _validate(self) -> None:
        needed = [
            (self.embed_provider == "http" and not self.embed_url, "EMBED_URL", "EMBED_PROVIDER=http"),
            (self.rerank_provider == "http" and not self.rerank_url, "RERANK_URL", "RERANK_PROVIDER=http"),
            (self.llm_provider == "openai_compatible" and not self.llm_url, "LLM_URL",
             "LLM_PROVIDER=openai_compatible"),
            (self.llm_provider == "openai_compatible" and not self.llm_model, "LLM_MODEL",
             "LLM_PROVIDER=openai_compatible"),
            (self.llm_provider == "gemini" and not self.gemini_api_key, "GEMINI_API_KEY",
             "LLM_PROVIDER=gemini"),
        ]
        for missing, name, because in needed:
            if missing:
                raise SettingsError(f"{name} is required when {because}")
        # a URL nobody uses means the person expected a server and would get something else
        for url, name, provider, uses_it in (
                (self.embed_url, "EMBED", self.embed_provider, "http"),
                (self.rerank_url, "RERANK", self.rerank_provider, "http"),
                (self.llm_url, "LLM", self.llm_provider, "openai_compatible")):
            if url and provider != uses_it:
                raise SettingsError(
                    f"{name}_URL is set, but {name}_PROVIDER={provider} does not use it. Remove "
                    f"{name}_PROVIDER (a URL alone selects {uses_it}), or leave {name}_URL blank")

    def public_dict(self) -> dict:
        """The settings without secrets, safe to write into a trace or a results folder."""
        return {k: str(v) if isinstance(v, Path) else v
                for k, v in asdict(self).items() if k not in _SECRET_FIELDS}


def load_settings() -> Settings:
    """Settings from the real environment, `.env.dev` and `.env` (in that order of priority)."""
    load_env()
    return Settings.from_env(os.environ)
