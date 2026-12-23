"""Prompts, versioned like code (R1_lld.md §10).

Each prompt is one text file, `<name>.txt`, in this folder:

    version: generate.v1
    --- system ---
    ...
    --- prompt ---
    ... $question ...

`$name` marks a value to fill in; a literal dollar sign is written `$$`. Any change to the
wording must raise the version number, because the version is written to every trace.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from string import Template

from us_rag.models.base import LLM, LLMReply, ModelError
from us_rag.trace import Trace

_FILE = re.compile(r"version: (?P<version>\S+)\n--- system ---\n(?P<system>.*?)"
                   r"\n--- prompt ---\n(?P<prompt>.*)", re.DOTALL)


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    system: str
    template: str

    def render(self, **values: object) -> str:
        """KeyError if a value is missing, so a half-filled prompt is never sent."""
        return Template(self.template).substitute({k: str(v) for k, v in values.items()})


@lru_cache(maxsize=None)
def load_prompt(name: str) -> Prompt:
    match = _FILE.fullmatch((Path(__file__).parent / f"{name}.txt").read_text())
    if match is None:
        raise ValueError(f"prompt file {name}.txt does not have the expected layout")
    if not re.fullmatch(rf"{re.escape(name)}\.v\d+", match["version"]):
        raise ValueError(f"prompt {name}: version must look like {name}.v1")
    return Prompt(name, match["version"], match["system"].strip(), match["prompt"].strip())


def run_prompt(llm: LLM, trace: Trace, name: str, *, json_mode: bool = False,
               max_tokens: int | None = None, temperature: float = 0.0,
               **values: object) -> LLMReply:
    """Fill in a prompt, send it, and record the call in the trace, also if it fails. Every
    LLM call in the answering path goes through here; ModelError passes through to the caller."""
    prompt = load_prompt(name)
    text, start = prompt.render(**values), time.perf_counter()
    try:
        reply = llm.complete(text, system=prompt.system or None, json_mode=json_mode,
                             max_tokens=max_tokens, temperature=temperature)
    except ModelError as error:
        trace.failed_llm_call(name, prompt.version, llm.name,
                              (time.perf_counter() - start) * 1000, error)
        raise
    trace.llm_call(name, prompt.version, reply)
    return reply
