"""Stage 1, rewrite: turn the question into one or more search texts (HLD §8.4.1).

The question as typed is always searched too, so a bad rewrite cannot lose what it finds. A
missing or failing LLM raises ModelError, and the pipeline then runs `off`."""

from __future__ import annotations

import re

from us_rag.prompts import run_prompt
from us_rag.query.stages.types import QuestionContext, SearchQuery

PARAPHRASES = 3

# "1. ", "2) ", "(3) ", "- ", "* ", "• "; not "10-K" or "3.5%"
_LIST_MARKER = re.compile(r"^\s*(?:\(?\d{1,2}[.):]|[-*•–])\s+")


def off(ctx: QuestionContext) -> list[SearchQuery]:
    """Search with the question as typed."""
    return [SearchQuery(ctx.question)]


def multi_query(ctx: QuestionContext) -> list[SearchQuery]:
    """The original question first, then up to 3 paraphrases written by the LLM."""
    reply = run_prompt(ctx.require_llm(), ctx.trace, "rewrite_multi_query",
                       question=ctx.question, count=PARAPHRASES)
    phrasings = _phrasings(reply.text, ctx.question)[:PARAPHRASES]
    if not phrasings:
        ctx.fallback("rewrite: multi_query -> plain question (no usable line in the reply)")
    return [SearchQuery(ctx.question), *(SearchQuery(p, "paraphrase") for p in phrasings)]


def _phrasings(reply: str, question: str) -> list[str]:
    """One per line, without list markers, quotation marks, headings or repeats."""
    seen, kept = {question.strip().casefold()}, []
    for line in reply.splitlines():
        text = _LIST_MARKER.sub("", line).strip().strip('"“”').strip()
        if not _has_words(text) or text.endswith(":") or text.casefold() in seen:
            continue
        seen.add(text.casefold())
        kept.append(text)
    return kept


def _has_words(text: str) -> bool:
    return any(character.isalpha() for character in text)


def hyde(ctx: QuestionContext) -> list[SearchQuery]:
    """The original question, then one imagined answer used only as search text, and only for
    meaning search. It is never shown to the user and never becomes a Passage."""
    reply = run_prompt(ctx.require_llm(), ctx.trace, "rewrite_hyde", question=ctx.question)
    imagined = " ".join(reply.text.split())
    if not _has_words(imagined):
        ctx.fallback("rewrite: hyde -> plain question (the reply has no text)")
        return off(ctx)
    return [SearchQuery(ctx.question), SearchQuery(imagined, "hypothetical", keyword=False)]


def decompose(ctx: QuestionContext) -> list[SearchQuery]:
    """One search per company with the full question text, so that one company's passages
    cannot crowd out another's. Needs no LLM: the router already knows the companies. With
    fewer than two companies it is the same as `off`."""
    companies = dict.fromkeys(ctx.company_ids)
    if len(companies) < 2:
        return off(ctx)
    return [SearchQuery(ctx.question, "per_company", (company,)) for company in companies]


VERSIONS = {"off": off, "multi_query": multi_query, "hyde": hyde, "decompose": decompose}
