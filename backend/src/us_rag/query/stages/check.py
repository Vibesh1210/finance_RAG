"""Stage 6, check: stop unsupported statements before they reach the user (HLD §8.4.6).
The rules are in R1_lld.md §9. Only written drafts are checked.

The promise: no number and no citation reaches the user unless code found it in a passage the
LLM was given. When a form of writing is unclear, the check rejects it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import replace

from psycopg import sql

from us_rag.models.base import ModelBadReply
from us_rag.prompts import run_prompt
from us_rag.query.numbers_in_text import (
    ABSENT,
    NO_SCALE,
    NumberMention,
    contains_joined,
    extract_numbers,
    is_non_claim,
    joined_numbers,
    scale_stated_above,
    stated_scales,
    text_mismatch,
)
from us_rag.query.stages.generate import (
    NO_ANSWER,
    cited_labels,
    format_passages,
    without_block_tags,
)
from us_rag.query.stages.types import (
    CheckFailure,
    CheckResult,
    Draft,
    Passage,
    QuestionContext,
)

_BRACKETS = re.compile(r"\[[^\[\]]*\]")
_LABEL_CITATION = re.compile(r"\[\s*p\d+(?:\s*,\s*p\d+)*\s*\]")  # what the pipeline can render
_FILING_ID = re.compile(r"(?<!\d)\d{10}-\d{2}-\d{6}(?!\d)")

_REPEAT_KEY = 12  # characters: a shorter repeat is not looked for, and does no harm

_FENCE = re.compile(r"```(?:json)?\s*\n(.*)\n\s*```", re.DOTALL)


def standard(ctx: QuestionContext, draft: Draft, passages: Sequence[Passage]) -> CheckResult:
    """The checks done by code. Every failure is reported, each one once.

    Complete: a reply that stopped at the output limit is never shown as an answer.
    Citations: at least one label; every label is one of `passages`; every filing ID belongs to
    one of them; square brackets hold nothing else.
    Numbers: each must be in a CITED passage, which must also state its scale (million, %). A
    year from the question or the as-of date is excused; any other year may be in ANY supplied
    passage. The rules for reading and comparing are in query/numbers_in_text.py.
    A cited passage often lacks the scale note of its table, because the note was cut into the
    chunk before. Then the text above it in the same section of the same filing is read too.
    """
    cited = tuple(dict.fromkeys((*draft.cited, *cited_labels(draft.text))))
    failures = _citation_failures(draft.text, cited, passages)
    number_failures, checked, excused = _check_numbers(ctx, draft.text, cited, passages)
    if draft.reply is not None and draft.reply.finish_reason == "length":
        failures.append(CheckFailure("cut_off", "The answer was cut off at the length limit. "
                                     "Write a shorter answer, and finish it."))
    failures = list(dict.fromkeys(failures + number_failures))
    return CheckResult(ok=not failures, failures=tuple(failures), numbers_checked=checked,
                       numbers_excused=excused)


def _citation_failures(text: str, cited: Sequence[str],
                       passages: Sequence[Passage]) -> list[CheckFailure]:
    labels = [p.passage_id for p in passages]
    accessions = {p.accession for p in passages}
    allowed = {p.citation for p in passages} | {f"[{a}]" for a in accessions}
    details = []
    if not cited:
        details.append("The answer has no citation. Cite the passage behind each claim with its "
                       f"label, such as [{labels[0] if labels else 'p1'}]. If the passages do not "
                       f"contain the answer, reply with exactly {NO_ANSWER}.")
    details += [f"[{label}] is not one of the passages. Use only: {', '.join(labels)}."
                for label in cited if label not in labels]
    details += [f"Filing ID {found} does not belong to any of the passages. Cite passage labels."
                for found in _FILING_ID.findall(text) if found not in accessions]
    for group in _BRACKETS.findall(text):
        if not _LABEL_CITATION.fullmatch(group) and " ".join(group.split()) not in allowed:
            details.append(f"{_one_line(group)} is not a valid citation. Use square brackets only "
                           "for passage labels, written like [p1] or [p1, p2].")
    return [CheckFailure("citation", detail) for detail in details]


def _check_numbers(ctx: QuestionContext, text: str, cited: Sequence[str],
                   passages: Sequence[Passage]) -> tuple[list[CheckFailure], int, tuple[str, ...]]:
    """Failures, how many numbers were checked, and the years that were excused."""
    # citations are judged by _citation_failures, which rejects any other text in brackets
    answer = _FILING_ID.sub(" ", _BRACKETS.sub(" ", text))
    failures: list[str] = []
    excused: list[str] = []
    checked = 0
    notes = NotesAbove(ctx)
    noted_above: set[str] = set()   # scales found there for a figure of this answer

    def require(written: str, mismatch: Callable[[str], str | None], *,
                is_year: bool = False, mention: NumberMention | None = None) -> None:
        nonlocal checked
        checked += 1
        problems = {p.passage_id: mismatch(p.text) for p in passages}
        if mention is not None and not any(problems[label] is None for label in cited
                                           if label in problems):
            for p in passages:
                if (p.passage_id in cited and problems[p.passage_id] == NO_SCALE
                        and notes.support(mention, p)):
                    noted_above.add(mention.scale)
                    return
        found = [label for label, problem in problems.items() if problem is None]
        if any(is_year or label in cited for label in found):
            return
        scale = [f"[{label}] {problem}" for label, problem in problems.items()
                 if label in cited and problem not in (None, ABSENT)]
        if is_year:
            failures.append(f"The year {written} is not in any of the passages. Remove it.")
        elif found:
            failures.append(f"The number {written} is not in a passage you cited; it appears in "
                            f"{', '.join(f'[{label}]' for label in found)}. Cite that passage if "
                            "it supports the claim, otherwise remove the number.")
        elif scale:
            failures.append(f"The number {written} has a scale or percent sign that the passage "
                            f"does not give it: {'; '.join(scale)}. Copy the number with exactly "
                            "the scale the passage states, and add none.")
        else:
            failures.append(f"The number {written} is not in any of the passages. Copy numbers "
                            "exactly as a passage writes them, without rounding or converting, "
                            "or leave it out.")

    for mention in extract_numbers(answer):
        if is_non_claim(mention, ctx.question, ctx.as_of):
            excused.append(mention.raw)
        else:
            require(mention.raw, lambda source, m=mention: text_mismatch(m, source),
                    is_year=mention.is_year, mention=mention)
    for word in joined_numbers(answer):
        require(word, lambda source, w=word: None if contains_joined(w, source) else ABSENT)
    known = noted_above | {scale for p in passages if p.passage_id in cited
                           for scale in stated_scales(p.text)}
    failures += [f'The answer says its figures are "in {scale}s", but no passage you cited says so. '
                 "Remove that." for scale in sorted(stated_scales(answer) - known)]
    return ([CheckFailure("number", detail) for detail in failures], checked,
            tuple(dict.fromkeys(excused)))


class NotesAbove:
    """Finds the scale of a figure in the text above its passage, in the same section of the same
    filing, public on the as-of date. For a figure of which `text_mismatch` says NO_SCALE. Used by
    this check and by the agent's (agent/loop.py). Each passage's text above is read once."""

    def __init__(self, ctx: QuestionContext) -> None:
        self._ctx = ctx
        self._above: dict[str, str] = {}  # passage label -> the text before it

    def support(self, mention: NumberMention, passage: Passage) -> bool:
        label = passage.passage_id
        if label not in self._above:
            self._above[label] = _text_above(self._ctx, passage)
        return scale_stated_above(mention, passage.text, self._above[label])


def _text_above(ctx: QuestionContext, passage: Passage) -> str:
    """The text of the passage's section before the passage, from the same filing and the table
    the passage came from; "" if there is none. IDs of one section ascend in reading order."""
    table = (ctx.trace.chunk_set or {}).get("table_name")
    if ctx.conn is None or table is None:
        return ""
    if ctx.configuration.context == "parent_expansion" and passage.parent_id is not None:
        source, key, first = "parent_passages", "parent_id", passage.parent_id
        only = sql.SQL(" AND chunk_table = %(table)s")
    else:
        source, key, first, only = table, "chunk_id", min(passage.chunk_ids), sql.SQL("")
    rows = ctx.conn.execute(sql.SQL(
        "SELECT text FROM {source} WHERE knowledge_time <= %(as_of)s AND accession = %(accession)s"
        " AND section = %(section)s AND {key} < %(first)s{only} ORDER BY {key}"
    ).format(source=sql.Identifier(source), key=sql.Identifier(key), only=only),
        {"as_of": ctx.as_of, "accession": passage.accession, "section": passage.section,
         "first": first, "table": table}).fetchall()
    text = ""
    for (part,) in rows:
        text = f"{_without_repeat(text, part)}\n{part}" if text else part
    return _without_repeat(text, passage.text)


def _without_repeat(text: str, following: str) -> str:
    """`text` without the end that `following` repeats: neighbouring chunks overlap."""
    start = max(0, len(text) - len(following))
    key = following[:_REPEAT_KEY]
    while key and (start := text.find(key, start)) >= 0:
        if following.startswith(text[start:]):
            return text[:start]
        start += 1
    return text


def with_groundedness(ctx: QuestionContext, draft: Draft,
                      passages: Sequence[Passage]) -> CheckResult:
    """`standard`, then, only if that passes, an LLM reads each claim against the passages.

    It can only make the result stricter. Each unsupported claim is one failure, and so is a
    claim called supported without naming a supplied passage. An unusable reply raises
    ModelBadReply (never a pass).
    """
    result = standard(ctx, draft, passages)
    if not result.ok:
        return result
    llm = ctx.require_llm()
    reply = run_prompt(llm, ctx.trace, "check_groundedness", json_mode=True,
                       passages=format_passages(passages), answer=without_block_tags(draft.text))
    claims = _read_claims(reply.text) if reply.finish_reason != "length" else None
    if claims is None:
        raise ModelBadReply(llm.name, "prompt check_groundedness",
                            "the reply is not the requested JSON list of claims")
    labels = {p.passage_id for p in passages}
    failures = []
    for claim in claims:
        named = set(re.findall(r"\bp\d+\b", str(claim.get("passage"))))
        if not (claim["supported"] and named and named <= labels):
            failures.append(CheckFailure(
                "groundedness", f'The passages do not support this claim: "{_one_line(claim["claim"])}"'
                                ". Remove it or correct it."))
    failures = list(dict.fromkeys(failures))
    return replace(result, ok=not failures, failures=tuple(failures))


def _read_claims(text: str) -> list[dict] | None:
    """The claims, or None unless the reply has exactly the requested form."""
    text = text.strip()
    if fenced := _FENCE.fullmatch(text):
        text = fenced[1]
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return None
    claims = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(claims, list) or not claims:
        return None
    for claim in claims:
        if not (isinstance(claim, dict) and isinstance(claim.get("supported"), bool)
                and isinstance(claim.get("claim"), str) and claim["claim"].strip()):
            return None
    return claims


def _one_line(text: str, limit: int = 300) -> str:
    """Text written by an LLM, made safe to quote in one line of feedback."""
    line = " ".join(text.split())
    return line if len(line) <= limit else f"{line[:limit]}..."


VERSIONS = {"standard": standard, "with_groundedness": with_groundedness}
