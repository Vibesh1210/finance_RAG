"""details/scores.json and details/glossary.json: more about entries of results.json and
glossary.json, under the same keys (run_id, id).

They are files of their own because the site checks the older files against a closed list of
fields: a new field in one of those would stop the build of every page.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from us_rag.configurations import load_configurations
from us_rag.eval.question_sets import load_question_set
from us_rag.eval.results import ResultRow
from us_rag.site_export import documents, markdown
from us_rag.site_export.common import DATA, Exported, ExportError, file_source, read, section_source
from us_rag.site_export.results import (
    FOLDER as RESULTS_FOLDER,
)
from us_rag.site_export.results import (
    TEXTS,
    kept_row,
    records_of,
    run_records,
    run_sources,
    shown_rows,
    texts,
)

FOLDER = DATA / "details"
SCORES = FOLDER / "scores.json"

# ---- scores.json ----


def scores() -> Exported:
    """What each score counts; for each row the counts, or the place of the first right section."""
    said = texts()["scores"]
    order = list(load_configurations())
    rows = sorted((r for r in shown_rows() if r.status == "complete"),
                  key=lambda r: (r.question_set, r.mode != "search_only", order.index(r.configuration)))
    if strangers := {name for r in rows for name in r.scores} - set(said):
        raise ExportError(f"{TEXTS} does not say what these scores count: {sorted(strangers)}")
    return Exported(SCORES, "scores-details", {
        "answer_keys": "confirmed" if all(r.answer_keys == "confirmed" for r in rows) else "draft",
        "scores": [{"id": name, **entry} for name, entry in said.items()],
        "rows": [_row(r) for r in rows]}, [
            file_source(f"{RESULTS_FOLDER}/results.jsonl"), file_source(TEXTS),
            *run_sources(rows, SCORES)])


def _row(r: ResultRow) -> dict:
    row = {"configuration": r.configuration, "question_set": r.question_set, "mode": r.mode,
           "run_id": r.run_id, "compared_with": r.compared_with if r.compared_run_id else None,
           "compared_run_id": r.compared_run_id}
    what = "questions" if r.mode == "search_only" else "counts"
    mine = records_of(r)
    parent = run_records(r.compared_run_id) if r.compared_run_id else None
    if mine is None or (what == "questions" and r.compared_run_id and parent is None):
        return row | {what: kept_row(SCORES, r.run_id)[what]}
    return row | {what: _places(mine, parent) if what == "questions" else _counts(r, mine)}


def place(reciprocal_rank: float) -> int | None:
    """The run stores 1 divided by the place, and 0 if no right section was found."""
    if not reciprocal_rank:
        return None
    found = round(1 / reciprocal_rank)
    if abs(1 / found - reciprocal_rank) > 1e-9:
        raise ExportError(f"{reciprocal_rank} is not 1 divided by a place")
    return found


def _places(mine: Mapping[str, dict], parent: Mapping[str, dict] | None) -> list[dict]:
    found = []
    for key in sorted(k for k, r in mine.items() if "mrr" in r["scores"]):
        entry = {"id": key, "first_right_place": place(mine[key]["scores"]["mrr"])}
        if parent is not None:
            entry["parent_first_right_place"] = place(parent[key]["scores"]["mrr"])
        found.append(entry)
    return found


def _counts(r: ResultRow, records: Mapping[str, dict]) -> dict[str, dict]:
    found = {}
    for name in ("as_expected", *r.scores):
        values = {k: record["scores"][name] for k, record in records.items()
                  if name in record["scores"]}
        if not values:
            continue  # a count of the whole run, such as look-ahead leaks
        of, right, total = "questions", sum(values.values()), len(values)
        if name == "entities_found":  # a share for each question: count the companies behind it
            expected = {q.id: len(q.entities) for q in load_question_set(r.question_set)}
            of, right = "companies", sum(v * expected[k] for k, v in values.items())
            total = sum(expected[k] for k in values)
        elif set(values.values()) - {0.0, 1.0}:
            continue  # an average, such as the steps of the agent
        if abs(right - round(right)) > 1e-9:
            raise ExportError(f"{r.run_id}: {name} does not give a whole number of {of}")
        found[name] = {"count": round(right), "total": total, "of": of,
                       "display": f"{round(right)} of {total}"}
    return found


# ---- glossary.json ----

# "12.3" as a reference; not "7,037", "95%" or "1.25 million"
_REFERENCE = re.compile(r"this document|(?<=\bin )\d{1,2}(?:\.\d{1,2})+(?![\d%])(?! (?:million|billion))")


def glossary() -> Exported:
    """The meanings of glossary.json, with links where the HLD refers to itself."""
    terms = [{"id": term["id"], "parts": with_links(term["meaning"])}
             for term in documents.glossary().body["terms"]]
    return Exported(FOLDER / "glossary.json", "glossary-details", {"terms": terms},
                    [section_source(documents.HLD, "24. Glossary")])


def with_links(meaning: str) -> list[dict]:
    parts, end = [], 0
    for match in _REFERENCE.finditer(meaning):
        parts += [_part(meaning[end:match.start()]), _link(match[0])]
        end = match.end()
    return [p for p in (*parts, _part(meaning[end:])) if p["text"]]


def _part(text: str, target: dict | None = None) -> dict:
    return {"text": text, "target": target}


def _link(reference: str) -> dict:
    if reference == "this document":
        return _part(f"the file {documents.HLD}",
                     {"document": documents.HLD, "section": None, "path": documents.HLD})
    for section in markdown.sections(read(documents.HLD)):
        if section.title.startswith(f"{reference} "):
            return _part(f"section {reference} of the high-level design", {
                "document": documents.HLD, "section": section.title,
                "path": f"{documents.HLD}#{section.anchor}"})
    raise ExportError(f"the glossary refers to section {reference}, which the HLD does not have")
