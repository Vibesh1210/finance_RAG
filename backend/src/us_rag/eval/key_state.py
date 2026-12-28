"""How far the answer keys of each question set have been checked (ADR-0032).

A set passes three checks, in this order:

    draft ─ source ─► source_checked ─ agent ─► agent_checked ─ owner ─► confirmed

    source   code compares every key with the filing or the facts    (eval/check_keys.py)
    agent    a second agent, not the writer, reads key and passage   (eval/check_keys.py)
    owner    the owner looks at a random sample of about 25 keys     (eval/spot_check.py)

The record is golden/set_states.yaml, written by these programs. It holds the fingerprint of the
set that was checked: a set whose files have changed since is a draft again. The state is always
worked out from the checks, so a word typed into the file confirms nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

STATE_FILE = "set_states.yaml"
CHECKS = ("source", "agent", "owner")
STATES = ("draft", "source_checked", "agent_checked", "confirmed")

_HEADER = """\
# How far the answer keys of each question set have been checked (ADR-0032).
# Written by `make keys-source`, `make keys-take` and `make spot-result`. Do not edit it: the state is
# worked out from the checks, and only for the content with this sha256. A set that is not listed, or
# whose files have changed since, is a draft. The `status:` lines in the question files mean nothing.
"""


@dataclass(frozen=True)
class Check:
    on: str          # UTC date
    by: str          # "code (...)", the model id of an agent as the person names it, or "the owner"
    checked: int     # how many keys were looked at
    failed_keys: Mapping[str, str] = field(default_factory=dict)  # question id -> what is wrong
    writer: str = ""                     # agent check: who wrote the keys; never the same as `by`
    only_labels: tuple[str, ...] = ()    # source check: keys of which code can check no content
    sample_of: int = 0                   # owner's check: keys in the whole set
    seed: int | None = None              # owner's check: the sample can be drawn again
    sample: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return self.checked > 0 and not self.failed_keys

    def as_dict(self) -> dict:
        data = {"on": self.on, "by": self.by, "checked": self.checked,
                "failed": len(self.failed_keys), "failed_keys": dict(self.failed_keys)}
        if self.writer:
            data["writer"] = self.writer
        if self.only_labels:
            data["only_labels"] = list(self.only_labels)
        if self.sample:
            data |= {"sample_of": self.sample_of, "seed": self.seed, "sample": list(self.sample)}
        return data


@dataclass(frozen=True)
class KeyState:
    sha256: str = ""
    checks: Mapping[str, Check] = field(default_factory=dict)

    @property
    def state(self) -> str:
        """The last check of an unbroken row of passed ones. A failed check sends the set back."""
        if any(not c.passed for c in self.checks.values()):
            return "draft"
        reached = 0
        while reached < len(CHECKS) and CHECKS[reached] in self.checks:
            reached += 1
        return STATES[reached]

    def as_dict(self) -> dict:
        return {"state": self.state, "sha256": self.sha256,
                "checks": {name: self.checks[name].as_dict() for name in CHECKS if name in self.checks}}


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def read_states(golden: Path) -> dict[str, KeyState]:
    path = golden / STATE_FILE
    data = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    return {name: KeyState(entry["sha256"], {
        check: _check(entry["checks"][check]) for check in CHECKS if check in entry["checks"]})
        for name, entry in data.items()}


def _check(data: dict) -> Check:
    known = {k: v for k, v in data.items() if k != "failed"}
    for name in ("only_labels", "sample"):
        known[name] = tuple(known.get(name, ()))
    return Check(**known)


def state_of(golden: Path, name: str, sha256: str) -> KeyState:
    """The recorded checks of this very content; nothing if the content has changed."""
    recorded = read_states(golden).get(name)
    return recorded if recorded and recorded.sha256 == sha256 else KeyState(sha256)


def record(golden: Path, name: str, sha256: str, check: str, result: Check) -> KeyState:
    """Adds one check. The order is fixed, so that the owner never reads keys that code or a
    second agent would have refused."""
    now = state_of(golden, name, sha256)
    for earlier in CHECKS[:CHECKS.index(check)]:
        if earlier not in now.checks or not now.checks[earlier].passed:
            raise ValueError(f"{name}: the {earlier} check has to pass first, on the set as it is now"
                             f" (state: {now.state})")
    # several names mean several handovers, and each was refused if its two names were equal
    if check == "agent" and "," not in result.by and result.by == result.writer:
        raise ValueError(f"{result.by} wrote these keys; another agent has to check them")
    if check == "owner" and "owner" in now.checks and not now.checks["owner"].passed:
        raise ValueError(f"{name}: the owner found wrong keys in this very content. Repair them; a"
                         " second look at unrepaired keys would only hide the first")
    states = read_states(golden)
    states[name] = KeyState(sha256, {**now.checks, check: result})
    text = yaml.safe_dump({n: states[n].as_dict() for n in sorted(states)}, sort_keys=False,
                          allow_unicode=True, width=100)
    (golden / STATE_FILE).write_text(_HEADER + text, encoding="utf-8")
    return states[name]
