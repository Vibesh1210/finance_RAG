"""Every exported file against its JSON Schema (frontend/src/data/schemas/). The schemas are the
fixed list of fields: a field they do not name stops the export."""

from __future__ import annotations

import json
from functools import lru_cache

# comes with `mcp`, a declared dependency
from jsonschema import Draft202012Validator, FormatChecker

from us_rag.env import repo_root

SCHEMAS = "frontend/src/data/schemas"


@lru_cache
def _validator(kind: str) -> Draft202012Validator:
    schema = json.loads((repo_root() / SCHEMAS / f"{kind}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def names_field(kind: str, *path: str) -> bool:
    """Does the site's list of fields name this one? "rows", "judge" means a field of each row. The
    site is closed on purpose, so a new field is left out of the export until both sides know it."""
    part = _validator(kind).schema
    for name in path:
        part = part.get("items", part).get("properties", {}).get(name)
        if part is None:
            return False
    return True


def schema_problems(document: dict, kind: str) -> list[str]:
    errors = sorted(_validator(kind).iter_errors(document), key=lambda e: list(map(str, e.path)))
    return [f"{'/'.join(map(str, e.absolute_path)) or 'file'}: {e.message[:200]}" for e in errors]
