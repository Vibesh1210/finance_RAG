"""`make site-check`: is what the site shows still what the project says? Writes nothing."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path

import psycopg

from us_rag.db import connect_ro
from us_rag.env import repo_root
from us_rag.site_export import (
    corpus,
    details,
    documents,
    markdown,
    recordings,
    results,
    stories,
)
from us_rag.site_export.common import (
    DATA,
    RECORDINGS,
    Exported,
    ExportError,
    comparable,
    file_source,
    problems_of,
    read,
    section_source,
)

FROM_FILES = (results.configurations, results.results, documents.glossary, documents.decisions,
              documents.future, documents.diagrams, documents.status, details.scores,
              details.glossary, recordings.index)
_DOCUMENT = re.compile(r"(?:docs|frontend/docs)/[\w./-]+\.md(?:#[\w-]+)?")


def kind_of(path: Path) -> str:
    if path.parent.name == "stories":
        return "story"
    if path.parent.name == "recordings":
        return "recordings-index" if path.name == "index.json" else "recording"
    if path.parent.name == "details":
        return f"{path.stem}-details"
    return path.stem


def exported_files() -> list[Path]:
    """Every exported file on disk, from the root of the repository. Not the schemas."""
    root = repo_root()
    return [path.relative_to(root) for folder in (DATA, details.FOLDER, DATA / "stories", RECORDINGS)
            for path in sorted((root / folder).glob("*.json"))]


def file_problems(path: Path, document: dict, secrets: Iterable[str] = ()) -> list[str]:
    """What is wrong with one exported file, by itself: fields, secrets, hashes, links."""
    found = problems_of(document, kind_of(path), secrets)
    for source in document["sources"]:
        found += _source_problems(source)
    for link in sorted(set(_links(document))):
        found += _link_problems(link)
    return [f"{path}: {problem}" for problem in found]


def _source_problems(source: dict) -> list[str]:
    path, _, anchor = source["path"].partition("#")
    if source["sha256"] is None or not (repo_root() / path).exists():
        return []  # a database, or a file that git ignores and that is not on this machine
    if anchor:
        titles = [s.title for s in markdown.sections(read(path)) if s.anchor == anchor]
        now = section_source(path, titles[0])["sha256"] if titles else None
    else:
        now = file_source(path)["sha256"]
    return [] if now == source["sha256"] else [f"{source['path']} has changed since the export"]


def _links(value) -> Iterator[str]:
    """Texts that are, as a whole, the address of a document."""
    if isinstance(value, dict):
        for item in value.values():
            yield from _links(item)
    elif isinstance(value, list):
        for item in value:
            yield from _links(item)
    elif isinstance(value, str) and _DOCUMENT.fullmatch(value):
        yield value


def _link_problems(link: str) -> list[str]:
    path, _, anchor = link.partition("#")
    if not (repo_root() / path).exists():
        return [f"{link}: no such document"]
    if anchor and anchor not in {s.anchor for s in markdown.sections(read(path))}:
        return [f"{link}: no such section"]
    return []


def difference(now: Exported) -> list[str]:
    """Does a new export of this file give what is on disk?"""
    path = repo_root() / now.path
    if not path.exists():
        return [f"{now.path}: missing; run make site-data"]
    old = comparable(json.loads(path.read_text(encoding="utf-8")), now.kind)
    new = comparable(json.loads(json.dumps(now.document())), now.kind)
    changed = [key for key in {**old, **new} if old.get(key) != new.get(key)]
    return [f"{now.path}: {', '.join(changed)} would change; run make site-data"] if changed else []


def check(secrets: Iterable[str] = ()) -> tuple[list[str], list[str]]:
    """(problems, notes on what could not be compared)."""
    problems, notes = [], []
    documents_on_disk = {path: json.loads(read(path)) for path in exported_files()}
    for path, document in documents_on_disk.items():
        problems += file_problems(path, document, secrets)
    problems += _strangers(documents_on_disk)
    problems += disagreements(documents_on_disk)
    for build in FROM_FILES:
        try:
            problems += difference(build())
        except (ExportError, LookupError) as error:
            problems.append(f"{build.__name__}: {error}")
    try:
        conn = connect_ro()
    except (psycopg.OperationalError, KeyError) as error:
        notes.append(f"No database ({type(error).__name__}): corpus.json, the stories and the"
                     " passages of the recordings were not compared with it")
        return problems, notes
    with conn:
        problems += difference(corpus.corpus(conn))
        problems += recordings.stale_passages(conn, [
            d for p, d in documents_on_disk.items() if kind_of(p) == "recording"])
        for flow, build in stories.STORIES.items():
            try:
                problems += difference(build(conn))
            except FileNotFoundError as error:
                notes.append(f"stories/{flow}.json was not compared: {error.filename} is not on"
                             " this machine")
            except (ExportError, LookupError) as error:
                problems.append(f"story {flow}: {error}")
    return problems, notes


# One thing, two files: what it is, then where each file says it.
_CORPUS, _RESULTS = DATA / "corpus.json", DATA / "results.json"
_INGESTION, _CHUNKING, _NUMBERS, _GRAPH, _RUN = (
    DATA / "stories" / f"{flow}.json"
    for flow in ("ingestion", "chunking", "numbers", "graph", "evaluation-run"))


def _of(entries: list[dict], section: str) -> dict:
    return next(e for e in entries if e["section"] == section)


_ONE_THING = (
    ("the length of Apple's Item 1A in characters",
     _INGESTION, lambda d: _of(d["items"]["sections"], "Item 1A")["characters"],
     _CHUNKING, lambda d: d["items"]["section"]["characters"]),
    ("the number of chunks of Apple's Item 1A",
     _INGESTION, lambda d: _of(d["items"]["chunks_per_section"], "Item 1A")["chunks"],
     _CHUNKING, lambda d: len(d["items"]["chunks"])),
    ("the chunk sets", _CORPUS, lambda d: d["chunk_sets"],
     _CHUNKING, lambda d: d["items"]["chunk_sets"]),
    ("Apple's net sales of fiscal 2025",
     _INGESTION, lambda d: next(f["value"] for f in d["items"]["facts"] if f["newest_year"]),
     _NUMBERS, lambda d: d["items"]["fact"]["value"]),
    ("the size of the graph", _CORPUS, lambda d: [
        str(d["counts"][k]) for k in ("graph_links", "graph_companies", "graph_filings")],
     _GRAPH, lambda d: [d["values"][k] for k in ("links", "companies", "filings")]),
    ("the number of comparisons with a parent",
     _RESULTS, lambda d: str(sum(len(r["comparisons"]) for r in d["rows"])),
     _RUN, lambda d: d["values"]["comparisons_made"]),
    ("the questions won, lost and tied by small_chunks on MRR",
     _RESULTS, lambda d: next(r["comparisons"]["mrr"] for r in d["rows"]
                              if (r["configuration"], r["mode"]) == ("small_chunks", "search_only")),
     _RUN, lambda d: d["items"]["comparison"]),
)


def disagreements(found: Mapping[Path, dict]) -> list[str]:
    """Figures that two files give for the same thing, and that differ."""
    return [f"{one} and {other} disagree on {what}"
            for what, one, in_one, other, in_other in _ONE_THING
            if one in found and other in found and in_one(found[one]) != in_other(found[other])]


def _strangers(found: Iterable[Path]) -> list[str]:
    """Files that no question or flow stands behind any more."""
    known = {RECORDINGS / f"{i}.json" for i in (*recordings.BY_ID, "index")}
    known |= {DATA / "stories" / f"{flow}.json" for flow in stories.STORIES}
    known |= {details.FOLDER / f"{name}.json" for name in ("scores", "glossary")}
    known |= {DATA / f"{name}.json" for name in ("configurations", "results", "corpus", "glossary",
                                                "decisions", "future", "diagrams", "status")}
    return [f"{path}: nothing exports this file" for path in found if path not in known]
