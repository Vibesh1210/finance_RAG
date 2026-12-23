"""Stage 6, check: stop unsupported statements before they reach the user (HLD §8.4.6).
Owner: engineer E. The rules are in R1_lld.md §9. Only written drafts are checked."""

from __future__ import annotations

from collections.abc import Sequence

from us_rag.query.stages.types import CheckResult, Draft, Passage, QuestionContext


def standard(ctx: QuestionContext, draft: Draft, passages: Sequence[Passage]) -> CheckResult:
    """The two checks done by code. Report every failure, not only the first.

    Citations: at least one; every label in draft.cited is one of `passages`; no filing ID
    appears in the text that is not among the passages.
    Numbers (query/numbers_in_text.py): each extract_numbers(draft.text) mention must satisfy
    matches_text against the text of at least one CITED passage. is_non_claim excuses a year
    from the question or the as-of date (list it in numbers_excused); any other year may match
    ANY supplied passage.
    """
    raise NotImplementedError("engineer E: check standard")


def with_groundedness(ctx: QuestionContext, draft: Draft,
                      passages: Sequence[Passage]) -> CheckResult:
    """`standard`, then, only if that passes, an LLM reads each claim against the passages.

    run_prompt(ctx.require_llm(), ctx.trace, "check_groundedness", json_mode=True, ...). Each
    unsupported claim is one CheckFailure(kind="groundedness"). A reply that is not valid JSON
    raises ModelBadReply (never a pass).
    """
    raise NotImplementedError("engineer E: check with_groundedness")


VERSIONS = {"standard": standard, "with_groundedness": with_groundedness}
