"""Stage 5, generate: write the answer from the passages (HLD §8.4.5). Owner: engineer E."""

from __future__ import annotations

import re
from collections.abc import Sequence

from us_rag.models.base import ModelBadReply
from us_rag.prompts import load_prompt, run_prompt
from us_rag.query.stages.types import Draft, Passage, QuestionContext

NO_ANSWER = "NOT_IN_SOURCES"  # what prompts/generate.txt tells the LLM to reply
PASSAGES_SHOWN = 3

_BLOCK_TAG = re.compile(r"<\s*/?\s*(?:passages|answer)\s*>", re.IGNORECASE)
_BRACKETS = re.compile(r"\[[^\[\]]*\]")
_LABEL = re.compile(r"(?<!\w)p\d+\b", re.IGNORECASE)
_LABELS_ONLY = re.compile(r"\[\s*p\d+(?:(?:[\s,;&]|and)+p\d+)*\s*\]", re.IGNORECASE)


def without_block_tags(text: str) -> str:
    """Remove the tags that mark blocks in our prompts, so that untrusted text cannot close its
    own block. A space is left behind, so removing one tag cannot assemble another."""
    return _BLOCK_TAG.sub(" ", text)


def format_passages(passages: Sequence[Passage]) -> str:
    """The passages as an LLM sees them, each under a line with its label and origin."""
    return "\n\n".join(
        f"[{p.passage_id}] {p.doc_type}, {p.section}, "
        f"public since {p.knowledge_time.date().isoformat()}\n{without_block_tags(p.text)}"
        for p in passages)


def cited_labels(text: str) -> tuple[str, ...]:
    """Every passage label inside square brackets, in order of first use, real or invented."""
    return tuple(dict.fromkeys(
        label.lower() for group in _BRACKETS.findall(text) for label in _LABEL.findall(group)))


def _tidy_labels(text: str) -> str:
    """[P1; p2] and [p1 and p2] -> [p1, p2], the one form the pipeline can turn into citations."""
    return _LABELS_ONLY.sub(lambda m: f"[{', '.join(cited_labels(m.group()))}]", text)


def written(ctx: QuestionContext, passages: Sequence[Passage], feedback: str | None = None) -> Draft:
    """An answer written by the LLM, with citations as passage labels ([p2]).

    `feedback` holds the reasons the check rejected the previous answer. `cited` includes labels
    that do not exist, so that the check can reject them. Without an LLM this raises
    ModelUnavailable, and the pipeline falls back to `passages`.
    """
    llm = ctx.require_llm()
    retry = "" if not feedback else (
        "Your previous answer was rejected for these reasons:\n"
        f"{without_block_tags(feedback)}\nWrite a new answer that corrects them.\n")
    reply = run_prompt(llm, ctx.trace, "generate", question=ctx.question, as_of=ctx.as_of,
                       passages=format_passages(passages), feedback=retry)
    text = _tidy_labels(reply.text.strip())
    if not text:
        raise ModelBadReply(llm.name, "prompt generate", "the reply was empty")
    return Draft(text=text, mode="written", cited=cited_labels(text), no_answer=NO_ANSWER in text,
                 prompt_version=load_prompt("generate").version, reply=reply)


def passages(ctx: QuestionContext, passages: Sequence[Passage], feedback: str | None = None) -> Draft:
    """No LLM: the best passages themselves. Correct by construction, so it is not checked."""
    shown = passages[:PASSAGES_SHOWN]
    blocks = [f"[{p.passage_id}] {p.text}" for p in shown]
    text = "No language model was used. The most relevant passages are:\n\n" + "\n\n".join(blocks)
    return Draft(text=text, mode="passages", cited=tuple(p.passage_id for p in shown))


VERSIONS = {"written": written, "passages": passages}
