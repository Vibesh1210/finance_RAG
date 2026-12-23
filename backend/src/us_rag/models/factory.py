"""Settings -> models. The only place that decides which implementation is used."""

from __future__ import annotations

from functools import lru_cache

from us_rag.models.base import LLM, Embedder, ModelSet, Reranker
from us_rag.models.gemini_llm import GeminiLLM
from us_rag.models.http_embedder import HttpEmbedder
from us_rag.models.http_reranker import HttpReranker
from us_rag.models.in_process_embedder import InProcessEmbedder
from us_rag.models.in_process_reranker import InProcessReranker
from us_rag.models.openai_llm import OpenAICompatibleLLM
from us_rag.settings import Settings


def build_embedder(s: Settings) -> Embedder:
    if s.embed_provider == "http":
        return HttpEmbedder(url=s.embed_url, model=s.embed_model, max_tokens=s.embed_max_tokens,
                            timeout=s.embed_timeout)
    return InProcessEmbedder(model=s.embed_model, device=s.embed_device,
                             max_tokens=s.embed_max_tokens, batch_size=s.embed_batch)


def build_reranker(s: Settings) -> Reranker | None:
    if s.rerank_provider == "http":
        return HttpReranker(url=s.rerank_url, model=s.rerank_model, timeout=s.rerank_timeout)
    if s.rerank_provider == "in_process":
        return InProcessReranker(model=s.rerank_model, device=s.rerank_device,
                                 max_tokens=s.rerank_max_tokens, batch_size=s.rerank_batch)
    return None


def build_llm(s: Settings) -> LLM | None:
    if s.llm_provider == "openai_compatible":
        return OpenAICompatibleLLM(url=s.llm_url, model=s.llm_model, timeout=s.llm_timeout,
                                   max_output_tokens=s.llm_max_output_tokens, api_key=s.llm_api_key)
    if s.llm_provider == "gemini":
        return GeminiLLM(model=s.llm_model, api_key=s.gemini_api_key, timeout=s.llm_timeout,
                         max_output_tokens=s.llm_max_output_tokens)
    return None


def build_judge(s: Settings) -> LLM | None:
    if not s.gemini_api_key:
        return None
    return GeminiLLM(model=s.judge_model, api_key=s.gemini_api_key, timeout=s.llm_timeout,
                     max_output_tokens=s.llm_max_output_tokens)


@lru_cache(maxsize=4)
def build_models(settings: Settings) -> ModelSet:
    """One ModelSet per Settings value, kept for the life of the process. Cheap: nothing is
    loaded or contacted until a model is first used."""
    return ModelSet(embedder=build_embedder(settings), reranker=build_reranker(settings),
                    llm=build_llm(settings), judge=build_judge(settings))
