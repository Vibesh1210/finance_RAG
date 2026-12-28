"""Phase 5 answer pipeline (design §6.0/§6.4): route → fetch → generate → verify.

This is the M0 entry point, kept as it was because gates 4 and 5 and earlier callers use it.
New code calls `query/ask.py:ask()`, which adds configurations, the six text stages, the
agent lane and tracing (R1_lld.md §3). The numbers lane is shared: `query/numbers.py`.

The full answer contract for M0:
- numbers come from the deterministic executor (Phase 4), never the LLM (no-LLM-arithmetic);
- every emitted number is verifier-checked (Phase 4 verifier) — mismatch → abstain;
- every number is cited `[accession · period · as-of]`;
- unanswerable classes get a typed refusal; ambiguous questions get a clarification;
- outputs are sourced decision-support, never advice (posture guard, §1.4).

Generation is LLM-injectable: `generate_fn` defaults to None (no external call — narrative
answers return a grounded, cited summary), so the M0 gate runs fixtures-only. With
`generate_fn=gemini_generate` an LLM writes the narrative answer; it then has to pass the same
code check as in `ask()` (`stages/check.py:standard`), without a second try: a number or a
citation that the passages do not support means `abstained`.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import date, datetime

import psycopg

from us_rag.configurations import get_configuration
from us_rag.entities import resolve_one
from us_rag.models.base import ModelSet
from us_rag.query.numbers import answer_metric, extract_metric_key, extract_period
from us_rag.query.numbers import as_reported as _as_reported
from us_rag.query.retrieve import retrieve
from us_rag.query.router import route
from us_rag.query.stages import check
from us_rag.query.stages.generate import cited_labels
from us_rag.query.stages.pipeline import render_citations
from us_rag.query.stages.types import Draft, Passage, QuestionContext
from us_rag.query.types import POSTURE, Answer
from us_rag.settings import Settings
from us_rag.trace import Trace

__all__ = ["POSTURE", "Answer", "_as_reported", "answer", "extract_metric_key",
           "extract_period", "gemini_generate"]


def _company_ids(conn, tickers):
    return [resolve_one(conn, t).company_id for t in tickers] or None


def _narrative_answer(conn, question, decision, as_of, generate_fn) -> Answer:
    hits = retrieve(conn, question, as_of=as_of, top_k=8, company_ids=_company_ids(conn, decision.tickers))
    if not hits:
        return Answer("abstained", decision.route, "No relevant passages were found as of that date.",
                      reason="no retrieval hits")
    if generate_fn is not None:
        return _written_answer(conn, question, decision, as_of, hits[:6], generate_fn)
    # fixtures-only default: grounded, cited summary without an LLM call
    citations = [f"[{h.accession} · {h.section}]" for h in hits[:3]]
    srcs = ", ".join(f"{h.section} of {h.accession}" for h in hits[:3])
    text = f"Relevant disclosure is in {srcs} (as of {as_of}). {POSTURE}"
    return Answer("answered", decision.route, text, citations)


def _written_answer(conn, question, decision, as_of, hits, generate_fn) -> Answer:
    """The LLM's reply, if it passes the check of the text lane. The reply cites
    [accession · section]; the check knows passages by label, so each citation is first turned
    into the labels of every passage from that place, and afterwards back."""
    evidence = [{"accession": h.accession, "section": h.section, "text": h.text} for h in hits]
    passages = {f"p{n}": Passage(f"p{n}", h.accession, h.company_id, h.doc_type, h.section,
                                 h.knowledge_time, h.text, (h.chunk_id,), 0)
                for n, h in enumerate(hits, 1)}
    text = (generate_fn(question, evidence) or "").strip()
    for citation in dict.fromkeys(p.citation for p in passages.values()):
        labels = ", ".join(label for label, p in passages.items() if p.citation == citation)
        text = text.replace(citation, f"[{labels}]")
    draft = Draft(text, "written", cited_labels(text))
    ctx = QuestionContext(conn=conn, question=question, as_of=as_of,
                          configuration=get_configuration("today"), settings=Settings(),
                          models=ModelSet(), trace=Trace(question, as_of))
    ctx.trace.chunk_set = {"table_name": "chunks"}  # where retrieve() searches
    result = check.standard(ctx, draft, list(passages.values()))
    if not result.ok:
        kinds = ", ".join(sorted({f.kind for f in result.failures}))
        return Answer("abstained", decision.route,
                      "I found relevant passages, but could not write an answer that they support.",
                      reason=f"check_failed: {kinds}")
    return Answer("answered", decision.route, f"{render_citations(text, passages)} {POSTURE}",
                  list(dict.fromkeys(passages[label].citation for label in draft.cited)))


def answer(
    conn: psycopg.Connection, question: str, *, as_of: date | datetime,
    generate_fn: Callable[[str, list], str] | None = None,
) -> Answer:
    """Route the question and produce a verified, cited answer — or a typed refusal /
    clarification. `as_of` is required (every answer is point-in-time)."""
    decision = route(conn, question)
    if decision.route in ("unanswerable", "graph"):
        return Answer("refused", decision.route, f"I can't answer that — {decision.reason}.", reason=decision.reason)
    if decision.route == "clarify":
        return Answer("clarify", decision.route, f"That's ambiguous: {decision.reason}. Could you specify?",
                      reason=decision.reason)
    if decision.route == "metric":
        return answer_metric(conn, question, decision, as_of).answer
    return _narrative_answer(conn, question, decision, as_of, generate_fn)


def gemini_generate(question: str, evidence: list[dict]) -> str:
    """Real narrative synthesis over retrieved passages (Gemini, ADR-0008). Opt-in —
    never called by the fixtures-only gate. Instructed to cite and to invent no numbers;
    `answer()` checks that it did."""
    from google import genai

    client = genai.Client()
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash-lite")
    passages = "\n\n".join(f"[{e['accession']} · {e['section']}]\n{e['text'][:1500]}" for e in evidence)
    prompt = (
        "Answer the question using ONLY the passages below. Cite the [accession · section] you "
        "used. If the passages do not answer it, say so plainly. Do NOT state any number that is "
        f"not present verbatim in a passage.\n\nQuestion: {question}\n\nPassages:\n{passages}"
    )
    return client.models.generate_content(model=model, contents=prompt).text
