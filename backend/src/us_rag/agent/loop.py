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
from us_rag.agent.subjects import FIRST_DATE_MARK, MAX_DATES, disagreement
from us_rag.agent.types import Action, ActionError, NumberResult, ResultList, ToolError
from us_rag.models.base import LLM
from us_rag.prompts import load_prompt, run_prompt
from us_rag.query.numbers import SALES_METRICS, is_same_line, read_metrics
from us_rag.query.numbers_in_text import (
    ABSENT,
    NO_SCALE,
    NumberMention,
    contains_joined,
    extract_numbers,
    finer_form,
    is_non_claim,
    joined_numbers,
    matches_value,
    placed_numbers,
    stated_scales,
    text_as_read,
    text_mismatch,
)
from us_rag.query.stages.check import NotesAbove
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
# "operating income made up 45.6% of revenue" is no rise
_MADE_UP = re.compile(r"\bma(?:de|kes?|king) up\b", re.IGNORECASE)
_BACK_IN_TIME = "goes back in time"  # in the caveat `calculate` gives to swapped periods

# A sentence that continues the one before it brings in no new name. These may start any sentence.
_NAME = re.compile(r"(?<![\w[])[A-Z][\w&-]*")
_OPENERS = frozenset(
    "a after all also an and as at both but by compared during for from fy fiscal gross however in it"
    " its management net of on operating over overall revenue sales that the their these they this"
    " those up down was we while with year".split())

# "over the 2 years", "of the 3 companies": a count of what was looked up
_COUNT_BEFORE = re.compile(
    r"\b(?:over|during|across|in|of|for|between|among|the|these|those|last|past|previous|prior|first"
    r"|both|all) ?$", re.IGNORECASE)
_COUNT_AFTER = re.compile(r"[ -](?:fiscal |full |consecutive )?(year|quarter|month|compan)(?:s|y|ies)?\b",
                          re.IGNORECASE)
_POINTS_AFTER = re.compile(r" points?\b", re.IGNORECASE)  # "0.7 points", for a change of a ratio

_SHORT_YEAR = re.compile(r"FY ?['’]?(\d\d)", re.IGNORECASE)

# The label `calculate` gives to a change of one looked-up figure into another
_SIMPLE_CHANGE = re.compile(
    r"(?:difference|percent_change|growth_rate)(?:: (?P<first>\S+ \S+) (?:Q[1-4] |first [69] months of )?FY\d{4}"
    r" to (?P<second>\S+ \S+) (?:Q[1-4] |first [69] months of )?FY(?P<later>\d{4}))?")
# ... and to a change of one ratio, such as a margin, between two years
_RATIO_CHANGE = re.compile(
    r"difference: ratio: (?P<top>\S+ \S+) (?P<from>FY\d{4}) / (?P<bottom>\S+ \S+) (?P=from)"
    r" to ratio: (?P=top) (?P<to>FY\d{4}) / (?P=bottom) (?P=to)")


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
    added = []
    for number in found:
        result = results.add_number(number)  # the totals behind a calculated quarter come with it
        added += [*(results.numbers[i] for i in result.inputs if number.totals), result]
    return list({n.result_id: n for n in added}.values())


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
    check, used = _check_answer(answer, citations, state.results, ctx.question, ctx.as_of,
                                NotesAbove(ctx))
    if cut_off:  # readable, but not known to be complete
        check = replace(check, ok=False, failures=(*check.failures, CheckFailure(
            "cut_off", "the reply was cut off at the length limit: be shorter")))
    record["result_ids"] = _cited(answer, citations)
    if any(i in state.results.numbers for i in record["result_ids"]):
        record["metrics_not_looked_up"] = _not_looked_up(ctx, state.results)
    if check.ok:
        _record_check(ctx, state, check)
        return _answered(answer, [*citations, *used], state.results)
    return _refused(ctx, state, check, record, answer)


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


def _refused(ctx: QuestionContext, state: _State, check: CheckResult, record: dict,
             answer: str) -> LaneResult | None:
    """The first failed check gives one more try, the second ends the question. The LLM does not
    remember its answer, so it is shown again together with what to change in it."""
    _record_check(ctx, state, check)
    state.failed_checks += 1
    kinds = ", ".join(sorted({f.kind for f in check.failures}))
    record["error"] = f"check failed: {kinds}"
    if state.failed_checks == 2:
        return LaneResult("abstained", "I found some data, but could not write a reply that it "
                          "supports.", reason=f"check_failed: {kinds}")
    state.check_feedback = (
        f"Your final answer was refused. It was:\n{json.dumps(answer, ensure_ascii=False)}\n"
        f"What to change:\n{check.feedback()}\n"
        "Change only that, keep everything else, with all its citations, and reply again. This is "
        "the last try.")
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
                       question: str, as_of: date | datetime,
                       notes: NotesAbove | None = None) -> CheckResult:
    """The same promises as the text lane's check, against tool results: see _check_answer."""
    return _check_answer(answer, citations, results, question, as_of, notes)[0]


