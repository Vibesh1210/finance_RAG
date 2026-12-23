"""The agent loop and its final check (R1_lld.md §12). Owner: engineer G.

    question -> LLM picks one action -> our code runs the tool -> the result gets an ID -> ...
             -> finish -> final check -> answer, one retry, or abstain

Only the LLM's own reply is ever parsed as an action. Tool results are only shown to it.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from us_rag.agent import tools
from us_rag.agent.actions import (
    METRIC_TOOLS,
    TOOL_LINES,
    TOOL_LINES_WITHOUT_METRICS,
    parse_action,
)
from us_rag.agent.types import Action, ActionError, NumberResult, ResultList, ToolError
from us_rag.models.base import LLM
from us_rag.prompts import load_prompt, run_prompt
from us_rag.query.numbers_in_text import (
    ABSENT,
    NumberMention,
    contains_joined,
    extract_numbers,
    is_non_claim,
    joined_numbers,
    matches_value,
    text_mismatch,
)
from us_rag.query.stages.pipeline import _describe_check
from us_rag.query.stages.types import (
    CheckFailure,
    CheckResult,
    LaneResult,
    Passage,
    QuestionContext,
)
from us_rag.query.types import POSTURE
from us_rag.tokens import estimate_tokens

_TOTALS_ONLY = ("the system holds company totals only; product or segment figures must come from the"
                " filing text (search_filings)")
_MARK = re.compile(r"\[\s*[pr]\d+(?:\s*[,;]\s*[pr]\d+)*\s*\]")  # [r1] or [r1, p2]
_ID = re.compile(r"[pr]\d+")
_FILING_ID = re.compile(r"\b\d{10}-\d{2}-\d{6}\b")


@dataclass
class _Call:
    """A tool call that was made: its results, or the reason it gave none."""

    text: str
    result_ids: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class _State:
    results: ResultList = field(default_factory=ResultList)
    calls: dict[str, _Call] = field(default_factory=dict)
    searches: list[list[str]] = field(default_factory=list)  # passage IDs, newest search last
    feedback: str = ""        # about the last reply only
    check_feedback: str = ""  # stays until the next check, also while tools are called
    failed_checks: int = 0    # of answers and clarifying questions together


def run_agent(ctx: QuestionContext) -> LaneResult:
    """Answer ctx.question with at most ctx.settings.agent_max_steps LLM replies.

    One step = one LLM reply (run_prompt "agent_step", json_mode=True). For each step:
    - an unusable reply: its error becomes the next step's feedback; the step is used up;
    - the same tool with the same arguments: not run again, feedback names the earlier result;
    - a tool: results get their IDs from ResultList; a ToolError becomes feedback;
    - clarify: check_clarifying_question, then LaneResult("clarify", question,
      reason="agent_question");
    - finish: check_agent_answer. A failed check of either kind: one more try with the
      feedback, if a step is left; a second failure abstains with "check_failed: <kinds>".
    Out of steps: abstain with reason "step_budget", listing the labels of what was found.

    Each step appends to ctx.trace.agent_steps:
        {"step", "action", "arguments", "result_ids", "error", "ms",
         "results", "prompt_version", "prompt_tokens", "completion_tokens"}
    and each check to ctx.trace.checks as {"lane": "agent", "attempt", "ok", "failures", ...},
    in the shape pipeline.py uses.
    An answer: [r1] and [p2] replaced by their citations, the caveats of the cited numbers and
    POSTURE added, `numbers` = the NumberResults cited. A ModelError from the LLM passes
    through, at any step: ask() then sends the question to the text lane, or stops in strict
    mode.
    """
    llm, state, companies = ctx.require_llm(), _State(), _companies(ctx)
    budget = ctx.settings.agent_max_steps
    for step in range(1, budget + 1):
        record = {"step": step, "action": None, "arguments": {}, "result_ids": [], "error": None,
                  "ms": 0.0, "results": [], "prompt_version": load_prompt("agent_step").version,
                  "prompt_tokens": None, "completion_tokens": None}
        ctx.trace.agent_steps.append(record)
        start = time.perf_counter()
        try:
            outcome = _step(ctx, llm, state, companies, record, steps_left=budget - step + 1)
        except Exception as error:
            record["error"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            record["ms"] = round((time.perf_counter() - start) * 1000, 1)
        if outcome is not None:
            return outcome
    return _out_of_steps(state.results)


def _step(ctx: QuestionContext, llm: LLM, state: _State, companies: str, record: dict, *,
          steps_left: int) -> LaneResult | None:
    """One LLM reply and what follows from it. None: the loop goes on."""
    feedback = "\n".join(part for part in (state.check_feedback, state.feedback) if part)
    state.feedback = ""
    reply = run_prompt(
        llm, ctx.trace, "agent_step", json_mode=True, question=ctx.question,
        as_of=_day(ctx.as_of), companies=companies,
        metrics=(f"none for this question: {_TOTALS_ONLY}" if ctx.segment
                 else ", ".join(tools.METRICS)),
        tools=TOOL_LINES_WITHOUT_METRICS if ctx.segment else TOOL_LINES,
        results=_show_results(state, 2 * ctx.settings.context_token_budget),
        feedback=feedback, steps_left=steps_left)
    record.update(prompt_tokens=reply.prompt_tokens, completion_tokens=reply.completion_tokens)

    try:
        action = parse_action(reply.text)
    except ActionError as error:
        cut_off = " It was cut off at the length limit: be shorter." if (
            reply.finish_reason == "length") else ""
        record["error"] = f"{error}{cut_off}"
        state.feedback = f"Your last reply could not be used: {error}.{cut_off}"
        return None
    record.update(action=action.name, arguments=action.arguments)

    if action.name == "clarify":
        return _clarify(ctx, state, action, record)
    if action.name == "finish":
        return _finish(ctx, state, action, record, cut_off=reply.finish_reason == "length")
    _call_tool(ctx, state, action, record)
    return None


def _call_tool(ctx: QuestionContext, state: _State, action: Action, record: dict) -> None:
    text = json.dumps({"action": action.name, **action.arguments}, sort_keys=True,
                      ensure_ascii=False)
    if earlier := state.calls.get(text):
        record.update(result_ids=earlier.result_ids, error="repeated call: not run again")
        outcome = (f"it failed: {earlier.error}" if earlier.error
                   else f"its result is {', '.join(earlier.result_ids)}, shown above")
        state.feedback = f"You already made this call, and {outcome}. Do something else."
        if action.name == "search_filings" and earlier.result_ids:
            state.searches.append(earlier.result_ids)  # its passages are shown in full again
        return
    call = state.calls[text] = _Call(text)
    try:
        found = _run_tool(ctx, state.results, action)
    except ToolError as error:
        call.error = record["error"] = str(error)
        state.feedback = f"Your last call, {text}, gave no result: {error}."
        return
    call.result_ids = [r.result_id if isinstance(r, NumberResult) else r.passage_id for r in found]
    if action.name == "search_filings":
        state.searches.append(call.result_ids)
    record.update(result_ids=call.result_ids, results=[_describe(r) for r in found])


def _run_tool(ctx: QuestionContext, results: ResultList,
              action: Action) -> list[NumberResult] | list[Passage]:
    """The as-of date is added here, from the context: an action has no way to name one.

    A question about a product or segment (ctx.segment) gets no metric tool, so that a company's
    total can never be presented as the product's. `calculate` takes number results only, and
    without metric tools there are none."""
    if ctx.segment and action.name in METRIC_TOOLS:
        raise ToolError(f"{action.name} is not available for this question: {_TOTALS_ONLY}")
    a, dated = action.arguments, {"as_of": ctx.as_of}
    match action.name:
        case "lookup_metric":
            found = [tools.lookup_metric(ctx.conn, a["company"], a["metric"], a["period"], **dated)]
        case "get_series":
            found = tools.get_series(ctx.conn, a["company"], a["metric"], a["last_n"], **dated)
        case "compare_metrics":
            found = tools.compare_metrics(ctx.conn, a["companies"], a["metric"], a["period"],
                                          **dated)
        case "calculate":
            first, second = (results.number(result_id) for result_id in a["inputs"])
            found = [tools.calculate(a["operation"], first, second)]
        case "search_filings":
            return results.add_passages(tools.search_filings(ctx, a["query"], a["companies"]))
        case _:
            raise AssertionError(f"no tool for action {action.name!r}")
    return [results.add_number(number) for number in found]


def _finish(ctx: QuestionContext, state: _State, action: Action, record: dict, *,
            cut_off: bool) -> LaneResult | None:
    answer, citations = action.arguments["answer"], action.arguments["citations"]
    check = check_agent_answer(answer, citations, state.results, ctx.question, ctx.as_of)
    if cut_off:  # readable, but not known to be complete
        check = replace(check, ok=False, failures=(*check.failures, CheckFailure(
            "cut_off", "the reply was cut off at the length limit: be shorter")))
    record["result_ids"] = _cited(answer, citations)
    if check.ok:
        _record_check(ctx, state, check)
        return _answered(answer, citations, state.results)
    return _refused(ctx, state, check, record, "final answer")


def _clarify(ctx: QuestionContext, state: _State, action: Action,
             record: dict) -> LaneResult | None:
    question = action.arguments["question"]
    check = check_clarifying_question(question, state.results, ctx.question, ctx.as_of)
    if check.ok:
        _record_check(ctx, state, check)
        return LaneResult("clarify", question, reason="agent_question")
    return _refused(ctx, state, check, record, "clarifying question")


def _record_check(ctx: QuestionContext, state: _State, check: CheckResult) -> None:
    ctx.trace.checks.append({"lane": "agent", "attempt": state.failed_checks + 1,
                             **_describe_check(check)})


def _refused(ctx: QuestionContext, state: _State, check: CheckResult, record: dict,
             what: str) -> LaneResult | None:
    """The first failed check gives one more try, the second ends the question."""
    _record_check(ctx, state, check)
    state.failed_checks += 1
    kinds = ", ".join(sorted({f.kind for f in check.failures}))
    record["error"] = f"check failed: {kinds}"
    if state.failed_checks == 2:
        return LaneResult("abstained", "I found some data, but could not write a reply that it "
                          "supports.", reason=f"check_failed: {kinds}")
    state.check_feedback = (f"Your {what} was refused:\n{check.feedback()}\n"
                            "Correct it and reply again. This is the last try.")
    return None


def _answered(answer: str, citations: Sequence[str], results: ResultList) -> LaneResult:
    def sources(result_id: str) -> tuple[str, ...]:
        if result_id in results.numbers:
            return results.numbers[result_id].citations
        return (results.passages[result_id].citation,)

    def render(mark: re.Match) -> str:
        return " ".join(dict.fromkeys(
            s for result_id in _ID.findall(mark.group()) for s in sources(result_id)))

    cited = _cited(answer, citations)
    numbers = [results.numbers[i] for i in cited if i in results.numbers]
    caveats = dict.fromkeys(f"{n.label}: {n.caveat}" for n in numbers if n.caveat)
    parts = [_MARK.sub(render, answer), *(f"Note: {caveat}." for caveat in caveats), POSTURE]
    return LaneResult("answered", "\n\n".join(parts),
                      list(dict.fromkeys(s for i in cited for s in sources(i))), numbers=numbers)


def _out_of_steps(results: ResultList) -> LaneResult:
    labels = [n.label for n in results.numbers.values()]
    labels += dict.fromkeys(p.citation for p in results.passages.values())
    found = f" Found on the way: {'; '.join(labels)}." if labels else ""
    return LaneResult("abstained", "I ran out of steps before I had an answer that the sources "
                      f"support.{found}", reason="step_budget")


# ---- the final check ----


def check_agent_answer(answer: str, citations: Sequence[str], results: ResultList,
                       question: str, as_of: date | datetime) -> CheckResult:
    """The same promises as the text lane's check, against tool results.

    Citations: at least one; every ID in the text or in `citations` exists; a filing ID typed
    into the text belongs to a result.
    Numbers: each extract_numbers mention satisfies matches_value for some number result
    (rounding allowed), or text_mismatch finds nothing wrong for a passage cited in the text. is_non_claim excuses
    a year from the question or as-of date; a year in a result's period or period_end passes.
    The as-of date and a result's period end may be written out in full ("January 26, 2025").
    """
    failures = []
    cited = _cited(answer, citations)
    known = [*results.numbers, *results.passages]
    if not cited:
        failures.append(CheckFailure("citation", "the answer cites nothing: put the result ID "
                                     "after each claim, for example [r1]"))
    for result_id in cited:
        if result_id not in known:
            failures.append(CheckFailure("citation", f"{result_id} is not a result; the results "
                                         f"are: {', '.join(known) or 'none'}"))
    filings = {p.accession for p in results.passages.values()}
    filings.update(f for n in results.numbers.values() for c in n.citations
                   for f in _FILING_ID.findall(c))
    for filing in dict.fromkeys(_FILING_ID.findall(answer)):
        if filing not in filings:
            failures.append(CheckFailure("citation", f"no result comes from filing {filing}; "
                                         "cite result IDs only"))

    text, excused = _set_dates_aside(answer, results, as_of)
    cited_passages = [results.passages[i].text for i in _cited(answer, ())
                      if i in results.passages]
    numbers = _check_numbers(text, results, cited_passages, question, as_of, "is not in any "
                             "number result, nor in a passage cited in the text: use a figure "
                             "from the results, or leave it out")
    failures += numbers.failures
    return CheckResult(not failures, tuple(dict.fromkeys(failures)), numbers.numbers_checked,
                       (*excused, *numbers.numbers_excused))


def check_clarifying_question(text: str, results: ResultList, question: str,
                              as_of: date | datetime) -> CheckResult:
    """A question to the user states no figure of the LLM's own: every number in it is in the
    user's question, in a number result, or in a passage found. The same number rules as the
    final check; no citation is needed, because nothing is claimed."""
    text, excused = _set_dates_aside(text, results, as_of)
    sources = [question, *(p.text for p in results.passages.values())]
    numbers = _check_numbers(text, results, sources, question, as_of, "is neither in the user's "
                             "question nor in a result: leave it out")
    return CheckResult(numbers.ok, numbers.failures, numbers.numbers_checked,
                       (*excused, *numbers.numbers_excused))


def _check_numbers(text: str, results: ResultList, sources: Sequence[str], question: str,
                   as_of: date | datetime, complaint: str) -> CheckResult:
    """Every number in `text` against the number results (rounding allowed) and the `sources`
    (the strict rule). Digits joined to letters ("H100", "approx.500") must stand in a source
    letter for letter."""
    failures, excused, checked = [], [], 0
    years = {int(year) for n in results.numbers.values()
             for year in re.findall(r"\d{4}", f"{n.period or ''} {n.period_end or ''}")}
    for mention in extract_numbers(text):
        if is_non_claim(mention, question, as_of):
            excused.append(mention.raw)
            continue
        checked += 1
        problems = {text_mismatch(mention, source) for source in sources}
        if not ((mention.is_year and mention.value in years)
                or any(_matches_result(mention, n) for n in results.numbers.values())
                or None in problems):
            scale = "".join(f"; a source has the digits but {p}" for p in sorted(problems - {ABSENT}))
            failures.append(CheckFailure("number", f"{mention.raw} {complaint}{scale}"))
    for word in joined_numbers(text):
        checked += 1
        if not any(contains_joined(word, source) for source in sources):
            failures.append(CheckFailure("number", f"{word} {complaint}"))
    return CheckResult(not failures, tuple(dict.fromkeys(failures)), checked, tuple(excused))


def _cited(answer: str, citations: Sequence[str]) -> list[str]:
    in_text = [i for mark in _MARK.findall(answer) for i in _ID.findall(mark)]
    return list(dict.fromkeys([*in_text, *citations]))


def _matches_result(mention: NumberMention, result: NumberResult) -> bool:
    """matches_value, minus two roundings that would let a false statement pass: "$0 billion"
    for 400 million, and a dollar sign in front of a ratio."""
    if result.unit == "ratio" and "$" in mention.raw:
        return False
    if result.unit != "ratio" and mention.value == 0 and result.value != 0:
        return False
    return matches_value(mention, result.value, result.unit)


def _set_dates_aside(answer: str, results: ResultList,
                     as_of: date | datetime) -> tuple[str, list[str]]:
    """The answer without the dates our own code supplied, and those dates as written. The
    day in "the year ended January 26, 2025" is not a claimed figure."""
    days = {_day(as_of)} | {n.period_end for n in results.numbers.values() if n.period_end}
    forms = {form for d in days for form in (
        d.isoformat(), f"{d:%B} {d.day}, {d.year}", f"{d:%b} {d.day}, {d.year}",
        f"{d.day} {d:%B} {d.year}")}
    pattern = re.compile(rf"\b(?:{'|'.join(re.escape(form) for form in sorted(forms))})\b")
    return pattern.sub(" ", answer), pattern.findall(answer)


# ---- what the LLM and the trace see ----


def _companies(ctx: QuestionContext) -> str:
    rows = ctx.conn.execute(
        "SELECT t.ticker, c.name FROM tickers t JOIN companies c USING (company_id)"
        " WHERE t.valid_to IS NULL ORDER BY t.ticker").fetchall()
    named = f". Named in the question: {', '.join(ctx.tickers)}" if ctx.tickers else ""
    return "; ".join(f"{ticker} ({name})" for ticker, name in rows) + named


def _show_results(state: _State, passage_budget: int) -> str:
    """Every number in full, and every passage ID; the text of passages within the budget."""
    lines = [_show_number(n) for n in state.results.numbers.values()]
    lines += _show_passages(state, passage_budget)
    lines += [f"No result: {c.text}: {c.error}" for c in state.calls.values() if c.error]
    return "\n".join(lines) or "none yet"


def _show_passages(state: _State, budget: int) -> list[str]:
    """Whole passages while they fit, those of the newest search first. The others keep their
    ID and citation, so they can still be cited. The stubs count too: a budget that only
    covered the full texts would not bound the prompt.

    estimate_tokens, not count_tokens: the exact tokenizer is not installed where the agent
    runs without the `embed` group (the API container, CI)."""
    passages = state.results.passages
    shown = {i: _show_stub(p) for i, p in passages.items()}
    spent = sum(estimate_tokens(stub) for stub in shown.values())
    for result_id in dict.fromkeys(i for search in reversed(state.searches) for i in search):
        full = _show_passage(passages[result_id])
        extra = estimate_tokens(full) - estimate_tokens(shown[result_id])
        if spent + extra <= budget:
            shown[result_id], spent = full, spent + extra
    return list(shown.values())


def _show_stub(p: Passage) -> str:
    return f"{p.passage_id}: {p.citation} (text not shown again; search again to read it)"


def _show_number(n: NumberResult) -> str:
    computed = f"; calculated as {n.computation}" if n.computation else ""
    caveat = f"; caveat: {n.caveat}" if n.caveat else ""
    return f"{n.result_id}: {n.label} = {_readable(n.value, n.unit)}{computed}{caveat}"


def _readable(value: Decimal, unit: str) -> str:
    """The value in the form an answer uses, so that the LLM has nothing to convert."""
    if unit == "ratio":
        return f"{_rounded(value, 4)} (as a percentage: {_rounded(value * 100, 1)}%)"
    if unit != "USD":
        return f"{value} {unit}"
    for size, word in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million")):
        if abs(value) >= size:
            return f"{value} USD ({'-' if value < 0 else ''}${_rounded(abs(value) / size, 2)} {word})"
    return f"{value} USD"


def _rounded(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)  # as the check does


def _show_passage(p: Passage) -> str:
    """The source text inside marks it cannot close itself."""
    text = re.sub(r"<(?=\s*/?\s*passage)", "(", p.text, flags=re.IGNORECASE)
    return (f'<passage id="{p.passage_id}" source="{p.accession}, {p.doc_type}, {p.section}">\n'
            f"{text}\n</passage>")


def _describe(result: NumberResult | Passage) -> dict:
    if isinstance(result, NumberResult):
        return {"id": result.result_id, "label": result.label, "value": str(result.value),
                "unit": result.unit, "computation": result.computation, "caveat": result.caveat,
                "citations": list(result.citations)}
    return {"id": result.passage_id, "accession": result.accession, "section": result.section,
            "chunk_ids": list(result.chunk_ids)}


def _day(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value
