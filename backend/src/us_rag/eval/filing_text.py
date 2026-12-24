"""What a checker is shown of a filing: the text around a quote or around a printed figure.

Tables are not in the chunks, so a figure is looked for in the filing itself, in the copy under
blobs/ that the ingestion read. Nothing here decides whether a key is right (ADR-0032).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import psycopg

from us_rag.env import repo_root
from us_rag.eval.scoring import contains_normalized, contains_quote, normalized
from us_rag.ingest.edgar import filing_index_url
from us_rag.ingest.narrative import blocks_from_html

CELLS_BEFORE, CELLS_AFTER = 60, 15  # enough to reach the heading of a table's columns
MOST_PLACES = 3
EXCERPT = 350  # characters on each side, for a person who reads 25 of them


@dataclass(frozen=True)
class Filing:
    accession: str
    company: str
    form: str
    public: str       # UTC date
    url: str
    blob_path: str | None


@dataclass(frozen=True)
class Shown:
    title: str
    text: str
    mark: str  # the quote or the printed figure that the text is shown for
    url: str


def filing(conn: psycopg.Connection, accession: str) -> Filing | None:
    row = conn.execute(
        "SELECT c.name, c.cik, d.form, d.acceptance_datetime AT TIME ZONE 'UTC', d.primary_doc_url,"
        " d.blob_path FROM documents d JOIN companies c USING (company_id) WHERE d.accession = %s",
        (accession,)).fetchone()
    if row is None:
        return None
    name, cik, form, public, url, blob_path = row
    return Filing(accession, name, form, public.date().isoformat(),
                  url or filing_index_url(cik, accession), blob_path)


def printed_forms(value: Decimal, unit: str) -> list[str]:
    """How a filing may print this figure: 416,161 (in millions), 1.46, 16.2 billion."""
    value = abs(value)
    if unit != "USD":
        return list(dict.fromkeys([f"{value:.2f}", f"{value.normalize():f}"]))
    forms = [f"{int(value.scaleb(-power)):,}" for power in (6, 3, 0) if value % 10**power == 0 and value]
    billions = value.scaleb(-9).normalize()
    if billions == round(billions, 3):
        forms.append(f"{billions:f} billion")
    return forms


def around_figure(blocks: Sequence[str], forms: Sequence[str]) -> list[tuple[str, str]]:
    """(the form found, the text around it) for the first few places that print the figure."""
    wanted = [(form, normalized(form)) for form in forms]
    found: list[tuple[str, str]] = []
    free = 0
    for i, block in enumerate(blocks):
        if i < free:
            continue  # shown already, in the text after the last place
        form = next((form for form, words in wanted if contains_normalized(normalized(block), words)), None)
        if form is None:
            continue
        found.append((form, " | ".join(blocks[max(0, i - CELLS_BEFORE):i + CELLS_AFTER])))
        free = i + CELLS_AFTER
        if len(found) == MOST_PLACES:
            break
    return found


@lru_cache(maxsize=4)
def filing_blocks(blob_path: str) -> tuple[str, ...]:
    """Every block and table cell of the filing, its press release exhibits included; empty if
    the copy is not on this machine."""
    main = repo_root() / blob_path
    files = [main]
    if (manifest := main.parent / "_manifest.json").exists():
        files += [main.parent / name for name in json.loads(manifest.read_text())["exhibits"]]
    return tuple(b.text for f in files if f.is_file() for b in blocks_from_html(Path(f).read_bytes()))


def show_figure(source: Filing, value: Decimal, unit: str, what: str) -> list[Shown]:
    """The places of a filing that print a figure. An empty list means that the filing, as it
    is stored here, does not print it in any known form."""
    if not source.blob_path:
        return []
    places = around_figure(filing_blocks(source.blob_path), printed_forms(value, unit))
    return [Shown(f"{title(source)}: {what}", text, form, source.url) for form, text in places]


def show_quote(conn: psycopg.Connection, source: Filing, section: str, quote: str) -> Shown:
    """The stored piece of the section that holds the quote. Check 1 has made sure there is one."""
    texts = [r[0] for r in conn.execute(
        "SELECT text FROM chunks WHERE accession = %s AND section = %s ORDER BY chunk_id",
        (source.accession, section)).fetchall()]
    text = next((t for t in texts if contains_quote(t, quote)), "(the quote is not in the stored text)")
    return Shown(f"{title(source)}: {section}", text, quote, source.url)


def title(source: Filing) -> str:
    return f"{source.company}, form {source.form}, filing {source.accession}, public since {source.public}"


def excerpt(shown: Shown) -> str:
    """The marked words with the sentences around them, cut at a space."""
    text = " ".join(shown.text.split())
    at = normalized(text).find(normalized(shown.mark))
    if at < 0:
        return text[:2 * EXCERPT]
    start, end = max(0, at - EXCERPT), min(len(text), at + len(shown.mark) + EXCERPT)
    if start:
        start = text.find(" ", start) + 1
    if end < len(text):
        end = text.rfind(" ", 0, end)
    return ("… " if start else "") + text[start:end] + (" …" if end < len(text) else "")
