"""Stage 5, generate: write the answer from the passages (HLD §8.4.5). Owner: engineer E."""

from __future__ import annotations

from collections.abc import Sequence

from us_rag.query.stages.types import Draft, Passage, QuestionContext

NO_ANSWER = "NOT_IN_SOURCES"  # what prompts/generate.txt tells the LLM to reply
PASSAGES_SHOWN = 3


def written(ctx: QuestionContext, passages: Sequence[Passage], feedback: str | None = None) -> Draft:
    """An answer written by the LLM, with citations as passage labels ([p2]).

    run_prompt(ctx.require_llm(), ctx.trace, "generate", question=, as_of=, passages=, feedback=).
    - passages: each as `[p1] <doc_type>, <section>, public since <date>` then its text. Remove
      any "</passages>" from filing text, so a passage cannot close its own block.
    - feedback: "" on the first try; on the retry, a line saying the last answer was rejected,
      followed by the given text.
    - cited: the labels in order of first use, including ones that do not exist, so that the
      check can reject them. "[p1, p2]" counts as two.
    - no_answer: True when the reply contains NO_ANSWER.
    - An empty reply raises ModelBadReply. Do not add the posture line; the pipeline does.
    """
    ctx.require_llm()  # first: without an LLM the pipeline falls back to `passages`
    raise NotImplementedError("engineer E: generate written")


def passages(ctx: QuestionContext, passages: Sequence[Passage], feedback: str | None = None) -> Draft:
    """No LLM: the best passages themselves. Correct by construction, so it is not checked."""
    shown = passages[:PASSAGES_SHOWN]
    blocks = [f"[{p.passage_id}] {p.text}" for p in shown]
    text = "No language model was used. The most relevant passages are:\n\n" + "\n\n".join(blocks)
    return Draft(text=text, mode="passages", cited=tuple(p.passage_id for p in shown))


VERSIONS = {"written": written, "passages": passages}
