"""The LLM judge and its calibration (R1_lld.md §14). Owner: engineer H."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from us_rag.models.base import LLM


@dataclass(frozen=True)
class Judgement:
    claims_supported: int
    claims_total: int
    relevance: str  # yes | partly | no
    comment: str
    prompt_version: str
    judge_model: str

    @property
    def faithfulness(self) -> float | None:
        return self.claims_supported / self.claims_total if self.claims_total else None


def judge_answer(judge: LLM, question: str, passages: Sequence[str], answer: str) -> Judgement:
    """STUB. Prompt "judge", json_mode. Never called for numbers-lane answers. A reply that is
    not valid JSON raises ModelBadReply; ModelQuotaExceeded passes through, and the runner
    then saves its progress and stops so the run can resume later."""
    raise NotImplementedError("engineer H: judge_answer")


def agreement(human: Sequence[tuple[bool, str]], judge: Sequence[Judgement]) -> str:
    """STUB. "x of n" answers where both agree on (every claim supported?, relevance). The human
    grades come from golden/graded_answers_v0.yaml, written before seeing the judge's."""
    raise NotImplementedError("engineer H: agreement")