def _check_answer(answer: str, citations: Sequence[str], results: ResultList, question: str,
                  as_of: date | datetime,
                  notes: NotesAbove | None = None) -> tuple[CheckResult, list[str]]:
    """The check, and the number results that its figures rest on, cited themselves or not.

    Citations: at least one; every ID in the text or in `citations` exists; a filing ID typed
    into the text belongs to a result.
    Numbers: each must be supported by a source cited IN THE SAME SENTENCE: a number result
    whose value, correctly rounded, is the figure (matches_value) and whose direction the
    sentence does not contradict (_contradicts), or a passage that contains it (text_mismatch),
    with its scale, which may also stand above the passage in its section (`notes`; None: not read).
    Where the sentence names a company, a fiscal period or a metric, the number result must be
    about the same (subjects.py).
    A cited calculation also stands for its inputs, and cited inputs for their calculation
    (_covered). A sentence without a citation may use its neighbour's (_sources).
    A count of the periods or companies looked up ("the 2 years") is no figure (_is_count).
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

    text, excused, ends = _set_dates_aside(answer, results, as_of)
    numbers, used = _check_numbers(text, results, question, as_of, ends, notes)
    failures += numbers.failures
    return CheckResult(not failures, tuple(dict.fromkeys(failures)), numbers.numbers_checked,
                       (*excused, *numbers.numbers_excused)), used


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


def _check_numbers(text: str, results: ResultList, question: str, as_of: date | datetime,
                   ends: Sequence[date], notes: NotesAbove | None) -> tuple[CheckResult, list[str]]:
    """Every number in `text` against the sources of its sentence, and the number results that
    matched. Digits joined to letters ("H100", "approx.500") must stand in a passage cited in the
    text, letter for letter."""
    failures, excused, used, checked = [], [], [], 0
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
        at = next(k for k, (_, end) in enumerate(sentences) if number.start < end)
        start, end = sentences[at]
        before, after = as_read[start:number.start], as_read[number.end:end]
        if _is_count(mention, before, after, results, question):
            excused.append(mention.raw)
            continue
        checked += 1
        if mention.is_year and (mention.value in years or any(
                text_mismatch(mention, passage) is None for passage in passages)):
            continue
        if (short := _SHORT_YEAR.fullmatch(mention.raw)) and 2000 + int(short[1]) in years:
            continue  # "FY24"; subjects.py compares it with the result
        source, problem = _support(mention, before, after, as_read[start:end],
                                   _sources(as_read, sentences, at), results, ends, notes)
        if problem:
            failures.append(CheckFailure("number", f"{mention.raw} {problem}"))
        elif source:
            used.append(source)
    for word in joined_numbers(text):
        checked += 1
        if not any(contains_joined(word, passage) for passage in passages):
            failures.append(CheckFailure("number", f"{word} is not in a passage cited in the text: "
                                         "leave it out"))
    return CheckResult(not failures, tuple(dict.fromkeys(failures)), checked, tuple(excused)), used


def _sentences(text: str) -> list[tuple[int, int]]:
    """Start and end of each sentence. In doubt two sentences stay one, so that a figure is not
    cut off from its citation."""
    cuts = [m.end() for m in _SENTENCE_END.finditer(text)
            if not (m["word"] and (m["word"].lower() in _ABBREVIATIONS or len(m["word"]) == 1
                                   and m["word"].isalpha()))]
    return list(zip([0, *cuts], [*cuts, len(text) + 1], strict=True))


def _sources(text: str, sentences: list[tuple[int, int]], at: int) -> list[str]:
    """The IDs cited in a sentence. If it has none, those of the sentence before it, or else of
    the one after it: only within one line, and only if the later of the two brings in no new
    name, so that a citation about one company never serves a sentence about another."""
    def cited(k: int) -> list[str]:
        return _cited(text[slice(*sentences[k])], ()) if 0 <= k < len(sentences) else []

    def continues(k: int) -> bool:
        """Sentence k + 1 goes on about what sentence k was about."""
        first, second = text[slice(*sentences[k])], text[slice(*sentences[k + 1])]
        named = {name.lower() for name in _NAME.findall(first)} | _OPENERS
        return "\n" not in first and all(n.lower() in named for n in _NAME.findall(second))

    if own := cited(at):
        return own
    if (earlier := cited(at - 1)) and continues(at - 1):
        return earlier
    if (later := cited(at + 1)) and continues(at):
        return later
    return []


def _covered(cited: Sequence[str], results: ResultList) -> list[str]:
    """The number results that these citations stand for, the cited ones first.

    A calculation stands for its inputs, and theirs: our code made it from them. The other way
    round, a calculation is covered when ALL its inputs are. The two are not combined: from one
    calculation to another over a shared input would connect unrelated results. A calculation back
    in time must be cited itself, since only its caveat tells that its rise is a fall."""
    numbers = results.numbers
    up = [i for i in dict.fromkeys(cited) if i in numbers]
    down = list(up)
    for i in down:  # grows while it is read
        down += [j for j in numbers[i].inputs if j not in down]
    for i, n in numbers.items():  # inputs always come before what is calculated from them
        if (i not in up and len(set(n.inputs)) == 2 and set(n.inputs) <= set(up)
                and _BACK_IN_TIME not in (n.caveat or "")):
            up.append(i)
    return list(dict.fromkeys([*up, *down]))


def _is_count(mention: NumberMention, before: str, after: str, results: ResultList,
              question: str) -> bool:
    """True for "the 2 years", "last 3 quarters" or "of the 2 companies", if that many were looked
    up or the question says so. Any other count is a claim."""
    unit = _COUNT_AFTER.match(after)
    if unit is None or not mention.raw.isdigit() or not _COUNT_BEFORE.search(before):
        return False
    unit, numbers = unit[1].lower(), results.numbers.values()
    if re.search(rf"\b{mention.raw}[ -](?:fiscal |full )?{unit}", question, re.IGNORECASE):
        return True
    periods = {n.period for n in numbers if n.period}
    if unit == "compan":
        counts = {len({n.ticker for n in numbers if n.ticker})}
    elif unit == "quarter":
        counts = {len({p for p in periods if p.startswith("Q")})}
    elif unit == "month":  # "the first 6 months": a filed total
        counts = {int(p[0]) for p in periods if p[1:2] == "M"}
    else:
        years = {int(p[2:]) for p in periods if p.startswith("FY")}
        counts = {len(years), max(years) - min(years)} if years else set()
    return int(mention.raw) in counts


def _support(mention: NumberMention, before: str, after: str, sentence: str, cited: Sequence[str],
             results: ResultList, ends: Sequence[date],
             notes: NotesAbove | None) -> tuple[str | None, str | None]:
    """(the number result that supports the figure, None), (None, None) if a passage does, or
    (None, what is wrong and exactly what to change)."""
    numbers = results.numbers
    points = mention.scale is None and _POINTS_AFTER.match(after) is not None
    figure = replace(mention, scale="percent") if points else mention

    def possible(i: str) -> bool:
        return not points or (numbers[i].unit == "ratio"
                              and numbers[i].label.startswith("difference:"))

    def turned(i: str) -> bool:
        return _contradicts(figure, before, after, sentence, numbers[i])

    def other(i: str) -> str | None:
        """What the result is about, if the sentence says something else."""
        return disagreement(sentence, len(before), len(before) + len(mention_text), numbers[i], ends,
                            percent=figure.scale == "percent", passages=texts)

    mention_text = sentence[len(before):len(sentence) - len(after)]
    passages = [results.passages[i] for i in cited if i in results.passages]
    texts = [p.text for p in passages]
    covered = _covered(cited, results)
    fitting = [i for i in dict.fromkeys([*covered, *numbers])
               if possible(i) and matches_value(figure, numbers[i].value, numbers[i].unit)]
    others = {i: about for i in fitting if (about := other(i))}
    agreeing = [i for i in fitting if i not in others]
    told = [i for i in agreeing if i in covered]
    if source := next((i for i in told if not turned(i)), None):
        return source, None
    mismatches = {text_mismatch(mention, text) for text in texts}
    if None in mismatches or (notes is not None and any(
            text_mismatch(mention, p.text) == NO_SCALE and notes.support(mention, p) for p in passages)):
        return None, None

    if told:
        return None, f"has the wrong direction beside it: {_direction(numbers[told[0]])}"
    if addable := [i for i in agreeing if not turned(i)][:3]:
        found = " and ".join(f"{i} ({numbers[i].label})" for i in addable)
        add = " or ".join(f"[{i}]" for i in addable)
        which = "" if len(addable) == 1 else ", whichever you mean,"
        return None, (f"matches {found}: add {add}{which} in that sentence and keep the IDs already "
                      "there. If the sentence is about something else, the figure is wrong")
    if agreeing:
        return None, (f"matches {agreeing[0]}, but {_direction(numbers[agreeing[0]])}: correct the word "
                      f"beside it, and add [{agreeing[0]}] in that sentence")
    if others:
        i, about = next(iter(others.items()))
        return None, (f"is {i}, which is {about}: correct what the sentence says about the figure, or "
                      "use the figure of the result that you mean")
    for i in covered:
        if possible(i) and (finer := finer_form(figure, numbers[i].value, numbers[i].unit)):
            return None, f"is too coarse for {i}: write {finer}, not {mention.raw}"
    scale = "".join(f"; a source has the digits but {p}" for p in sorted(mismatches - {ABSENT}))
    known = "; ".join(f"{i} = {_readable(numbers[i].value, numbers[i].unit)}" for i in covered[:4])
    return None, ("matches no result, nor a passage cited in that sentence: leave it out, or use a "
                  "figure from the results as it is shown there"
                  f"{f' (the citations there give: {known})' if known else ''}{scale}")


def _direction(result: NumberResult) -> str:
    if result.label.startswith("ratio:"):
        return f"{result.result_id} is a ratio of two figures, not a change"
    return f"{result.result_id} is {'a fall' if (_change(result)[0] or 0) < 0 else 'a rise'}"


def _contradicts(mention: NumberMention, before: str, after: str, sentence: str,
                 result: NumberResult) -> bool:
    """True if the figure is a change that our code calculated, and the word right beside the
    figure says the opposite ("fell 6.4%" for a rise). Everything unclear is let through: other
    results, changes between companies or backwards in time ("FY2024 was down $25.1 billion from
    FY2025"), negations, losses, and a direction word that is not next to the figure.

    A ratio of two figures is no change at all: revenue at 106.4% of last year's did not grow
    106.4%."""
    said = _WORD_AFTER.search(after) or _WORD_BEFORE.search(before)
    if result.label.startswith("ratio:"):
        return (said is not None and mention.scale == "percent"
                and not _MADE_UP.search(before))
    value, later = _change(result)
    if not value or _TURNED_ROUND.search(sentence):
        return False
    if later and re.match(r"\W*(?:from|on|against|versus|vs\.?|compared (?:with|to)|relative to)"
                                    rf" (?:fiscal (?:year )?|FY ?)?{later}\b", after,
                                    re.IGNORECASE):
        return False
    if _MINUS_BEFORE.search(before):
        return value > 0
    return said is not None and (said["rise"] is None) == (value > 0)


def _change(result: NumberResult) -> tuple[Decimal | None, str | None]:
    """The change forward in time that a result states, and its later year; None if it states no
    such change, or is unclear about it."""
    if ratios := _RATIO_CHANGE.fullmatch(result.label):
        forward = ratios["from"] < ratios["to"]
        return (result.value if forward else -result.value), max(ratios["from"], ratios["to"])[2:]
    change = _SIMPLE_CHANGE.fullmatch(result.label)
    if (change is None or change["first"] != change["second"]
            or _BACK_IN_TIME in (result.caveat or "")):
        return None, None
    return result.value, change["later"]


def _cited(answer: str, citations: Sequence[str]) -> list[str]:
    in_text = [i for mark in _MARK.findall(answer) for i in _ID.findall(mark)]
    return list(dict.fromkeys([*in_text, *citations]))


def _set_dates_aside(answer: str, results: ResultList,
                     as_of: date | datetime) -> tuple[str, list[str], list[date]]:
    """The answer without the dates our own code supplied, those dates as written, and the period
    ends. The day in "the year ended January 26, 2025" is not a claimed figure. A period's end
    leaves a mark behind (character FIRST_DATE_MARK + its place in the list), which tells
    subjects.py the period that the sentence names."""
    ends = sorted({n.period_end for n in results.numbers.values() if n.period_end})[:MAX_DATES]
    marks = {form: chr(FIRST_DATE_MARK + i) for i, d in enumerate(ends) for form in _written(d)}
    forms = {*marks, *_written(_day(as_of))}
    pattern = re.compile(rf"\b(?:{'|'.join(re.escape(form) for form in sorted(forms))})\b")
    answer = re.sub("[\ue000-\uf8ff]", " ", answer)  # private characters are ours alone
    return (pattern.sub(lambda m: f" {marks.get(m[0], '')} ", answer), pattern.findall(answer), ends)


def _written(d: date) -> tuple[str, ...]:
    return (d.isoformat(), f"{d:%B} {d.day}, {d.year}", f"{d:%b} {d.day}, {d.year}",
            f"{d.day} {d:%B} {d.year}")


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
