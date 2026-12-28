"""What every exported file shares: the header, the sources, writing, comparing.

The site shows values and never calculates, so everything it shows is computed here. A file is
written only when it passes its schema and the secret scan, and only when its content changed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

from us_rag.env import repo_root
from us_rag.graph.names import our_companies
from us_rag.ingest.edgar import filing_index_url
from us_rag.site_export import markdown
from us_rag.site_export.schema_check import schema_problems
from us_rag.site_export.secret_scan import scan
from us_rag.trace import code_version

SCHEMA = 1
DATA = Path("frontend/src/data")
RECORDINGS = Path("frontend/public/recordings")
# In these two kinds `code_version` says which code gave the answer, so the version that wrote
# the file needs a name of its own.
OWN_VERSION = ("story", "recording")


class ExportError(RuntimeError):
    """The export stops: a source is missing, or a file would break a rule."""


@dataclass(frozen=True)
class Exported:
    """One file, ready to be checked and written."""

    path: Path   # from the root of the repository
    kind: str    # the schema: <kind>.schema.json
    body: dict
    sources: Sequence[dict] = field(default_factory=tuple)

    def document(self) -> dict:
        version = "export_code_version" if self.kind in OWN_VERSION else "code_version"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        unique = {source["path"]: source for source in self.sources}
        return {"schema": SCHEMA, "exported_at": now, version: code_version(),
                "sources": [unique[path] for path in sorted(unique)], **self.body}


def comparable(document: dict, kind: str) -> dict:
    """The document without what changes when nothing changed: the time of the export, and the
    version of the code that exported it (every commit gives a new one)."""
    skipped = {"exported_at", "export_code_version" if kind in OWN_VERSION else "code_version"}
    return {key: value for key, value in document.items() if key not in skipped}


def as_text(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=1) + "\n"


def problems_of(document: dict, kind: str, secrets: Iterable[str] = ()) -> list[str]:
    return schema_problems(document, kind) + scan(as_text(document), secrets)


def write(exported: Exported, *, root: Path | None = None, secrets: Iterable[str] = ()) -> bool:
    """True if the file was written; False if it already had this content. Nothing that breaks a
    rule is written."""
    # through JSON once, so that a date or a Decimal that slipped in is an error here
    document = json.loads(json.dumps(exported.document(), ensure_ascii=False))
    if problems := problems_of(document, exported.kind, secrets):
        raise ExportError(f"{exported.path}: " + "; ".join(problems[:8]))
    path = (root or repo_root()) / exported.path
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if comparable(old, exported.kind) == comparable(document, exported.kind):
            return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(as_text(document), encoding="utf-8")
    return True


# ---- sources ----


def file_source(path: str | Path) -> dict:
    """A file, named from the root of the repository, with the hash of its content."""
    full = repo_root() / path
    if not full.exists():
        raise ExportError(f"the source {path} does not exist on this machine")
    return {"path": str(path), "sha256": hashlib.sha256(full.read_bytes()).hexdigest()}


def section_source(path: str, title: str) -> dict:
    """One section of a Markdown file: a change elsewhere in the file does not touch it."""
    found = markdown.section(read(path), title)
    return {"path": f"{path}#{found.anchor}",
            "sha256": hashlib.sha256(found.text.encode()).hexdigest()}


def database_source(tables: str) -> dict:
    """The database has no hash; `make site-check` compares the values themselves."""
    return {"path": f"database: {tables}", "sha256": None}


def read(path: str | Path) -> str:
    return (repo_root() / path).read_text(encoding="utf-8")


# ---- values, ready to show ----


def utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def millions(value: Decimal | str) -> str:
    """416161000000 -> "$416,161 million". Only for whole millions: nothing is rounded."""
    amount = Decimal(value) / 1_000_000
    if amount != amount.to_integral_value():
        raise ExportError(f"{value} is not a whole number of millions")
    return f"${amount:,.0f} million"


def filings(conn: psycopg.Connection, accessions: Iterable[str]) -> dict[str, dict]:
    """accession -> company, form, public time and SEC link, in the order of the accessions."""
    wanted = sorted(set(accessions))
    names = our_companies(conn)
    rows = conn.execute(
        "SELECT d.accession, t.ticker, d.company_id, d.form, d.acceptance_datetime,"
        " d.primary_doc_url, c.cik FROM documents d JOIN companies c USING (company_id)"
        " JOIN tickers t USING (company_id) WHERE d.accession = ANY(%s)", (wanted,)).fetchall()
    found = {
        accession: {"ticker": ticker, "company": names[company_id][0], "form": form,
                    "public_at": utc(public),
                    # a filing known by its dates only has no document link: its index page instead
                    "url": url or filing_index_url(cik, accession)}
        for accession, ticker, company_id, form, public, url, cik in rows}
    if missing := set(wanted) - set(found):
        raise ExportError(f"filings not in the database: {sorted(missing)}")
    return {accession: found[accession] for accession in wanted}


def chunks(conn: psycopg.Connection, ids: Iterable[int]) -> dict[int, dict]:
    """Chunks of the set `standard`, with where they come from and when they became public."""
    wanted = sorted(set(ids))
    rows = conn.execute(
        "SELECT chunk_id, accession, section, doc_type, knowledge_time, text, token_count"
        " FROM chunks WHERE chunk_id = ANY(%s) ORDER BY chunk_id", (wanted,)).fetchall()
    found = {row[0]: {"accession": row[1], "section": row[2], "form": row[3],
                      "public_at": utc(row[4]), "text": row[5], "tokens": row[6]} for row in rows}
    if missing := set(wanted) - set(found):
        raise ExportError(f"chunks not in the database: {sorted(missing)}")
    return found


def existing(kind_path: Path) -> dict[str, Any] | None:
    path = repo_root() / kind_path
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
