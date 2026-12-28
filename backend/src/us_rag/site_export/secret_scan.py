"""The scan that every exported file must pass (plan of the site, section 5.7)."""

from __future__ import annotations

import re
from collections.abc import Iterable

_RULES = {
    "a key": re.compile(
        r"AIza[\w-]{30,}|\bsk-[\w-]{16,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_\w{30,}|\bgithub_pat_\w{20,}"
        r"|\bhf_[A-Za-z0-9]{20,}|\bxox[abprs]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY"
        r"|\b(?:api[_-]?key|secret|token)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{16,}", re.IGNORECASE),
    "an e-mail address": re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}"),
    "a path of this machine": re.compile(r"/Users/|/home/\w|/private/(?:tmp|var)/"),
    "a database address": re.compile(r"\bpostgres(?:ql)?(?:\+\w+)?://|\bDATABASE_URL", re.IGNORECASE),
    "a private network address": re.compile(
        r"(?<![\d.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}"
        r"|169\.254(?:\.\d{1,3}){2}|127(?:\.\d{1,3}){3})(?![\d.]*\d)|\blocalhost:\d+"
        r"|://[\w.-]+\.(?:internal|local|lan)\b"),
    "the word password": re.compile("password", re.IGNORECASE),
}


def scan(text: str, secrets: Iterable[str] = ()) -> list[str]:
    """What is wrong with this text: the kind and the place, never the value itself. `secrets`
    are the real keys of this machine, which no pattern may recognise."""
    found = [f"line {text.count(chr(10), 0, match.start()) + 1} holds {kind}"
             for kind, rule in _RULES.items() for match in rule.finditer(text)]
    if any(secret and secret in text for secret in secrets):
        found.append("the file holds a key of this machine")
    return found


EMAIL_LEFT_OUT = "[e-mail address left out]"


def without_emails(value):
    """Press releases name a contact with an e-mail address. It is public, but the site does not
    spread it. The mark says that something is missing."""
    if isinstance(value, str):
        return _RULES["an e-mail address"].sub(EMAIL_LEFT_OUT, value)
    if isinstance(value, list):
        return [without_emails(item) for item in value]
    if isinstance(value, dict):
        return {key: without_emails(item) for key, item in value.items()}
    return value
