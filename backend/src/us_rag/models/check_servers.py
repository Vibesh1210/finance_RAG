"""Do the model servers do what our clients need? Run it on the GPU machine after the servers
have started, and again on the laptop through the SSH tunnel.

    make models-check                                the servers named in the settings
    EMBED_URL=http://127.0.0.1:8001 RERANK_URL=http://127.0.0.1:8001 \\
        LLM_URL=http://127.0.0.1:8003 LLM_MODEL=gemma make models-check REPORT=report.md

It uses the real clients (`HttpEmbedder`, `HttpReranker`, `OpenAICompatibleLLM`), so a pass means
that the system itself can talk to the servers. It loads no model and needs no database. A role
without a URL is skipped. Besides "does it answer", it checks the limits the system relies on: a
text that is too long must be refused and never cut, a passage as long as our longest chunk must
be scored, and a prompt as large as the agent can send must be accepted whole.

Exit code: 0 all checks passed, 1 a check failed, 2 no server is named in the settings.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from us_rag.models.base import LLM, Embedder, ModelBadReply, ModelError, Reranker
from us_rag.models.factory import build_embedder, build_llm, build_reranker
from us_rag.settings import Settings, SettingsError, load_settings

RELATED = ("Supply chain disruptions could raise component costs",
           "Disruptions in the supply chain may raise the costs of components")
UNRELATED = "The board declared a quarterly cash dividend"
QUESTION = "What could raise component costs?"
# short, common words: one token each for the models we use, so a count of words is a count of
# tokens, give or take a few
FILLER = ("net", "tax", "cash", "debt", "cost", "sale", "risk", "rate", "loan", "unit")
LONGEST_CHUNK_TOKENS = 1634  # the longest stored chunk; the reranker reads it with the question
SPEED_TEXTS = 32


class CheckFailed(Exception):
    """The server answered, but not in the way the system needs."""


@dataclass(frozen=True)
class Result:
    role: str
    check: str
    ok: bool
    detail: str


def _words(count: int) -> str:
    return " ".join(FILLER[i % len(FILLER)] for i in range(count))


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return math.fsum(x * y for x, y in zip(a, b))  # both are normalised to length 1


def _timed(action: Callable[[], object]) -> float:
    start = time.perf_counter()
    action()
    return time.perf_counter() - start


def embedder_checks(embedder: Embedder, max_tokens: int) -> list[tuple[str, Callable[[], str]]]:
    def answers() -> str:
        health = embedder.health()
        if not health.ok:
            raise CheckFailed(health.detail)
        return f"{health.name} at {health.address}"

    def vectors() -> str:
        a, b, c = embedder.embed([*RELATED, UNRELATED], sparse=True)
        near, far = _cosine(a.dense, b.dense), _cosine(a.dense, c.dense)
        if not near > far:
            raise CheckFailed(f"two sentences about the same thing are no closer ({near:.2f}) "
                              f"than two unrelated ones ({far:.2f})")
        if not all(v.sparse for v in (a, b, c)):
            raise CheckFailed("a text came back without word weights")
        return (f"{len(a.dense)} numbers each; related {near:.2f}, unrelated {far:.2f}; "
                f"word weights for {len(a.sparse or {})} tokens")

    def refuses() -> str:
        try:
            embedder.embed([_words(2 * max_tokens)])
        except ModelBadReply as error:
            return f"refused: {error.cause[:120]}"
        raise CheckFailed(f"a text of about {2 * max_tokens} tokens was accepted. The server cut "
                          f"it, or its limit is above ours ({max_tokens}): the stored vector "
                          "would stand for a part of the text only")

    def speed() -> str:
        texts = [_words(min(400, max_tokens // 2)) for _ in range(SPEED_TEXTS)]
        seconds = _timed(lambda: embedder.embed(texts, sparse=True))
        return (f"{SPEED_TEXTS} passages with word weights in {seconds:.1f} s "
                f"({SPEED_TEXTS / seconds:.1f} per second)")

    return [("answers", answers), ("vectors and word weights", vectors),
            ("refuses a text that is too long", refuses), ("speed", speed)]


def reranker_checks(reranker: Reranker) -> list[tuple[str, Callable[[], str]]]:
    def answers() -> str:
        health = reranker.health()
        if not health.ok:
            raise CheckFailed(health.detail)
        return f"{health.name} at {health.address}"

    def order() -> str:
        right, wrong = reranker.score(QUESTION, [RELATED[0], UNRELATED])
        if not right > wrong:
            raise CheckFailed(f"the passage that answers scores {right:.2f}, the unrelated one "
                              f"{wrong:.2f}")
        return f"answering passage {right:.2f}, unrelated passage {wrong:.2f}"

    def long_passage() -> str:
        reranker.score(QUESTION, [_words(LONGEST_CHUNK_TOKENS)])
        return f"a passage of about {LONGEST_CHUNK_TOKENS} tokens was scored"

    def speed() -> str:
        passages = [_words(300) for _ in range(SPEED_TEXTS)]
        seconds = _timed(lambda: reranker.score(QUESTION, passages))
        return f"{SPEED_TEXTS} passages in {seconds:.1f} s ({SPEED_TEXTS / seconds:.1f} per second)"

    return [("answers", answers), ("ranks the answering passage first", order),
            ("reads our longest chunk", long_passage), ("speed", speed)]


def _changed(adjustments: Sequence[str]) -> str:
    return f" (our client had to change the request: {', '.join(adjustments)})" if adjustments else ""


def llm_checks(llm: LLM, prompt_tokens: int) -> list[tuple[str, Callable[[], str]]]:
    def answers() -> str:
        health = llm.health()
        if not health.ok:
            raise CheckFailed(health.detail)
        return f"{health.name} at {health.address}"

    def writes() -> str:
        reply = llm.complete("Reply with the one word: ready", max_tokens=20)
        return f"replied {reply.text.strip()[:40]!r}{_changed(reply.adjustments)}"

    def system_text() -> str:
        reply = llm.complete("Which company makes the iPhone?", max_tokens=20,
                             system="Answer with one word.")
        return f"replied {reply.text.strip()[:40]!r}{_changed(reply.adjustments)}"

    def json_reply() -> str:
        reply = llm.complete('Return a JSON object with the key "company" and the value "Apple". '
                             "Return nothing else.", json_mode=True, max_tokens=60)
        text = reply.text.strip()
        try:
            json.loads(text)
            how = "clean JSON"
        except ValueError:
            try:
                json.loads(text[text.index("{"):text.rindex("}") + 1])
            except ValueError:
                raise CheckFailed(f"no JSON object in the reply: {text[:80]!r}") from None
            how = "JSON with other text around it"
        return how + _changed(reply.adjustments)

    def long_prompt() -> str:
        prompt = (f"{_words(prompt_tokens)}\n\nIgnore the words above. Reply with the one word: "
                  "ready")
        try:
            reply = llm.complete(prompt, max_tokens=20)
        except ModelBadReply as error:
            raise CheckFailed(f"{error.cause[:160]}. Start the LLM server with a longer context: "
                              "the agent can send this much") from None
        if reply.prompt_tokens < 0.8 * prompt_tokens:  # every filler word is at least one token
            raise CheckFailed(f"the server counted only {reply.prompt_tokens} tokens for a prompt "
                              f"of about {prompt_tokens}: it cut the prompt without saying so. "
                              "Start the LLM server with a longer context")
        return (f"a prompt of about {prompt_tokens} tokens was accepted (the server counted "
                f"{reply.prompt_tokens})")

    def speed() -> str:
        start = time.perf_counter()
        reply = llm.complete("Explain in about 150 words what a supply chain is.", max_tokens=300)
        seconds = time.perf_counter() - start
        return (f"{reply.completion_tokens} tokens in {seconds:.1f} s "
                f"({reply.completion_tokens / seconds:.0f} per second)")

    return [("answers and lists the model", answers), ("writes", writes),
            ("takes a system text", system_text), ("returns JSON", json_reply),
            ("takes a prompt as long as the agent's", long_prompt), ("speed", speed)]


def longest_prompt(settings: Settings) -> int:
    """About the most tokens the system sends to the LLM in one prompt. The agent shows results up
    to twice the context budget (agent/loop.py). The budget is counted with `estimate_tokens`,
    which assumes 3.5 characters per token; our filings have 4.17, so the real count is lower by
    that ratio. 1,000 more for the instructions around the results."""
    return int(2 * settings.context_token_budget * 3.5 / 4.17) + 1000


def run_checks(role: str, checks: Sequence[tuple[str, Callable[[], str]]],
               say: Callable[[Result], None] = lambda _: None) -> list[Result]:
    """Every check runs, also after a failure: the report should show all that is wrong."""
    results = []
    for name, action in checks:
        try:
            result = Result(role, name, True, action())
        except CheckFailed as error:
            result = Result(role, name, False, str(error))
        except ModelError as error:
            result = Result(role, name, False, error.cause + _changed(error.adjustments))
        say(result)
        results.append(result)
    return results


def check_all(settings: Settings, say: Callable[[Result], None] = lambda _: None) -> list[Result]:
    """Checks every role that has a server in the settings. A role that runs inside our own
    process, or is switched off, is left out: there is no server to check."""
    results: list[Result] = []
    if settings.embed_provider == "http":
        results += run_checks("embedder", embedder_checks(
            build_embedder(settings), settings.embed_max_tokens), say)
    if settings.rerank_provider == "http":
        results += run_checks("reranker", reranker_checks(build_reranker(settings)), say)
    if settings.llm_provider == "openai_compatible":
        results += run_checks("LLM", llm_checks(build_llm(settings), longest_prompt(settings)), say)
    return results


def report(settings: Settings, results: Sequence[Result]) -> str:
    """The results as a Markdown page. It names models and addresses, never a key."""
    served = [("Embedder", settings.embed_provider == "http", settings.embed_model,
               settings.embed_url),
              ("Reranker", settings.rerank_provider == "http", settings.rerank_model,
               settings.rerank_url),
              ("LLM", settings.llm_provider == "openai_compatible", settings.llm_model,
               settings.llm_url)]
    failed = sum(not r.ok for r in results)
    lines = ["# Check of the model servers", "",
             f"Run on {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. "
             + (f"**{failed} of {len(results)} checks failed.**" if failed
                else f"**All {len(results)} checks passed.**"), "",
             "| Role | Model | Address |", "|---|---|---|"]
    lines += [f"| {role} | {model if on else 'not checked: no server in the settings'} | "
              f"{address if on else ''} |" for role, on, model, address in served]
    lines += ["", f"The embedder's limit for one text here: {settings.embed_max_tokens} tokens "
              "(`US_RAG_EMBED_MAXLEN`). It must be the same on both machines.", "",
              "| Role | Check | Result | What was seen |", "|---|---|---|---|"]
    lines += [f"| {r.role} | {r.check} | {'pass' if r.ok else '**FAIL**'} | "
              f"{r.detail.replace('|', '/')} |" for r in results]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the model servers named in the settings")
    parser.add_argument("--report", type=Path, help="also write the results to this Markdown file")
    args = parser.parse_args(argv)
    try:
        settings = load_settings()
    except SettingsError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    def say(result: Result) -> None:
        print(f"{'pass' if result.ok else 'FAIL'}  {result.role:<9} {result.check}: "
              f"{result.detail}", flush=True)

    results = check_all(settings, say)
    if not results:
        print("No model server is named in the settings. Set EMBED_URL, RERANK_URL, or LLM_URL "
              "with LLM_MODEL.", file=sys.stderr)
        return 2
    if args.report:
        args.report.write_text(report(settings, results))
        print(f"Report written to {args.report}")
    failed = sum(not r.ok for r in results)
    print(f"{failed} of {len(results)} checks failed." if failed
          else f"All {len(results)} checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
