"""Company names in the graph: how two spellings are compared, and finding names in a text.

Only the legal suffix, punctuation and case are ignored. "Kubota Corp." and "Kubota" are one
company; "Kubota Tractor Corporation" is another. Merging by guess would invent links, so two
names that differ by more are one company only if a person wrote them into SAME_COMPANY.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import psycopg

_TOKEN = re.compile(r"&|\w+(?:[.'’]\w+)*")
_SUFFIXES = {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "llc",
             "llp", "lp", "plc", "ag", "sa", "se", "spa", "nv", "kgaa", "mbh", "com", "and"}


# Names of one company, the one that gives the key first. To extend: only the same company, or its
# only operating company, never a parent with several. After a change: us_rag.graph.renormalize
SAME_COMPANY = (
    ("Alphabet", "Google"),
    ("AMD", "Advanced Micro Devices"),              # "Advanced Micro Devices, Inc., or AMD"
    ("Cisco", "Cisco Systems"),
    ("Deere", "Deere Construction & Forestry"),     # a segment of Deere, named by Caterpillar
    ("Huawei", "Huawei Technologies"),              # "Huawei Technologies Co. Ltd., or Huawei"
    ("IBM", "International Business Machines"),
    ("Liugong", "Guangxi LiuGong Machinery"),
    ("Meta", "Meta Platforms", "Facebook"),
    ("SDLG", "Shandong Lingong Construction Machinery"),  # "... Machinery Co., Ltd. (SDLG, ...)"
    ("TSMC", "Taiwan Semiconductor Manufacturing", "Taiwan Semiconductor Manufacturing Company"),
)
# "CASE (part of CNH Industrial N.V.)" names CASE as a competitor, not CNH
_OWNER_FOLLOWS = re.compile(
    r"\b(?:(?:part|subsidiar(?:y|ies)|divisions?|units?|affiliates?|brands?|members?) of"
    r"|(?:owned|controlled) by|(?:JV|joint venture) with) (?:the |an? )?$", re.IGNORECASE)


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


def node_key(name: str) -> str:
    """The key under which a company is stored: that of its first name in SAME_COMPANY."""
    key = normalize(name)
    return next((normalize(names[0]) for names in SAME_COMPANY
                 if key in map(normalize, names)), key)


def spellings(name: str) -> list[str]:
    """The name itself, and the others in SAME_COMPANY."""
    key = node_key(name)
    others = next((names for names in SAME_COMPANY if normalize(names[0]) == key), ())
    return [name, *(n for n in others if normalize(n) != normalize(name))]


def only_as_owner(names: list[str], quote: str) -> bool:
    """True if the quote names this company (under any of `names`) only as the owner or partner of
    the one it is about. "Kubota" in "Kubota Farm & Industrial Machinery (part of Kubota
    Corporation)" is part of a longer name the first time, and an owner the second."""
    quote = " ".join(quote.split())
    found = tokens(quote)
    words, as_owner = [t.word for t in found], False
    for wanted in {tuple(normalize(name).split()) for name in names} - {()}:
        for i in range(len(words) - len(wanted) + 1):
            if tuple(words[i:i + len(wanted)]) != wanted:
                continue
            if _OWNER_FOLLOWS.search(quote[:found[i].start]):
                as_owner = True
            elif not _goes_on(quote, found, i + len(wanted)):
                return False
    return as_owner


def _goes_on(quote: str, found: list[Token], i: int) -> bool:
    """Is token i the next word of a longer name? "Kubota Farm" yes, "Komatsu Ltd." no."""
    return (i < len(found) and quote[found[i - 1].end:found[i].start] == " "
            and quote[found[i].start].isupper() and found[i].word not in _SUFFIXES)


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
    for short, aliases in companies.values():
        aliases += spellings(short)[1:]
    return companies
