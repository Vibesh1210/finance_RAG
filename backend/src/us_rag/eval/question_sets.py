"""The question sets of R1 as one type (R1_lld.md §14).

The existing files factual_v0.yaml and quant_v0.yaml stay as they are. New facts about the
same questions (quotes, routes) live in new files that refer to the question's id.

Whether the keys of a set can be trusted is a property of the whole set, kept in
golden/set_states.yaml and worked out by eval/key_state.py: code checks every key, a second agent
checks every key, the owner looks at a random sample (ADR-0032). The `status:` lines in the
question files are older than that and mean nothing.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import psycopg
import yaml

from us_rag.env import repo_root
from us_rag.eval.halves import ids_of, whole_set
from us_rag.eval.key_state import KeyState, state_of

QUESTION_SETS = {  # name -> files in golden/ that make it up
    "golden_text": ("factual_v0.yaml", "quotes_v0.yaml", "routes_v0.yaml"),
    "golden_numbers": ("quant_v0.yaml", "routes_v0.yaml"),
    "multi_step": ("multi_step_v0.yaml",),
    "generated": ("generated_v1.yaml",),
    "relationships": ("relationships_v0.yaml",),
}

_EXPECTED = {"retrieve": "answered", "answer": "answered", "abstain": "abstained",
             "typed_refusal": "refused", "clarify": "clarify"}


@dataclass(frozen=True)
class Quote:
    """An answer key: a sentence in a filing. Never a chunk ID, which changes with chunking."""

    accession: str
    section: str
    quote: str


@dataclass(frozen=True)
class ExpectedNumber:
    value: str  # exact decimal in base units; a ratio as 0.4691
    unit: str   # USD | USD/shares | ratio
    either_sign: bool = False  # a difference may be computed in either direction


@dataclass(frozen=True)
class EvalQuestion:
    id: str
    question: str
    as_of: date
    group: str                                 # category, or for generated: plain | copied_wording
    expected_status: str                       # answered | abstained | refused | clarify
    sections: tuple[tuple[str, str], ...] = ()  # right (accession, section) pairs
    quotes: tuple[Quote, ...] = ()
    numbers: tuple[ExpectedNumber, ...] = ()
    entities: tuple[str, ...] = ()             # companies the answer must name
    route: str | None = None                   # None: not labelled, so not scored
    route_without_agent: str | None = None     # the right lane when the agent is switched off
    confirmed: bool = False                    # the whole set has passed the three checks


def golden_folder() -> Path:
    return repo_root() / "golden"


def load_question_set(name: str, folder: Path | None = None) -> list[EvalQuestion]:
    """Merge the files of one set. `expected` maps retrieve/answer -> answered, abstain ->
    abstained, typed_refusal -> refused, clarify -> clarify. A missing quotes or routes file
    is allowed; an id that matches no question, or an unknown set name, is a ValueError."""
    folder = folder or golden_folder()
    name, half = whole_set(name)
    main, side = _files(name)
    entries = _read(folder / main)
    quotes = _side_entries(folder, "quotes_v0.yaml") if "quotes_v0.yaml" in side else {}
    routes = _side_entries(folder, "routes_v0.yaml") if "routes_v0.yaml" in side else {}
    confirmed = set_state(name, folder).state == "confirmed"
    questions = [_question(name, e, quotes.get(e["id"]), routes.get(e["id"]), confirmed)
                 for e in entries]
    ids = [q.id for q in questions]
    if repeated := sorted({i for i in ids if ids.count(i) > 1}):
        raise ValueError(f"{main}: question ids used twice: {repeated}")
    if half:
        wanted = ids_of(folder, name, half, ids)
        questions = [q for q in questions if q.id in wanted]
    return questions


def question_set_sha256(name: str, folder: Path | None = None) -> str:
    """One fingerprint of all files of the set, so that a changed answer key shows up. A half has
    the fingerprint of its set."""
    folder = folder or golden_folder()
    main, side = _files(whole_set(name)[0])
    digest = hashlib.sha256()
    for file in (main, *side):
        path = folder / file
        digest.update(f"{file}\n".encode())
        digest.update(path.read_bytes() if path.exists() else b"(missing)")
    return digest.hexdigest()


def set_state(name: str, folder: Path | None = None) -> KeyState:
    """How far the keys of the set, as its files are now, have been checked."""
    folder = folder or golden_folder()
    return state_of(folder, whole_set(name)[0], question_set_sha256(name, folder))


def main_entries(name: str, folder: Path | None = None) -> dict[str, dict]:
    """id -> the entry of the main file as it was written, with what only a checker needs:
    `company`, `provenance` and `from` say where a figure comes from."""
    folder = folder or golden_folder()
    return {e["id"]: e for e in _read(folder / _files(name)[0])}


def written_by(name: str, folder: Path | None = None) -> str | None:
    """The model that wrote the set, if the file says so. Only the generated set does."""
    path = (folder or golden_folder()) / _files(name)[0]
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    return data.get("model") if isinstance(data, dict) else None


def _files(name: str) -> tuple[str, tuple[str, ...]]:
    if name not in QUESTION_SETS:
        raise ValueError(f"unknown question set {name!r}; known: {', '.join(QUESTION_SETS)}")
    main, *side = QUESTION_SETS[name]
    return main, tuple(side)


def _read(path: Path) -> list[dict]:
    if not path.exists():
        raise ValueError(f"question file {path} does not exist")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    except yaml.YAMLError as error:
        raise ValueError(f"{path.name} is not valid YAML: {error}") from None
    return data.get("questions", []) if isinstance(data, dict) else data


def _side_entries(folder: Path, file: str) -> dict[str, dict]:
    """id -> entry. The routes file serves two sets, so an id is an error only if it is in
    none of the main files that use this side file."""
    if not (folder / file).exists():
        return {}
    entries = {}
    for entry in _read(folder / file):
        if entry["id"] in entries:
            raise ValueError(f"{file}: {entry['id']} appears twice")
        entries[entry["id"]] = entry
    known: set[str] = set()
    for main, *side in QUESTION_SETS.values():
        if file in side and (folder / main).exists():
            known |= {e["id"] for e in _read(folder / main)}
    if unknown := sorted(set(entries) - known):
        raise ValueError(f"{file}: ids that match no question: {unknown}")
    return entries


def _question(set_name: str, entry: dict, quotes: dict | None, routes: dict | None,
              confirmed: bool) -> EvalQuestion:
    qid = entry["id"]
    default = "retrieve" if set_name in ("golden_text", "generated") else "answer"
    expected = entry.get("expected", default)
    if expected not in _EXPECTED:
        raise ValueError(f"{qid}: unknown expected {expected!r}")
    as_of = entry["as_of"]
    if not isinstance(as_of, date):
        as_of = date.fromisoformat(str(as_of))
    keys = tuple(Quote(q["accession"], q["section"], q["quote"])
                 for q in [*entry.get("quotes", []), *(quotes or {}).get("quotes", [])])
    if any(not q.quote.strip() for q in keys):
        raise ValueError(f"{qid}: an answer key has an empty quote")
    if "gold" in entry:
        sections = [(g["accession"], g["section"]) for g in entry["gold"]]
    else:
        sections = [(q.accession, q.section) for q in keys]
    numbers = [ExpectedNumber(str(n["value"]), n["unit"], bool(n.get("either_sign", False)))
               for n in entry.get("numbers", [])]
    if entry.get("gold_value") is not None:
        numbers.append(ExpectedNumber(str(entry["gold_value"]), entry["unit"]))
    labels = routes or entry
    return EvalQuestion(
        id=qid, question=entry["question"], as_of=as_of,
        group=entry.get("group") or entry.get("category") or "all",
        expected_status=_EXPECTED[expected], sections=tuple(dict.fromkeys(sections)),
        quotes=keys, numbers=tuple(numbers),
        entities=tuple(entry.get("entities", [])), route=labels.get("route"),
        route_without_agent=labels.get("route_without_agent"),
        confirmed=confirmed)


@dataclass(frozen=True)
class QuoteCheck:
    question_id: str
    quote: Quote
    found: bool
    problem: str = ""


def check_quotes(conn: psycopg.Connection, questions: Sequence[EvalQuestion]) -> list[QuoteCheck]:
    """Is every answer key really in the filing text we store, in the section it names, and
    public on the question's date? Run before trusting a set: a key that is nowhere in the text
    would count as a search failure for ever."""
    from us_rag.eval.scoring import contains_quote

    checks = []
    for question in questions:
        for key in question.quotes:
            texts = [r[0] for r in conn.execute(
                "SELECT text FROM chunks WHERE accession = %s AND section = %s"
                " AND knowledge_time <= %s", (key.accession, key.section, question.as_of)).fetchall()]
            found = any(contains_quote(text, key.quote) for text in texts)
            problem = "" if found else ("the quote is not in the stored text" if texts else
                                        "no such filing and section was public on that date")
            checks.append(QuoteCheck(question.id, key, found, problem))
    return checks
