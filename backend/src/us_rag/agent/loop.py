"""The agent loop and its final check (R1_lld.md §12).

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
from us_rag.query.numbers import SALES_METRICS, is_same_line, read_metrics
from us_rag.query.numbers_in_text import (
    ABSENT,
    PlacedNumber,
    contains_joined,
    extract_numbers,
    is_non_claim,
    joined_numbers,
    matches_value,
    placed_numbers,
    stated_scales,
    text_as_read,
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

# Shown when the LLM's own clarifying question states a figure. No word of it is the LLM's.
SAFE_QUESTION = ("I need one more detail to answer this. Which company, which figure and which "
                 "fiscal period do you mean?")

# A sentence ends at . ! or ? before a capital, a digit or a sign, and at a line break. The
# citations right after the full stop belong to the sentence before it.
_SENTENCE_END = re.compile(
    rf"(?:(?<!\w)(?P<word>[\w.&]+))?[.!?][\"'”’)]*(?:\s?{_MARK.pattern})*(?=\s+[\"'“‘(]?[-−A-Z0-9$€£¥])"
    rf"|\n(?:\s*{_MARK.pattern})*")
_ABBREVIATIONS = frozenset("inc corp co ltd plc vs approx no nos est mr ms mrs dr st jr sr jan feb mar "
                           "apr jun jul aug sep sept oct nov dec cf fig u.s u.k e.g i.e".split())

# The direction of a change, only from a word that stands right beside the figure
_RISE = r"rise|rises|rose|risen|rising|grow|grows|grew|grown|growing|growth|increase|increases|increased|increasing|up"
_FALL = (r"fall|falls|fell|fallen|falling|decline|declines|declined|declining|decrease|decreases"
         r"|decreased|decreasing|drop|drops|dropped|dropping|down")
_WORD_BEFORE = re.compile(
    rf"\b(?:(?P<rise>{_RISE})|(?P<fall>{_FALL}))(?: [a-z]+ly)?(?: by| of)?"
    r"(?: (?:about|around|just|over|under|some|almost|an?|more than|less than|[a-z]+ly))* ?\(?$",
    re.IGNORECASE)
_WORD_AFTER = re.compile(rf"^\)?[ -](?:(?P<rise>{_RISE})|(?P<fall>{_FALL}))\b", re.IGNORECASE)
_MINUS_BEFORE = re.compile(r"(?:^|[\s(])[-−]$")
# With one of these in the sentence, the word beside the figure may say the opposite of it
_TURNED_ROUND = re.compile(
    r"\b(?:not|no|never|neither|nor|without|rather|instead|negative|minus|loss|losses|lost|deficit"
    r"|outflows?|if|would)\b|n['’]t\b", re.IGNORECASE)
# The label `calculate` gives to a change of one looked-up figure into another
_SIMPLE_CHANGE = re.compile(
    r"(?:difference|percent_change|growth_rate)(?:: (?P<first>\S+ \S+) (?:Q[1-4] )?FY\d{4}"
    r" to (?P<second>\S+ \S+) (?:Q[1-4] )?FY(?P<later>\d{4}))?")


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
    failed_checks: int = 0


def run_agent(ctx: QuestionContext) -> LaneResult:
    """Answer ctx.question with at most ctx.settings.agent_max_steps LLM replies.

    One step = one LLM reply (run_prompt "agent_step", json_mode=True). For each step:
    - an unusable reply: its error becomes the next step's feedback; the step is used up;
    - the same tool with the same arguments: not run again, feedback names the earlier result;
    - a tool: results get their IDs from ResultList; a ToolError becomes feedback;
    - clarify: LaneResult("clarify", question, reason="agent_question"). A question that
      check_clarifying_question refuses is replaced by SAFE_QUESTION;
    - finish: check_agent_answer. A failed check: one more try with the feedback, if a step is
      left; a second failure abstains with "check_failed: <kinds>".
    Out of steps: abstain with reason "step_budget", listing the labels of what was found.

    Each step appends to ctx.trace.agent_steps:
        {"step", "action", "arguments", "result_ids", "error", "ms",
         "results", "metrics_not_looked_up", "prompt_version", "prompt_tokens",
         "completion_tokens"}
    (metrics_not_looked_up: see _not_looked_up; only a finish that cites a number fills it)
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
                  "ms": 0.0, "results": [], "metrics_not_looked_up": [],
                  "prompt_version": load_prompt("agent_step").version,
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
    without metric tools there are none. A question about net sales gets no revenue in
    its place (_refuse_another_metric)."""
    if action.name in METRIC_TOOLS:
        if ctx.segment:
            raise ToolError(f"{action.name} is not available for this question: {_TOTALS_ONLY}")
        _refuse_another_metric(ctx, action.arguments)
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


def _refuse_another_metric(ctx: QuestionContext, arguments: dict) -> None:
    """The question names some of net sales, sales and revenue, and the action asks for another:
    only for a company where that is the same line of the filing."""
    metric = arguments["metric"]
    asked = [key for key, _ in read_metrics(ctx.question) if key in SALES_METRICS]
    if metric not in SALES_METRICS or not asked or metric in asked:
        return
    companies = arguments.get("companies") or [arguments["company"]]
    tickers = dict.fromkeys(tools.ticker_of(ctx.conn, company) for company in companies)
    if other := [t for t in tickers if not any(
            is_same_line(ctx.conn, t, key, metric, ctx.as_of) for key in asked)]:
        raise ToolError(
            f"the question asks for {' and '.join(key.replace('_', ' ') for key in asked)}, and "
            f"{metric} is a different figure for {', '.join(other)}: look up {' or '.join(asked)}, "
            "or find the figure in the filing text (search_filings)")


def _not_looked_up(ctx: QuestionContext, results: ResultList) -> list[str]:
    """The metrics the question names that no tool looked up. A record for whoever reads the
    trace, not a refusal: "operating margin" is rightly answered from two other metrics."""
    held = {(n.ticker, n.metric) for n in results.numbers.values() if n.ticker and n.metric}
    return [name for key, name in read_metrics(ctx.question) if key is None or not any(
        is_same_line(ctx.conn, ticker, key, metric, ctx.as_of) for ticker, metric in held)]


def _finish(ctx: QuestionContext, state: _State, action: Action, record: dict, *,
            cut_off: bool) -> LaneResult | None:
    answer, citations = action.arguments["answer"], action.arguments["citations"]
    check = check_agent_answer(answer, citations, state.results, ctx.question, ctx.as_of)
    if cut_off:  # readable, but not known to be complete
        check = replace(check, ok=False, failures=(*check.failures, CheckFailure(
            "cut_off", "the reply was cut off at the length limit: be shorter")))
    record["result_ids"] = _cited(answer, citations)
    if any(i in state.results.numbers for i in record["result_ids"]):
        record["metrics_not_looked_up"] = _not_looked_up(ctx, state.results)
    if check.ok:
        _record_check(ctx, state, check)
        return _answered(answer, citations, state.results)
    return _refused(ctx, state, check, record)


def _clarify(ctx: QuestionContext, state: _State, action: Action, record: dict) -> LaneResult:
    question = action.arguments["question"]
    check = check_clarifying_question(question)
    _record_check(ctx, state, check)
    if not check.ok:
        record["error"] = "the question stated a figure: replaced by a fixed question"
        question = SAFE_QUESTION
    return LaneResult("clarify", question, reason="agent_question")


def _record_check(ctx: QuestionContext, state: _State, check: CheckResult) -> None:
    ctx.trace.checks.append({"lane": "agent", "attempt": state.failed_checks + 1,
                             **_describe_check(check)})


def _refused(ctx: QuestionContext, state: _State, check: CheckResult,
             record: dict) -> LaneResult | None:
    """The first failed check gives one more try, the second ends the question."""
    _record_check(ctx, state, check)
    state.failed_checks += 1
    kinds = ", ".join(sorted({f.kind for f in check.failures}))
    record["error"] = f"check failed: {kinds}"
    if state.failed_checks == 2:
        return LaneResult("abstained", "I found some data, but could not write a reply that it "
                          "supports.", reason=f"check_failed: {kinds}")
    state.check_feedback = (f"Your final answer was refused:\n{check.feedback()}\n"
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
    Numbers: each must be supported by a source cited IN THE SAME SENTENCE: a number result
    whose value, correctly rounded, is the figure (matches_value) and whose direction the
    sentence does not contradict (_contradicts), or a passage that contains it (text_mismatch).
    Years are looser: is_non_claim excuses one from the question or the as-of date, and one in
    any result's period, or in any passage cited in the text, passes. The as-of date and a
    result's period end may be written out in full ("January 26, 2025").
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
    numbers = _check_numbers(text, results, question, as_of)
    failures += numbers.failures
    return CheckResult(not failures, tuple(dict.fromkeys(failures)), numbers.numbers_checked,
                       (*excused, *numbers.numbers_excused))


def check_clarifying_question(text: str, results: ResultList | None = None, question: str = "",
                              as_of: date | datetime | None = None) -> CheckResult:
    """A question to the user states no figure: it may hold years and period labels (2025,
    FY2025, Q3), and no other number, in digits or in words. A figure repeated from the user's
    question would look confirmed by us, and one from a result would have no citation, so
    `results`, `question` and `as_of` no longer matter; they stay for the callers' sake."""
    numbers = extract_numbers(text)
    found = [m.raw for m in numbers if not m.is_year] + joined_numbers(text)
    found += [f"in {scale}s" for scale in sorted(stated_scales(text))]
    found += re.findall(r"\[[^\]]*\]", text)  # a citation mark, which would not be rendered
    failures = tuple(CheckFailure("number", f"{raw} is a figure; a clarifying question may name "
                                  "only years and periods") for raw in dict.fromkeys(found))
    return CheckResult(not failures, failures, len(found),
                       tuple(m.raw for m in numbers if m.is_year))


