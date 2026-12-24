"""Reads our own documents: sections, tables, and the anchors that GitHub gives to headings."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    title: str    # with its number, as in "12.5 Results so far"
    anchor: str
    level: int
    line: int     # of the heading, counted from 1
    text: str     # everything below the heading, its smaller headings included


def anchor(title: str) -> str:
    return re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")


def sections(text: str) -> list[Section]:
    lines = text.splitlines()
    heads, fenced = [], False
    for number, line in enumerate(lines, start=1):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and (match := re.match(r"(#{1,6}) (.+)", line)):
            heads.append((len(match[1]), match[2].strip(), number))
    found = []
    for i, (level, title, number) in enumerate(heads):
        end = next((n - 1 for lv, _, n in heads[i + 1:] if lv <= level), len(lines))
        found.append(Section(plain(title), anchor(plain(title)), level, number,
                             "\n".join(lines[number:end])))
    return found


def section(text: str, title: str) -> Section:
    for found in sections(text):
        if found.title == title:
            return found
    raise LookupError(f"no section {title!r}")


def tables(text: str, first_line: int = 1) -> list[list[dict[str, str]]]:
    """Each table as rows of column -> cell (Markdown as written), with the line of the row under
    "line". `first_line` is the number of the text's first line in its file."""
    found: list[list[dict]] = []
    header: list[str] | None = None
    fenced = False
    lines = text.splitlines()
    for i, line in enumerate(lines):
        fenced ^= line.startswith("```")
        if fenced or not line.startswith("|"):
            header = None
        elif header is None:
            header = _cells(line)
            found.append([])
        elif not set(line) <= set("|-: "):
            found[-1].append(dict(zip(header, _cells(line))) | {"line": first_line + i})
    return found


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def plain(text: str) -> str:
    """Without the marks of Markdown: links keep their words, code and bold their content."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text).replace("`", "").strip()
