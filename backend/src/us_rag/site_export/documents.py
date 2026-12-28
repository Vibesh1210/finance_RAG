"""The files that come from our own documents: glossary, decisions, future, diagrams, status."""

from __future__ import annotations

import html
import importlib.util
import re
from collections.abc import Sequence
from types import ModuleType

from us_rag.env import repo_root
from us_rag.eval.results import ResultRow
from us_rag.site_export import markdown
from us_rag.site_export.common import (
    DATA,
    Exported,
    ExportError,
    file_source,
    read,
    section_source,
)
from us_rag.site_export.results import FOLDER, TEXTS, measured, shown_rows, texts

HLD = "docs/hld.md"
STATUS = "docs/status.md"
DRAWING_TOOL = "docs/tools/diagram_svg.py"
CARD_FIELDS = ("one_breath", "today", "next", "why_not_yet", "brings_it_in", "room_left")


def _anchored(path: str, title: str) -> str:
    return f"{path}#{markdown.section(read(path), title).anchor}"


def _rows(path: str, title: str, table: int = 0) -> list[dict]:
    found = markdown.section(read(path), title)
    return markdown.tables(found.text, found.line + 1)[table]


# ---- glossary.json ----


def glossary() -> Exported:
    chapter = markdown.section(read(HLD), "24. Glossary")
    terms = []
    for group in markdown.sections(chapter.text):
        for row in markdown.tables(group.text)[0]:
            term = markdown.plain(row["Term"])
            terms.append({"id": markdown.anchor(term), "term": term, "group": group.title,
                          "meaning": markdown.plain(row["Meaning"]),
                          "source": f"{HLD}#{group.anchor}"})
    if len({t["id"] for t in terms}) != len(terms):
        raise ExportError("two terms of the glossary have the same id")
    return Exported(DATA / "glossary.json", "glossary", {"terms": terms},
                    [section_source(HLD, "24. Glossary")])


# ---- decisions.json ----


def decisions() -> Exported:
    adrs = _adrs()
    words = texts()["decisions"]
    rows = _rows(HLD, "23. Decision summary")
    if {int(row["#"]) for row in rows} != set(words):
        raise ExportError(f"{TEXTS} and HLD section 23 number different decisions")
    entries = []
    for row in rows:
        number = int(row["#"])
        extra = dict(words[number])
        adr = extra.pop("adr")
        entries.append({
            "id": f"decision-{number}", "title": extra.pop("title"), "group": extra.pop("group"),
            "choice": markdown.plain(row["Decision"]),
            "reason": markdown.plain(row["Main reason"]), **extra,
            "adr": adrs[adr]["id"] if adr else None,
            "source": _anchored(HLD, "23. Decision summary")})
    return Exported(DATA / "decisions.json", "decisions",
                    {"decisions": entries, "adrs": list(adrs.values())},
                    [section_source(HLD, "23. Decision summary"),
                     section_source(HLD, "11. Technology choices"),
                     file_source("docs/adr/README.md"), file_source(TEXTS)])


def _adrs() -> dict[str, dict]:
    found = {}
    for row in _rows("docs/adr/README.md", "In force"):
        number, path = re.match(r"\[(.+?)\]\((.+?)\)", row["ADR"]).groups()
        found[number] = {"id": number, "title": markdown.plain(row["Decision"]),
                         "type": row["Type"], "path": f"docs/adr/{path}"}
    return found


# ---- future.json ----


# Boxes that the map of the site has and the drawing of HLD section 7 leaves out, with the section
# that describes the part.
_BOXES_OF_THE_MAP = {"GRAPH LANE": "8.7 GraphRAG example"}


def future() -> Exported:
    words = texts()["future"]
    boxes = " ".join(_boxes("7. Architecture overview"))
    cards = []
    for card in words["cards"]:
        if card["part"] in _BOXES_OF_THE_MAP:
            markdown.section(read(HLD), _BOXES_OF_THE_MAP[card["part"]])  # an error if it is gone
        elif card["part"] and card["part"] not in boxes:
            raise ExportError(f"future card {card['id']}: no box {card['part']!r} in HLD section 7")
        cards.append({key: card[key] for key in ("id", "group", "title", "part")} | {
            name: dict(zip(("text", "source"), card[name], strict=True)) for name in CARD_FIELDS})
    size = _rows(HLD, "18.1 Size")
    first, later = [key for key in size[0] if key not in ("", "line")]
    body = {
        "groups": [{"id": key, "title": title} for key, title in words["groups"].items()],
        "cards": cards,
        "scale": {
            "label": "Estimate, not built", "today": first, "later": later,
            "sizes": [{"what": markdown.plain(r[""]), "today": markdown.plain(r[first]),
                       "later": markdown.plain(r[later])} for r in size],
            "strains": [{"order": int(r["#"]), "strain": markdown.plain(r["Strain"]),
                         "change": markdown.plain(r["What would change"])}
                        for r in _rows(HLD, "18.2 What would strain first, and what would change")],
            "source": _anchored(HLD, "18. Scalability")},
        "left_out": [{"topic": markdown.plain(r["Topic"]), "why": markdown.plain(r["Why it is left out"]),
                      "brings_it_in": _or_none(r["What would bring it in"]),
                      "source": _anchored(HLD, "21.3 Data left out by choice")}
                     for r in _rows(HLD, "21.3 Data left out by choice")]}
    return Exported(DATA / "future.json", "future", body, [
        section_source(HLD, "21. Future scope"), section_source(HLD, "18. Scalability"),
        section_source(HLD, "7. Architecture overview"), file_source(TEXTS)])