def _check_numbers(text: str, results: ResultList, question: str,
                   as_of: date | datetime) -> CheckResult:
    """Every number in `text` against the sources of its sentence. Digits joined to letters
    ("H100", "approx.500") must stand in a passage cited in the text, letter for letter."""
    failures, excused, checked = [], [], 0
    years = {int(year) for n in results.numbers.values()
             for year in re.findall(r"\d{4}", f"{n.period or ''} {n.period_end or ''}")}
    passages = [results.passages[i].text for i in _cited(text, ()) if i in results.passages]
    as_read = text_as_read(text)
    sentences = _sentences(as_read)
    for number in placed_numbers(text):
        mention = number.mention
        if is_non_claim(mention, question, as_of):
            excused.append(mention.raw)
            continue
        checked += 1
        if mention.is_year and (mention.value in years or any(
                text_mismatch(mention, passage) is None for passage in passages)):
            continue
        start, end = next((s, e) for s, e in sentences if number.start < e)
        if problem := _problem(number, as_read, start, end, results):
            failures.append(CheckFailure("number", f"{mention.raw} {problem}"))
    for word in joined_numbers(text):
        checked += 1
        if not any(contains_joined(word, passage) for passage in passages):
            failures.append(CheckFailure("number", f"{word} is not in a passage cited in the text: "
                                         "leave it out"))
    return CheckResult(not failures, tuple(dict.fromkeys(failures)), checked, tuple(excused))


