"""Configurations: WHICH version of each stage runs (HLD §8.9).

A configuration is one named choice of a version for every stage. All of them live in
`configurations.yaml`; each may be `based_on` another and list only what it changes. The
file is checked as a whole when loaded: an unknown name, version or key, or an impossible
combination, raises ConfigurationError before any question is answered.

`VERSIONS` below is the single list of allowed version names. A test asserts that each
stage's registry (`query/stages/registry.py`) implements exactly these names.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from us_rag.env import repo_root

CONFIGURATIONS_FILE = repo_root() / "configurations.yaml"

VERSIONS: dict[str, tuple[str, ...]] = {
    "router": ("rules", "model"),
    "rewrite": ("off", "multi_query", "multi_query_checked", "hyde", "decompose"),
    "keyword": ("off", "all_words", "any_words", "learned_sparse"),
    "rerank": ("off", "cross_encoder"),
    "context": ("top_results", "parent_expansion", "dedup"),
    "generate": ("written", "passages"),
    "check": ("standard", "with_groundedness"),
    "chunk_set": ("standard", "small", "parent_child"),
}
_SWITCHES = ("meaning", "agent", "graph")
_LIMITS = ("leg_k", "search_top_k", "passages_k")
_NESTED = {"search": ("meaning", "keyword"), "limits": _LIMITS}
_TOP_LEVEL = {"based_on", "search", "limits", "agent", "graph",
              *(name for name in VERSIONS if name != "keyword")}


class ConfigurationError(ValueError):
    """A configuration is unknown, malformed or impossible."""


@dataclass(frozen=True)
class Configuration:
    name: str
    based_on: str | None
    router: str
    rewrite: str
    meaning: bool        # meaning (dense vector) search on or off
    keyword: str         # keyword search version
    rerank: str
    context: str
    generate: str
    check: str
    chunk_set: str
    agent: bool
    graph: bool
    leg_k: int           # results taken from each search before fusion
    search_top_k: int    # chunks kept after fusion
    passages_k: int      # chunks that go forward to the context stage

    @property
    def rewrite_needs_llm(self) -> bool:
        return self.rewrite in ("multi_query", "multi_query_checked", "hyde")

    @property
    def needs_llm(self) -> bool:
        return (self.rewrite_needs_llm or self.generate == "written" or self.agent
                or self.check == "with_groundedness" or self.router == "model")

    @property
    def needs_reranker(self) -> bool:
        return self.rerank != "off"

    def as_dict(self) -> dict:
        return asdict(self)


def _version(value) -> str:
    # YAML 1.1 reads bare on/off as booleans; "off" is a version name here
    return {True: "on", False: "off"}[value] if isinstance(value, bool) else str(value)


def _flatten(name: str, body: dict) -> dict:
    if not isinstance(body, dict):
        raise ConfigurationError(f"{name}: expected settings, got {body!r}")
    unknown = set(body) - _TOP_LEVEL
    if unknown:
        raise ConfigurationError(f"{name}: unknown setting {sorted(unknown)}")
    flat: dict = {}
    for key, value in body.items():
        if key == "based_on":
            continue
        if key in _NESTED:
            extra = set(value) - set(_NESTED[key])
            if extra:
                raise ConfigurationError(f"{name}: unknown setting {sorted(extra)} under {key}")
            flat.update(value)
        else:
            flat[key] = value
    return flat


def _build(name: str, based_on: str | None, flat: dict) -> Configuration:
    missing = {*VERSIONS, *_SWITCHES, *_LIMITS} - set(flat)
    if missing:
        raise ConfigurationError(f"{name}: missing {sorted(missing)} (use based_on to inherit)")
    values: dict = {}
    for stage, allowed in VERSIONS.items():
        values[stage] = _version(flat[stage])
        if values[stage] not in allowed:
            raise ConfigurationError(
                f"{name}: {stage} version {values[stage]!r} is not one of {', '.join(allowed)}")
    for switch in _SWITCHES:
        if not isinstance(flat[switch], bool):
            raise ConfigurationError(f"{name}: {switch} must be on or off, got {flat[switch]!r}")
        values[switch] = flat[switch]
    for limit in _LIMITS:
        if type(flat[limit]) is not int or flat[limit] < 1:
            raise ConfigurationError(f"{name}: {limit} must be a whole number above zero")
        values[limit] = flat[limit]
    configuration = Configuration(name=name, based_on=based_on, **values)
    _reject_impossible(configuration)
    return configuration


def _reject_impossible(c: Configuration) -> None:
    if not c.meaning and c.keyword == "off":
        raise ConfigurationError(f"{c.name}: at least one of meaning and keyword search must be on")
    if c.context == "parent_expansion" and c.chunk_set != "parent_child":
        raise ConfigurationError(f"{c.name}: parent_expansion needs chunk_set parent_child")
    if c.check == "with_groundedness" and c.generate == "passages":
        raise ConfigurationError(f"{c.name}: groundedness has nothing to check without a written answer")
    if c.passages_k > c.search_top_k:
        raise ConfigurationError(f"{c.name}: passages_k cannot exceed search_top_k")


def parse_configurations(text: str) -> dict[str, Configuration]:
    raw = yaml.safe_load(text) or {}
    flats = {name: _flatten(name, body) for name, body in raw.items()}

    def resolve(name: str, seen: tuple[str, ...]) -> dict:
        if name in seen:
            raise ConfigurationError(f"based_on loop: {' -> '.join((*seen, name))}")
        parent = raw[name].get("based_on")
        if parent is None:
            return flats[name]
        if parent not in raw:
            raise ConfigurationError(f"{name}: based_on {parent!r}, which does not exist")
        return {**resolve(parent, (*seen, name)), **flats[name]}

    return {name: _build(name, raw[name].get("based_on"), resolve(name, ())) for name in raw}


def load_configurations(path: Path | None = None) -> dict[str, Configuration]:
    return parse_configurations((path or CONFIGURATIONS_FILE).read_text())


def get_configuration(name: str, path: Path | None = None) -> Configuration:
    configurations = load_configurations(path)
    if name not in configurations:
        raise ConfigurationError(
            f"unknown configuration {name!r}; known: {', '.join(sorted(configurations))}")
    return configurations[name]
