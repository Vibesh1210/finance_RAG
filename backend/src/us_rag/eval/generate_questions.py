"""Make the generated question set (HLD §12.1, R1_lld.md §14). Owner: engineer H.

Run once, by hand; the result is spot-checked by a person and then frozen as
golden/generated_v1.yaml. Rejected questions are kept, each with its reason.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import psycopg

from us_rag.eval.question_sets import Quote
from us_rag.models.base import LLM


@dataclass(frozen=True)
class SampledPassage:
    ticker: str
    accession: str
    doc_type: str
    section: str
    public_date: date  # the UTC date of knowledge_time
    text: str          # cut from the whole section, not taken from a chunk set


@dataclass(frozen=True)
class GeneratedQuestion:
    id: str            # G001, ...
    question: str
    as_of: date        # set by code: public_date + 1 day
    quotes: tuple[Quote, ...]
    group: str         # plain | copied_wording
    rejected: str | None = None  # quote_not_found | near_duplicate | leaks_answer | bad_reply


def sample_passages(conn: psycopg.Connection, *, per_company: int = 20,
                    seed: int = 1) -> list[SampledPassage]:
    """STUB. The same seed gives the same sample."""
    raise NotImplementedError("engineer H: sample_passages")


def write_question(llm: LLM, passage: SampledPassage) -> GeneratedQuestion:
    """STUB. Prompt "write_question", json_mode, for one passage."""
    raise NotImplementedError("engineer H: write_question")


def filter_questions(conn: psycopg.Connection, questions: Sequence[GeneratedQuestion],
                     passages: Sequence[SampledPassage]) -> list[GeneratedQuestion]:
    """STUB. Apply the filters of HLD §12.1 in order; returns all, rejected ones marked."""
    raise NotImplementedError("engineer H: filter_questions")
