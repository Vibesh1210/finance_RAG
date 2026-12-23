"""The agent loop and its final check (R1_lld.md §12). Owner: engineer G."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime

from us_rag.agent.types import ResultList
from us_rag.query.stages.types import CheckResult, LaneResult, QuestionContext


def run_agent(ctx: QuestionContext) -> LaneResult:
    """STUB. Answer ctx.question with at most ctx.settings.agent_max_steps LLM replies.

    One step = one LLM reply (run_prompt "agent_step", json_mode=True). For each step:
    - an unusable reply: its error becomes the next step's feedback; the step is used up;
    - the same tool with the same arguments: not run again, feedback names the earlier result;
    - a tool: results get their IDs from ResultList; a ToolError becomes feedback;
    - clarify: LaneResult("clarify", question, reason="agent_question");
    - finish: check_agent_answer. Failed: one more try with the feedback, if a step is left;
      a second failure abstains with reason "check_failed: <kinds>".
    Out of steps: abstain with reason "step_budget", listing the labels of what was found.

    Each step appends to ctx.trace.agent_steps:
        {"step", "action", "arguments", "result_ids", "error", "ms"}
    and each check to ctx.trace.checks as {"lane": "agent", "attempt", "ok", "failures", ...},
    in the shape pipeline.py uses.
    An answer: [r1] and [p2] replaced by their citations, POSTURE added, `numbers` = the
    NumberResults cited. A ModelError from the LLM passes through, at any step: ask() then
    sends the question to the text lane, or stops in strict mode.
    """
    raise NotImplementedError("engineer G: run_agent")


def check_agent_answer(answer: str, citations: Sequence[str], results: ResultList,
                       question: str, as_of: date | datetime) -> CheckResult:
    """STUB. The same promises as the text lane's check, against tool results.

    Citations: at least one; every ID in the text or in `citations` exists.
    Numbers: each extract_numbers mention satisfies matches_value for some number result
    (rounding allowed), or matches_text for a passage cited in the text. is_non_claim excuses
    a year from the question or as-of date; a year in a result's period or period_end passes.
    """
    raise NotImplementedError("engineer G: check_agent_answer")
