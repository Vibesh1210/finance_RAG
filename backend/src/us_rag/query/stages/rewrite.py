"""Stage 1, rewrite: turn the question into one or more search texts (HLD §8.4.1).
Owner: engineer C."""

from __future__ import annotations

from us_rag.query.stages.types import QuestionContext, SearchQuery


def off(ctx: QuestionContext) -> list[SearchQuery]:
    """Search with the question as typed."""
    return [SearchQuery(ctx.question)]


def multi_query(ctx: QuestionContext) -> list[SearchQuery]:
    """The original question first, then up to 3 paraphrases.

    run_prompt(ctx.require_llm(), ctx.trace, "rewrite_multi_query", question=..., count=3).
    One phrasing per line; strip list markers, drop blanks and case-insensitive duplicates.
    kind="paraphrase". No usable line at all: return just the original.
    """
    raise NotImplementedError("engineer C: rewrite multi_query")


def hyde(ctx: QuestionContext) -> list[SearchQuery]:
    """The original question, then one imagined answer used only as search text.

    run_prompt(..., "rewrite_hyde", question=...). kind="hypothetical", keyword=False.
    The imagined text is never shown to the user and never becomes a Passage.
    """
    raise NotImplementedError("engineer C: rewrite hyde")


def decompose(ctx: QuestionContext) -> list[SearchQuery]:
    """One search per company, without an LLM: the router already knows the companies.

    With two or more ctx.company_ids: one SearchQuery per company, each with the full question
    text, company_ids=(that one,), kind="per_company". Otherwise the same as `off`.
    """
    raise NotImplementedError("engineer C: rewrite decompose")


VERSIONS = {"off": off, "multi_query": multi_query, "hyde": hyde, "decompose": decompose}