def _sentences(text: str) -> list[tuple[int, int]]:
    """Start and end of each sentence. In doubt two sentences stay one, so that a figure is not
    cut off from its citation."""
    cuts = [m.end() for m in _SENTENCE_END.finditer(text)
            if not (m["word"] and (m["word"].lower() in _ABBREVIATIONS or len(m["word"]) == 1
                                   and m["word"].isalpha()))]
    return list(zip([0, *cuts], [*cuts, len(text) + 1], strict=True))


def _problem(number: PlacedNumber, text: str, start: int, end: int,
             results: ResultList) -> str | None:
    """What is wrong with the figure in the sentence text[start:end]; None if it is supported."""
    mention, sentence = number.mention, text[start:end]
    cited = _cited(sentence, ())
    before, after = text[start:number.start], text[number.end:end]
    fitting = [i for i, n in results.numbers.items() if matches_value(mention, n.value, n.unit)]
    told = [i for i in fitting if i in cited]
    if any(not _contradicts(before, after, sentence, results.numbers[i]) for i in told):
        return None
    mismatches = {text_mismatch(mention, results.passages[i].text)
                  for i in cited if i in results.passages}
    if None in mismatches:
        return None
    if told:
        way = "a fall" if results.numbers[told[0]].value < 0 else "a rise"
        return f"has the wrong direction beside it: {told[0]} is {way}"
    if fitting:
        return (f"is the value of {' or '.join(fitting)}, which its sentence does not cite: put the "
                "ID of the result a figure comes from in the same sentence")
    scale = "".join(f"; a source has the digits but {p}" for p in sorted(mismatches - {ABSENT}))
    return ("is not in any number result, nor in a passage cited in the same sentence: use a figure "
            "from the results, rounded correctly to at least two significant digits, or leave it "
            f"out{scale}")


def _contradicts(before: str, after: str, sentence: str, result: NumberResult) -> bool:
    """True if the figure is a change that our code calculated, and the word right beside the
    figure says the opposite ("fell 6.4%" for a rise). Everything unclear is let through: other
    results, changes between companies or backwards in time ("FY2024 was down $25.1 billion from
    FY2025"), negations, losses, and a direction word that is not next to the figure."""
    change = _SIMPLE_CHANGE.fullmatch(result.label)
    if (change is None or change["first"] != change["second"] or not result.value
            or "goes back in time" in (result.caveat or "") or _TURNED_ROUND.search(sentence)):
        return False
    if change["later"] and re.match(r"\W*(?:from|on|against|versus|vs\.?|compared (?:with|to)|relative to)"
                                    rf" (?:fiscal (?:year )?|FY ?)?{change['later']}\b", after,
                                    re.IGNORECASE):
        return False
    if _MINUS_BEFORE.search(before):
        return result.value > 0
    said = _WORD_AFTER.search(after) or _WORD_BEFORE.search(before)
    return said is not None and (said["rise"] is None) == (result.value > 0)


def _cited(answer: str, citations: Sequence[str]) -> list[str]:
    in_text = [i for mark in _MARK.findall(answer) for i in _ID.findall(mark)]
    return list(dict.fromkeys([*in_text, *citations]))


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
        places = 1 if abs(value) >= Decimal("0.01") else 2  # two significant digits: 0.72%
        return f"{_rounded(value, 4)} (as a percentage: {_rounded(value * 100, places)}%)"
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
