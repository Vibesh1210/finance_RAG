"""Stage 1, rewrite: turn the question into one or more search texts (HLD §8.4.1).

multi_query and hyde also search the question as typed, for all the question's companies, so a
bad rewrite cannot lose what that finds. decompose does not: it searches the typed question once
per company, and no longer over all of them together. A missing or failing LLM, or a reply without usable text, raises ModelError. The pipeline then
runs `off` and records it; in strict mode it stops."""

from __future__ import annotations

import re

from us_rag.models.base import ModelBadReply
from us_rag.prompts import run_prompt
from us_rag.query.stages.types import QuestionContext, SearchQuery

PARAPHRASES = 3

# "1. ", "2) ", "(3) ", "- ", "* ", "• "; not "10-K" or "3.5%"
_LIST_MARKER = re.compile(r"^\s*(?:\(?\d{1,2}[.):]|[-*•–])\s+")


_YEAR = re.compile(r"(?<![\d,.])(?:19|20)\d\d(?!\d|,\d)")
_SHORT_YEAR = re.compile(r"\bFY ?['’]?(\d\d)(?!\d)", re.IGNORECASE)


def off(ctx: QuestionContext) -> list[SearchQuery]:
    """Search with the question as typed."""
    return [SearchQuery(ctx.question)]


def multi_query(ctx: QuestionContext) -> list[SearchQuery]:
    """The original question first, then up to 3 paraphrases written by the LLM."""
    llm = ctx.require_llm()
    reply = run_prompt(llm, ctx.trace, "rewrite_multi_query",
                       question=ctx.question, count=PARAPHRASES)
    phrasings = _phrasings(reply.text, ctx.question)[:PARAPHRASES]
    if not phrasings:
        raise ModelBadReply(llm.name, "prompt rewrite_multi_query", "no usable line in the reply")
    return [SearchQuery(ctx.question), *(SearchQuery(p, "paraphrase") for p in phrasings)]


def multi_query_checked(ctx: QuestionContext) -> list[SearchQuery]:
    """multi_query without the wordings that name a year the question does not. The prompt asks
    the LLM to keep the period, and it still changed the year in 36 of 258 wordings. If none is
    left, the plain question is searched: that is this version at work, not a fallback. The LLM's
    whole reply is in the trace."""
    original, *wordings = multi_query(ctx)
    asked = _years(ctx.question)
    return [original, *(w for w in wordings if _years(w.text) <= asked)]


def _years(text: str) -> set[str]:
    """{"2025"} for "fiscal 2025", "FY2025" and "FY25"."""
    return {*_YEAR.findall(text), *(f"20{short}" for short in _SHORT_YEAR.findall(text))}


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
    llm = ctx.require_llm()
    reply = run_prompt(llm, ctx.trace, "rewrite_hyde", question=ctx.question)
    imagined = " ".join(reply.text.split())
    if not _has_words(imagined):
        raise ModelBadReply(llm.name, "prompt rewrite_hyde", "the reply has no text")
    return [SearchQuery(ctx.question), SearchQuery(imagined, "hypothetical", keyword=False)]


def decompose(ctx: QuestionContext) -> list[SearchQuery]:
    """One search per company with the full question text, so that one company's passages
    cannot crowd out another's. Needs no LLM: the router already knows the companies. With
    fewer than two companies it is the same as `off`."""
    companies = dict.fromkeys(ctx.company_ids)
    if len(companies) < 2:
        return off(ctx)
    return [SearchQuery(ctx.question, "per_company", (company,)) for company in companies]


VERSIONS = {"off": off, "multi_query": multi_query, "multi_query_checked": multi_query_checked,
            "hyde": hyde, "decompose": decompose}
