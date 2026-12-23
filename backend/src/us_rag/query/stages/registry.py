"""Version name -> function, for each stage. Do not edit when adding a version: each stage
module lists its own VERSIONS, and the allowed names are in `configurations.VERSIONS`."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from us_rag.configurations import Configuration
from us_rag.query.stages import check, context, generate, rerank, rewrite, search

REGISTRY: dict[str, dict[str, Callable | None]] = {
    "rewrite": rewrite.VERSIONS,
    "keyword": search.VERSIONS,
    "rerank": rerank.VERSIONS,
    "context": context.VERSIONS,
    "generate": generate.VERSIONS,
    "check": check.VERSIONS,
}


@dataclass(frozen=True)
class StageSet:
    """The six functions one configuration uses. Tests build their own with fake stages."""

    rewrite: Callable   # (ctx) -> list[SearchQuery]
    search: Callable    # (ctx, queries) -> list[Candidate]
    rerank: Callable    # (ctx, candidates) -> list[Candidate]
    context: Callable   # (ctx, candidates) -> list[Passage]
    generate: Callable  # (ctx, passages, feedback) -> Draft
    check: Callable     # (ctx, draft, passages) -> CheckResult


def select_stages(configuration: Configuration) -> StageSet:
    return StageSet(
        rewrite=REGISTRY["rewrite"][configuration.rewrite],
        search=search.search,  # one function; it reads meaning/keyword from the configuration
        rerank=REGISTRY["rerank"][configuration.rerank],
        context=REGISTRY["context"][configuration.context],
        generate=REGISTRY["generate"][configuration.generate],
        check=REGISTRY["check"][configuration.check],
    )
