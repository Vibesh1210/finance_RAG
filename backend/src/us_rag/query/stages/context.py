"""Stage 4, context: decide exactly what text the answer may use (HLD §8.4.4).
Owner: engineer D."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from us_rag.query.numbers_in_text import extract_numbers, matches_text
from us_rag.query.stages.types import Candidate, Passage, QuestionContext
from us_rag.store.chunksets import ChunkSetError
from us_rag.tokens import estimate_tokens

SEQUENCE_WORDS = 5       # de-duplication compares runs of this many words
REPEATED_SHARE = 0.8     # this share of the smaller chunk's runs, or more, is a repeat


def to_passage(candidate: Candidate) -> Passage:
    """A chunk as a passage. The label is given later, by fit_budget."""
    return Passage(
        passage_id="", accession=candidate.accession, company_id=candidate.company_id,
        doc_type=candidate.doc_type, section=candidate.section,
        knowledge_time=candidate.knowledge_time, text=candidate.text,
        chunk_ids=(candidate.chunk_id,),
        token_count=candidate.token_count or estimate_tokens(candidate.text),
        parent_id=candidate.parent_id,
    )


def fit_budget(passages: Sequence[Passage], budget: int) -> list[Passage]:
    """Whole passages, best first, while they fit; one that does not fit is skipped and the
    next is tried. Labels p1, p2, ... are given to the ones kept. Every version ends here."""
    kept: list[Passage] = []
    spent = 0
    for passage in passages:
        if spent + passage.token_count <= budget:
            kept.append(replace(passage, passage_id=f"p{len(kept) + 1}"))
            spent += passage.token_count
    return kept


def top_results(ctx: QuestionContext, candidates: Sequence[Candidate]) -> list[Passage]:
    """The best chunks as they are."""
    best = candidates[: ctx.configuration.passages_k]
    return fit_budget([to_passage(c) for c in best], ctx.settings.context_token_budget)


def parent_expansion(ctx: QuestionContext, candidates: Sequence[Candidate]) -> list[Passage]:
    """Swap each of the best `passages_k` child chunks for its parent passage.

    Read parent_passages by parent_id, with `knowledge_time <= ctx.as_of` in the SQL. Several
    children of one parent become ONE passage at the best child's position, with all their
    chunk_ids. A child without a parent raises ChunkSetError. Then fit_budget.

    A parent inherits its filing's date, so a child that passed the date filter has a parent
    that passes too. If the SQL does not return it, the chunk set is damaged: also an error.
    """
    children: dict[int, list[int]] = {}  # parent_id -> chunk_ids, in order of the best child
    for candidate in candidates[: ctx.configuration.passages_k]:
        if candidate.parent_id is None:
            raise ChunkSetError(f"chunk {candidate.chunk_id} has no parent passage; "
                                "parent_expansion needs the chunk set parent_child")
        children.setdefault(candidate.parent_id, []).append(candidate.chunk_id)
    if not children:
        return []
    rows = ctx.conn.execute(
        "SELECT parent_id, accession, company_id, doc_type, section, knowledge_time, text,"
        " token_count FROM parent_passages"
        " WHERE knowledge_time <= %(as_of)s AND parent_id = ANY(%(ids)s)",
        {"as_of": ctx.as_of, "ids": list(children)}).fetchall()
    parents = {row[0]: row[1:] for row in rows}
    missing = [parent_id for parent_id in children if parent_id not in parents]
    if missing:
        raise ChunkSetError(f"parent passages {missing} do not exist as of {ctx.as_of}, "
                            "although their child chunks do")
    return fit_budget(
        [Passage("", *parents[parent_id][:6], chunk_ids=tuple(chunk_ids),
                 token_count=parents[parent_id][6], parent_id=parent_id)
         for parent_id, chunk_ids in children.items()],
        ctx.settings.context_token_budget)


def _word_sequences(text: str) -> set[tuple[str, ...]]:
    """Every run of SEQUENCE_WORDS words. A shorter text is one run; an empty one has none."""
    words = text.lower().split()
    if not words:
        return set()
    last_start = max(0, len(words) - SEQUENCE_WORDS)
    return {tuple(words[i:i + SEQUENCE_WORDS]) for i in range(last_start + 1)}


def _overlaps(one: set, other: set) -> bool:
    smaller = min(len(one), len(other))
    return smaller > 0 and len(one & other) / smaller >= REPEATED_SHARE


def _adds_a_number(text: str, better: str) -> bool:
    """True if `text` has a number that `better` lacks, by the check stage's own rule."""
    distinct = {(m.value, m.scale): m for m in extract_numbers(text)}
    return any(not matches_text(mention, better) for mention in distinct.values())


def dedup(ctx: QuestionContext, candidates: Sequence[Candidate]) -> list[Passage]:
    """Drop a chunk that repeats a better-ranked one, then keep the best `passages_k`.

    A chunk is a repeat only if one better-ranked, already kept chunk of the same company
    meets BOTH conditions:
    1. at least 0.8 of the distinct 5-word sequences (lower case) of the smaller of the two
       chunks are also in the other;
    2. every number in the chunk is also in that kept chunk, as `numbers_in_text` reads and
       compares numbers ("416,161" = "416161"; document labels such as Q3 are not numbers).
    So a chunk with a figure the kept one lacks always stays, for example the same table for
    another quarter. A chunk without numbers is judged by condition 1 alone.

    ALL candidates are walked in order, so a dropped one is replaced by the next, and the
    best-ranked chunk of a group always stays. Then fit_budget.
    """
    kept: list[tuple[Candidate, set]] = []
    for candidate in candidates:
        if len(kept) == ctx.configuration.passages_k:
            break
        sequences = _word_sequences(candidate.text)
        if not any(better.company_id == candidate.company_id
                   and _overlaps(sequences, seen)
                   and not _adds_a_number(candidate.text, better.text)
                   for better, seen in kept):
            kept.append((candidate, sequences))
    return fit_budget([to_passage(c) for c, _ in kept], ctx.settings.context_token_budget)


VERSIONS = {"top_results": top_results, "parent_expansion": parent_expansion, "dedup": dedup}
