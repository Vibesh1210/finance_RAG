"""configurations.json and results.json, from the same rows that the report shows."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from pathlib import Path

import yaml

from us_rag.configurations import Configuration, load_configurations
from us_rag.env import repo_root
from us_rag.eval import results as report
from us_rag.eval.key_state import CHECKS, STATE_FILE, KeyState, read_states
from us_rag.eval.question_sets import QUESTION_SETS, golden_folder, load_question_set, set_state
from us_rag.eval.results import ResultRow, Score, keys_now, newest_rows, provisional, read_rows
from us_rag.eval.runner import _averages, _read_records
from us_rag.eval.scoring import Comparison, compare
from us_rag.site_export import markdown
from us_rag.site_export.common import (
    DATA,
    Exported,
    ExportError,
    existing,
    file_source,
    read,
    section_source,
)
from us_rag.site_export.schema_check import names_field

FOLDER = "evaluation_results"
TEXTS = "backend/src/us_rag/site_export/texts.yaml"
_NOT_A_CHOICE = ("name", "based_on")


@lru_cache
def texts() -> dict:
    """The words of the site's data that a person wrote; everything else is read."""
    return yaml.safe_load(read(TEXTS))


def shown_rows() -> list[ResultRow]:
    """Rows of whole sets. The site has no place yet for the two halves of a set (EV1)."""
    return [r for r in newest_rows(read_rows(repo_root() / FOLDER)) if r.question_set in QUESTION_SETS]


def measured(rows: Sequence[ResultRow]) -> set[str]:
    return {row.configuration for row in rows if row.status == "complete"}


# ---- the records of a run, question by question ----

# Git does not hold them. Where they are missing, what was exported from them before is kept: a
# finished run never changes, so its ID is enough to know that the values still belong to the row.


def _run_file(run_id: str) -> str:
    return f"{FOLDER}/runs/{run_id}/questions.jsonl"


def _on_this_machine(path: str) -> bool:
    return (repo_root() / path).exists()


def run_records(run_id: str) -> dict[str, dict] | None:
    """Question -> its record in the run, read as the runner reads it. None: not on this machine."""
    records = _read_records((repo_root() / _run_file(run_id)).parent)
    return {r["id"]: r for r in records} or None


def records_of(row: ResultRow) -> dict[str, dict] | None:
    """The records behind a row, if their averages are the scores of the row."""
    records = run_records(row.run_id)
    if records and _averages(list(records.values())) != row.scores:
        raise ExportError(f"{row.run_id}: its records do not give the scores of its row")
    return records


def run_sources(rows: Iterable[ResultRow], file: Path) -> list[dict]:
    """The run files behind these rows and their parents, each with its hash."""
    kept = {s["path"]: s for s in (existing(file) or {"sources": []})["sources"]}
    paths = sorted({_run_file(i) for r in rows for i in (r.run_id, r.compared_run_id) if i})
    return [file_source(p) if _on_this_machine(p) else kept[p] for p in paths
            if _on_this_machine(p) or p in kept]


def kept_row(file: Path, run_id: str) -> dict:
    for row in (existing(file) or {"rows": []})["rows"]:
        if row["run_id"] == run_id:
            return row
    raise ExportError(f"{run_id}: its questions.jsonl is not on this machine, and {file} does not"
                      " hold the run yet")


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
        "answer_keys": answer_keys(done),
        "rows": [_row(row) for row in rows],
        "coverage": [_coverage(name, done) for name in known],
        "question_sets": [_question_set(name) for name in sets],
    }
    golden = {file for name in sets for file in _files(name)}
    if read_states(golden_folder()):  # nothing recorded: nothing read
        golden.add(STATE_FILE)
    return Exported(DATA / "results.json", "results", body, [
        file_source(f"{FOLDER}/results.jsonl"), file_source("configurations.yaml"),
        *(file_source(f"golden/{file}") for file in golden),
        *run_sources([r for r in done if _compares_more(r)], DATA / "results.json")])


def _files(name: str) -> list[str]:
    main, *side = QUESTION_SETS[name]
    return [main, *(file for file in side if (repo_root() / "golden" / file).exists())]


def answer_keys(rows: Sequence[ResultRow]) -> str:
    """`confirmed` when every row was measured on a set that has passed all three checks."""
    states = read_states(golden_folder())
    return "draft" if not rows or any(provisional(r, states) for r in rows) else "confirmed"


def _new_fields(where: str, fields: dict) -> dict:
    """The fields of ADR-0032, as far as the site's schema names them already."""
    return {name: value for name, value in fields.items() if names_field("results", where, name)}


def key_checks(state: KeyState) -> dict:
    """The state of a set and its checks, for people: who checked how many, and what failed."""
    return {"state": state.state, "checks": [
        {"check": name, "on": c.on, "by": c.by, "checked": c.checked, "failed": len(c.failed_keys),
         "written_by": c.writer or None, "sample_of": c.sample_of or None}
        for name in CHECKS if (c := state.checks.get(name))]}


def _row(r: ResultRow) -> dict:
    return _new_fields("rows", {
        "key_state": keys_now(r, read_states(golden_folder())), "judge": r.judge,
        "judge_state": r.judge_state}) | {
        "configuration": r.configuration, "question_set": r.question_set, "mode": r.mode,
        "run_id": r.run_id, "code_version": r.code_version, "finished_at": r.finished_at,
        "questions": r.questions, "errors": r.errors,
        "answer_keys": answer_keys([r]), "status": r.status, "reason": r.reason,
        "compared_with": r.compared_with, "compared_run_id": r.compared_run_id,
        "scores": _scores(r, r.scores),
        "comparisons": comparisons(r),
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


def _compares_more(r: ResultRow) -> bool:
    return r.mode == "search_only" and r.compared_run_id is not None


def comparisons(r: ResultRow) -> dict[str, dict]:
    """Won, lost and tied against the parent. The row holds this for some scores only; for a
    search row the others come from the records of both runs, through the evaluation's own
    `compare`. What the row does hold must come out the same."""
    found = {name: comparison(c) for name, c in r.comparisons.items()}
    if not _compares_more(r):
        return found
    mine, parent = run_records(r.run_id), run_records(r.compared_run_id)
    if not mine or not parent:
        return kept_row(DATA / "results.json", r.run_id)["comparisons"]
    for name in r.scores:
        c = compare(*({q: record["scores"][name] for q, record in records.items()
                       if name in record["scores"]} for records in (mine, parent)))
        if not (c.better or c.worse or c.same):
            continue  # a count of the whole run, such as look-ahead leaks
        again = comparison({"better": c.better, "worse": c.worse, "same": c.same})
        if found.setdefault(name, again) != again:
            raise ExportError(f"{r.run_id}: the row and the records disagree on who won {name}")
    return found


def comparison(stored: Mapping) -> dict:
    c = Comparison(tuple(stored["better"]), tuple(stored["worse"]), stored["same"])
    return {"better": list(c.better), "worse": list(c.worse), "same": c.same,
            "verdict": c.verdict, "chance_by_luck": round(c.p_value, 4)}


def _coverage(name: str, done: Sequence[ResultRow]) -> dict:
    sets = list(dict.fromkeys(r.question_set for r in done if r.configuration == name))
    return {"configuration": name, "measured": bool(sets), "sets": sets}


def _question_set(name: str) -> dict:
    questions = load_question_set(name)
    return {"name": name, **_new_fields("question_sets", {"key_checks": key_checks(set_state(name))}), "questions": [
        {"id": q.id, "question": q.question, "group": q.group, "as_of": q.as_of.isoformat(),
         "search_is_scored": bool(q.sections or q.quotes)} for q in questions]}
