"""Stage 6, check: stop unsupported statements before they reach the user (HLD §8.4.6).
Owner: engineer E. The rules are in R1_lld.md §9. Only written drafts are checked.

The promise: no number and no citation reaches the user unless code found it in a passage the
LLM was given. When a form of writing is unclear, the check rejects it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import replace

from us_rag.models.base import ModelBadReply
from us_rag.prompts import run_prompt
from us_rag.query.numbers_in_text import extract_numbers, is_non_claim, matches_text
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

# Rewrites that let the shared reader see a number and its scale however they are written.
# Applied to the answer and to the passages alike, so they never cause a mismatch themselves.
_REWRITES: tuple[tuple[re.Pattern, str], ...] = tuple(
    (re.compile(pattern), new) for pattern, new in (
        ("[\u00ad\u200b-\u200f\u2060\ufeff]", ""),              # invisible characters
        (r"[^\S\n]+", " "), (r"(?: ?\n)+ ?", "\n"),              # long gaps, slow to search
        (r"(?<=\d)[*_`]+(?=\d)", " "),(r"[*_`]+", ""),          # **416,161** billion
        (r"\b[A-Z]{1,3}\$", "$"),                                # US$500
        (r"(?<![\w.,])\.(?=\d)", "0."),                          # .5%
        (r"[.,]{2,}(?=\d)|(?<!\w),(?=\d)", " "),                 # ...500
        (r"(?i)(\d\)?)[\s-]*\(?\s*(?:in\s+)?(thousand|million|billion|trillion)s?\b\)?",
         r"\1 \2"),                                              # 47 (in billions)
        (r"(?i)(\d\)?)\s*(?:mln|mil)\b", r"\1 million"),
        (r"(?i)(\d\)?)\s*(?:bln|bil)\b", r"\1 billion"),
        (r"(\d\)?)\s*(?:(?i:tn|trn)|T)\b", r"\1 trillion"),
        (r"(?i)(\d\)?)\s*(?:pct|per\s+cent)\b", r"\1 percent"),
        (r"(?i)(\$\s?[\d,.]*\d)\s?k\b", r"\1 thousand"),         # $47b
        (r"(?i)(\$\s?[\d,.]*\d)\s?m\b", r"\1 million"),
        (r"(?i)(\$\s?[\d,.]*\d)\s?b\b", r"\1 billion"),
        (r"(?i)(\$\s?[\d,.]*\d)\s?t\b", r"\1 trillion"),
        (r"(?<=[\d)])\s+(?=[A-Za-z%])", " "),
        # "notes 1,250 million" is an amount, not the label "Note 5"
        (r"(?i)\b(?:items?|parts?|notes?|exhibits?|ex\.?)[\s-]+"
         r"(?=\d{1,3}(?:,\d{3})+|\d[\d.]*\)?[\s-]?(?:%|(?:percent|thousand|million|billion"
         r"|trillion|basis|bps|bn|mm)\b))", " "),
    ))

_LIST_NUMBER = re.compile(r"^(\s*)(\d{1,2})([.)])(?=\s)", re.MULTILINE)
_WORD_WITH_DIGITS = re.compile(r"\w[\w.,]*")
_LETTER_THEN_DIGIT = re.compile(r"[^\W\d][.,]*\d")
_KNOWN_WORD = re.compile(r"Q[1-4]|FY\d[\d,.]*", re.IGNORECASE)  # a label; read by the reader
_DIGIT_GROUPS = re.compile(r"(?<!\w)\d+(?:[.,]\d+)+")
_WELL_FORMED = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+")

_FENCE = re.compile(r"```(?:json)?\s*\n(.*)\n\s*```", re.DOTALL)


def standard(ctx: QuestionContext, draft: Draft, passages: Sequence[Passage]) -> CheckResult:
    """The two checks done by code. Every failure is reported, each one once.

    Citations: at least one label; every label is one of `passages`; every filing ID belongs to
    one of them; square brackets hold nothing else.
    Numbers: each must be in a CITED passage. A year from the question or the as-of date is
    excused; any other year may be in ANY supplied passage.
    """
    cited = tuple(dict.fromkeys((*draft.cited, *cited_labels(draft.text))))
    failures = _citation_failures(draft.text, cited, passages)
    number_failures, checked, excused = _check_numbers(ctx, draft.text, cited, passages)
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
    answer = _unhide_false_list_numbers(_readable(_FILING_ID.sub(" ", _BRACKETS.sub(" ", text))))
    sources = {p.passage_id: _readable(p.text) for p in passages}
    failures: list[CheckFailure] = []
    excused: list[str] = []
    checked = 0

    def require(written: str, is_in: Callable[[str], bool], *, is_year: bool = False) -> None:
        nonlocal checked
        checked += 1
        found = [label for label, source in sources.items() if is_in(source)]
        if any(is_year or label in cited for label in found):
            return
        if is_year:
            detail = f"The year {written} is not in any of the passages. Remove it."
        elif found:
            detail = (f"The number {written} is not in a passage you cited; it appears in "
                      f"{', '.join(f'[{label}]' for label in found)}. Cite that passage if it "
                      "supports the claim, otherwise remove the number.")
        else:
            detail = (f"The number {written} is not in any of the passages. Copy numbers exactly "
                      "as a passage writes them, without rounding or converting, or leave it out.")
        failures.append(CheckFailure("number", detail))

    for mention in extract_numbers(answer):
        if is_non_claim(mention, ctx.question, ctx.as_of):
            excused.append(mention.raw)
        else:
            require(mention.raw, lambda source, m=mention: matches_text(m, source),
                    is_year=mention.is_year)
    for word in _unread_numbers(answer):
        require(word, lambda source, w=word: _contains_word(source, w))
    return failures, checked, tuple(dict.fromkeys(excused))


def _readable(text: str) -> str:
    for pattern, new in _REWRITES:
        text = pattern.sub(new, text)
    return text


def _unhide_false_list_numbers(text: str) -> str:
    """The shared reader skips "42. " at the start of a line as list numbering. Accept that only
    for a real list (1, 2, ... with at least two entries); "42. " alone may be the answer."""
    runs: list[list[re.Match]] = []
    for match in _LIST_NUMBER.finditer(text):
        number = int(match[2])
        if runs and number == int(runs[-1][-1][2]) + 1 and int(runs[-1][0][2]) == 1:
            runs[-1].append(match)
        else:
            runs.append([match])
    real = {m.start() for run in runs if len(run) > 1 for m in run}
    return _LIST_NUMBER.sub(
        lambda m: m.group() if m.start() in real else f"{m[1]}{m[2]} {m[3]}", text)


def _unread_numbers(text: str) -> list[str]:
    """Digits the shared reader skips or reads only in part: joined to letters ("USD500",
    "H100") or badly grouped ("416,1612"). These must appear in the source character for
    character."""
    words = [w.rstrip(".,") for w in _WORD_WITH_DIGITS.findall(text)]
    joined = [w for w in words if _LETTER_THEN_DIGIT.search(w) and not _KNOWN_WORD.fullmatch(w)]
    groups = [g for g in _DIGIT_GROUPS.findall(text) if not _WELL_FORMED.fullmatch(g)]
    return joined + groups


def _contains_word(source: str, word: str) -> bool:
    return re.search(rf"(?<!\w)(?<!\d[.,]){re.escape(word)}(?!\w|[.,]\d)", source,
                     re.IGNORECASE) is not None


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
    claims = _read_claims(reply.text)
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