def _or_none(cell: str) -> str | None:
    return None if cell in ("", "–") else markdown.plain(cell)


# ---- diagrams.json ----

# The drawing of the laptop names two ports of this machine. The site does not need them, and the
# secret scan refuses them. Same length, so the drawing keeps its shape.
_PORT = re.compile(r"127\.0\.0\.1:\d{4}")
_INSTEAD_OF_PORT = "its local port"


def diagrams() -> Exported:
    tool = _drawing_tool()
    found = []
    for title, anchor, text in _drawings(read(HLD), tool):
        drawn, replaced = _PORT.subn(_INSTEAD_OF_PORT, text)
        svg = tool.Diagram(drawn).svg(tool.MAX_FONT, title)
        found.append({
            "id": anchor, "section": title.partition(" ")[0].rstrip("."), "title": title,
            "labels": _labels(svg), "text": drawn, "svg": svg,
            "note": f"{replaced} addresses of this machine are written as "
                    f"'{_INSTEAD_OF_PORT}'" if replaced else None,
            "source": f"{HLD}#{anchor}"})
    return Exported(DATA / "diagrams.json", "diagrams", {"diagrams": found},
                    [file_source(HLD), file_source(DRAWING_TOOL)])


def _drawing_tool() -> ModuleType:
    """The program that draws the same pictures for the PDFs. It is not part of the package."""
    spec = importlib.util.spec_from_file_location("diagram_svg", repo_root() / DRAWING_TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _drawings(text: str, tool: ModuleType) -> list[tuple[str, str, str]]:
    """(title and anchor of the smallest section it stands in, the drawing), in order."""
    found = []
    parts = markdown.sections(text)
    for part, following in zip(parts, [*parts[1:], None]):
        own = part.text.splitlines()
        if following and following.level > part.level:  # its smaller sections come by themselves
            own = own[:following.line - part.line - 1]
        for block in re.findall(r"^```text\n(.*?)^```", "\n".join(own) + "\n", re.M | re.S):
            if tool.is_diagram(block):
                found.append((part.title, part.anchor, block.rstrip("\n")))
    return found


def _labels(svg: str) -> list[str]:
    words = (html.unescape(w).strip() for w in re.findall(r"<text[^>]*>([^<]*)</text>", svg))
    return list(dict.fromkeys(w for w in words if re.search(r"[A-Za-z]", w)))


def _boxes(title: str) -> list[str]:
    return [d for t, _, d in _drawings(read(HLD), _drawing_tool()) if t == title]


# ---- status.json ----


def status() -> Exported:
    items = []
    for row in _rows(STATUS, "What is built, and what shows that it works", 1):
        name, result = markdown.plain(row["Check"]), markdown.plain(row["Result"])
        source = (STATUS, row["line"], f"{name}: {result}")
        if match := re.match(r"([\d,]+) tests pass", result):
            passed = int(match[1].replace(",", ""))
            items.append(_item("tests", name, match[1], passed, passed, source))
        elif match := re.match(r"(\d+) of (\d+)", result):
            items.append(_item(markdown.anchor(name), name, match[0], int(match[1]), int(match[2]),
                               source))
        else:
            raise ExportError(f"{STATUS} line {row['line']}: cannot read {result!r}")
    items += _from_results(shown_rows())
    updated = re.search(r"Last updated: \*\*(\d{4}-\d\d-\d\d)\*\*", read(STATUS))
    return Exported(DATA / "status.json", "status", {"last_updated": updated[1], "entries": items},
                    [file_source(STATUS), file_source(f"{FOLDER}/results.jsonl")])


def _item(key: str, label: str, display: str, passed: int, total: int,
          source: tuple[str, int | None, str]) -> dict:
    path, line, text = source
    return {"id": key, "label": label, "value": passed, "total": total, "display": display,
            "all_passed": passed == total, "path": path, "line": line, "text": text}


def _from_results(rows: Sequence[ResultRow]) -> list[dict]:
    path = f"{FOLDER}/results.jsonl"
    done, known = len(measured(rows)), len(texts()["configurations"])
    scores = [r.scores["lookahead_leaks"] for r in rows if "lookahead_leaks" in r.scores]
    leaks = int(sum(s.value for s in scores))
    return [
        _item("configurations_measured", "Configurations with a result", f"{done} of {known}",
              done, known, (path, None, "Counted: configurations with a complete row")),
        {"id": "lookahead_leaks", "label": "Texts from the future, in all measured rows",
         "value": leaks, "total": None, "display": str(leaks), "all_passed": leaks == 0,
         "path": path, "line": None, "text": f"Sum of lookahead_leaks over {len(scores)} rows"}]
