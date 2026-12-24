"""configurations.json and results.json, from the same rows that the report shows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import lru_cache

import yaml

from us_rag.configurations import Configuration, load_configurations
from us_rag.env import repo_root
from us_rag.eval import results as report
from us_rag.eval.question_sets import QUESTION_SETS, load_question_set
from us_rag.eval.results import ResultRow, Score, newest_rows, read_rows
from us_rag.eval.scoring import Comparison
from us_rag.site_export import markdown
from us_rag.site_export.common import DATA, Exported, ExportError, file_source, read, section_source

FOLDER = "evaluation_results"
TEXTS = "backend/src/us_rag/site_export/texts.yaml"
_NOT_A_CHOICE = ("name", "based_on")


@lru_cache
def texts() -> dict:
    """The words of the site's data that a person wrote; everything else is read."""
    return yaml.safe_load(read(TEXTS))


def shown_rows() -> list[ResultRow]:
    return newest_rows(read_rows(repo_root() / FOLDER))


def measured(rows: Sequence[ResultRow]) -> set[str]:
    return {row.configuration for row in rows if row.status == "complete"}


# ---- configurations.json ----


def configurations() -> Exported:
    known = load_configurations()
    words = texts()["configurations"]
    if set(words) != set(known):
        raise ExportError(f"{TEXTS} and configurations.yaml name different configurations: "
                          f"{sorted(set(words) ^ set(known))}")
    done, needs = measured(shown_rows()), _needs()
    entries = []
    for name, c in known.items():
        if name not in done and name not in needs:
            raise ExportError(f"docs/status.md, 'Not measured', does not say what {name} needs")
        entries.append({
            "name": name, "based_on": c.based_on, **words[name],
            "stages": _stages(c), "changed": _changed(c, known),
            "needs": None if name in done else needs[name]})
    return Exported(DATA / "configurations.json", "configurations", {"configurations": entries}, [
        file_source("configurations.yaml"), file_source(f"{FOLDER}/results.jsonl"),
        section_source("docs/status.md", "Not measured"), file_source(TEXTS)])


def _stages(c: Configuration) -> dict:
    return {stage: {True: "on", False: "off"}[v] if isinstance(v, bool) else v
            for stage, v in c.as_dict().items() if stage not in _NOT_A_CHOICE}


def _changed(c: Configuration, known: Mapping[str, Configuration]) -> dict | None:
    if c.based_on is None:
        return None
    mine, parents = _stages(c), _stages(known[c.based_on])
    changes = [{"stage": s, "from": parents[s], "to": mine[s]} for s in mine if mine[s] != parents[s]]
    if len(changes) != 1:
        raise ExportError(f"{c.name} changes {len(changes)} things from its parent, not one")
    return changes[0]


def _needs() -> dict[str, str]:
    """Configuration -> what it waits for, from the table on the status page."""
    table = markdown.tables(markdown.section(read("docs/status.md"), "Not measured").text)[0]
    found = {}
    for row in table:
        for name in row["Configuration"].split("`")[1::2]:
            found[name] = markdown.plain(row["What it needs"])
    return found


# ---- results.json ----


def results() -> Exported:
    rows, known = shown_rows(), list(load_configurations())
    if strangers := {row.configuration for row in rows} - set(known):
        raise ExportError(f"results of unknown configurations: {sorted(strangers)}")
    sets = [name for name in QUESTION_SETS if any(row.question_set == name for row in rows)]
    rows.sort(key=lambda r: (sets.index(r.question_set), r.mode != "search_only",
                             known.index(r.configuration)))
    done = [row for row in rows if row.status == "complete"]
    body = {
        "answer_keys": "confirmed" if done and all(r.answer_keys == "confirmed" for r in done)
        else "draft",
        "rows": [_row(row) for row in rows],
        "coverage": [_coverage(name, done) for name in known],
        "question_sets": [_question_set(name) for name in sets],
    }
    golden = {file for name in sets for file in _files(name)}
    return Exported(DATA / "results.json", "results", body, [
        file_source(f"{FOLDER}/results.jsonl"), file_source("configurations.yaml"),
        *(file_source(f"golden/{file}") for file in golden)])


def _files(name: str) -> list[str]:
    main, *side = QUESTION_SETS[name]
    return [main, *(file for file in side if (repo_root() / "golden" / file).exists())]


def _row(r: ResultRow) -> dict:
    return {
        "configuration": r.configuration, "question_set": r.question_set, "mode": r.mode,
        "run_id": r.run_id, "code_version": r.code_version, "finished_at": r.finished_at,
        "questions": r.questions, "errors": r.errors,
        "answer_keys": r.answer_keys, "status": r.status, "reason": r.reason,
        "compared_with": r.compared_with, "compared_run_id": r.compared_run_id,
        "scores": _scores(r, r.scores),
        "comparisons": {name: comparison(c) for name, c in r.comparisons.items()},
        "latency_ms": r.latency_ms, "tokens": r.tokens,
        "by_group": {group: _scores(r, scores) for group, scores in sorted(r.by_group.items())},
        "notes": r.notes}


def _scores(r: ResultRow, scores: Mapping[str, Score]) -> dict:
    return {name: {"value": s.value, "n": s.n, "display": display(r, name, s)}
            for name, s in scores.items()}


def display(r: ResultRow, name: str, score: Score) -> str:
    """The report's own words for this score, without its "(n=26)": the site has `n` apart."""
    cell = report._score(ResultRow(**{**r.__dict__, "scores": {name: score},
                                      "uncalibrated_scores": {}}), name)
    return cell.removesuffix(f" (n={score.n})").replace("*", "")


def comparison(stored: Mapping) -> dict:
    c = Comparison(tuple(stored["better"]), tuple(stored["worse"]), stored["same"])
    return {"better": list(c.better), "worse": list(c.worse), "same": c.same,
            "verdict": c.verdict, "chance_by_luck": round(c.p_value, 4)}


def _coverage(name: str, done: Sequence[ResultRow]) -> dict:
    sets = list(dict.fromkeys(r.question_set for r in done if r.configuration == name))
    return {"configuration": name, "measured": bool(sets), "sets": sets}


def _question_set(name: str) -> dict:
    questions = load_question_set(name)
    return {"name": name, "questions": [
        {"id": q.id, "question": q.question, "group": q.group, "as_of": q.as_of.isoformat(),
         "search_is_scored": bool(q.sections or q.quotes)} for q in questions]}
