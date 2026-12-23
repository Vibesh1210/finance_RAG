"""Company names in the graph: how two spellings are compared, and finding names in a text.

Only the legal suffix, punctuation and case are ignored. "Kubota Corp." and "Kubota" are one
company; "Kubota Tractor Corporation" is another. Merging by guess would invent links.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import psycopg

_TOKEN = re.compile(r"&|\w+(?:[.'’]\w+)*")
_SUFFIXES = {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "llc",
             "llp", "lp", "plc", "ag", "sa", "se", "spa", "nv", "kgaa", "mbh", "com", "and"}


@dataclass(frozen=True)
class Token:
    word: str
    start: int
    end: int


def tokens(text: str) -> list[Token]:
    """Words in comparable form: "Moody's" -> moody, "N.V." -> nv, "&" -> and."""
    found = []
    for match in _TOKEN.finditer(text):
        word = re.sub(r"['’]s$", "", match.group().lower())
        word = word.removesuffix(".com").replace(".", "").replace("'", "").replace("’", "")
        found.append(Token("and" if word == "&" else word, *match.span()))
    return found


def normalize(name: str) -> str:
    """The key of a node. Empty if the name has no words."""
    words = [t.word for t in tokens(re.sub(r"\(.*?\)|/\w+\s*$", " ", name))]
    if len(words) > 1 and words[0] == "the":
        words = words[1:]
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
    return " ".join(words)


def find_name(name: str, text_tokens: list[Token]) -> tuple[int, int] | None:
    """Position (first token, one past the last) of the first whole-word match, or None."""
    wanted = normalize(name).split()
    words = [t.word for t in text_tokens]
    for i in range(len(words) - len(wanted) + 1):
        if wanted and words[i:i + len(wanted)] == wanted:
            return i, i + len(wanted)
    return None


def our_companies(conn: psycopg.Connection) -> dict[int, tuple[str, list[str]]]:
    """company_id -> (short name to show, every known alias) for the companies we cover."""
    rows = conn.execute(
        "SELECT c.company_id, a.alias FROM companies c JOIN name_aliases a USING (company_id)"
        " ORDER BY c.company_id, a.alias = c.name, length(a.alias) < 5, length(a.alias),"
        " a.alias COLLATE \"C\"").fetchall()
    companies: dict[int, tuple[str, list[str]]] = {}
    for company_id, alias in rows:
        companies.setdefault(company_id, (alias, []))[1].append(alias)
    return companies
