# LLD · Agent lane

The agent lane answers questions that need several steps, such as "How fast did NVIDIA's revenue grow
in fiscal 2025?". An LLM (large language model) chooses each step; our code carries it out, does all
arithmetic and checks the final text. It is off by default and has not yet run with a real LLM.

Code: `backend/src/us_rag/agent/`.

| File | Holds |
|---|---|
| `types.py` | `Action`, `NumberResult`, `ResultList`, `ToolError`, `ActionError` |
| `actions.py` | The allowed actions; `parse_action(text) -> Action` |
| `tools.py` | The five tools, as plain functions. The MCP server uses the same ones |
| `loop.py` | `run_agent(ctx) -> LaneResult` and the final check |

## 1. The loop

```text
              ┌───────────2── one action, as JSON ────────┐
 question ─1─► LLM                                    parse_action
              ▲                                           │ 3
              └──4── results r1, p1; steps left ◄──── our tool
              │
              └──5── finish ──► check_agent_answer ──6──► answer
                                      │
                                      └─7─ reasons, one more try, then abstain
```

Arrows: 1 the question, date, tools and companies; 2 the LLM's reply; 3 a valid action; 4 everything found
so far; 5 the final text with result IDs; 6 the text with real sources; 7 what was wrong.

A worked example:

| Step | The LLM replies | Our code returns |
|---|---|---|
| 1 | `{"action": "get_series", "company": "NVDA", "metric": "revenue", "last_n": 2}` | `r1` = 60,922,000,000 for FY2024; `r2` = 130,497,000,000 for FY2025 |
| 2 | `{"action": "calculate", "operation": "percent_change", "inputs": ["r1", "r2"]}` | `r3` = 1.1420, or 114.2% |
| 3 | `{"action": "finish", "answer": "It grew by 114.2% [r3].", "citations": ["r3"]}` | Check passes; `[r3]` becomes the two filings |

## 2. Actions

Each reply is one JSON object. All arguments are required and no others are accepted.

| Action | Arguments | Gives |
|---|---|---|
| `lookup_metric` | `company`, `metric`, `period` | One number |
| `get_series` | `company`, `metric`, `last_n` (2 to 5) | One number per fiscal year, oldest first |
| `compare_metrics` | `companies`, `metric`, `period` | One number per company |
| `search_filings` | `query`, `companies` (empty: all) | Passages, through stages 1 to 4 of the text lane |
| `calculate` | `operation`, `inputs` (two number IDs) | One number |
| `finish` | `answer`, `citations` | The final check |
| `clarify` | `question` | A question to the user |

`parse_action` forgives one code fence and one leading `<think>` block, because some models add them.
It refuses text around the JSON, repeated keys, unknown arguments, control characters, and any argument
that sets a date. A refused reply still uses a step.

There are fourteen metrics, `gross_margin`, `net_sales` and `sales` included. The list is the numbers lane's
own (`HELD_METRICS`), so the two cannot differ. If the question says "net sales" and the LLM looks up
`revenue`, the call is refused, unless both are the same line in that company's filing. A period is written `FY2025` or `Q3 FY2025`;
"2025" alone is refused, because it does not say whether the fiscal or the calendar year is meant.

**Calculations** (inputs `a`, `b`; exact decimals, never floating point)

| Operation | Formula | Condition |
|---|---|---|
| `difference` | b − a | Same unit; not two metrics **and** two periods at once |
| `percent_change` | (b − a) / a | The same, and a above 0 |
| `ratio` | a / b | Same unit, b not 0 |
| `growth_rate` | (b / a)^(1 / years) − 1 | Same company and metric, full fiscal years, a earlier, both above 0 |

If the inputs run backwards in time, the result carries the caveat "this goes back in time".

## 3. What the LLM cannot do

| It cannot | Because |
|---|---|
| Change the as-of date | Code adds the date to every call; an action that names one is refused |
| Type a number into a calculation | `inputs` accepts result IDs only |
| Get a company total for a product question | See section 4 |
| Run for ever | 6 steps by default (`AGENT_MAX_STEPS`). One reply is one step, also an unreadable one |
| Repeat a call | The same call is not run twice; the LLM is told where its result is |
| Show an unchecked figure | Final answers are checked; a question to the user may hold no figure at all |

A tool that finds nothing raises a `ToolError`. The LLM reads the reason and can try something else.

## 4. Questions about one product or segment

"How fast did iPhone revenue grow?" is dangerous here: the metric tools hold whole-company figures, so
the LLM could present Apple's total growth as the iPhone's.

When `router.segment_named(question)` finds a product or segment, `ask()` puts the word into the
context. Then `lookup_metric`, `get_series` and `compare_metrics` are left out of the prompt and
refused if called anyway. Without them there are no number results, so `calculate` has nothing to
work on either. The figure can only come from a passage, word for word. If the filing states "up 4%",
that can be answered. If growth would have to be calculated from two figures in the text, it cannot.

## 5. The final check

`check_agent_answer(answer, citations, results, question, as_of) -> CheckResult`

| Checked | Rule |
|---|---|
| Citations | At least one; every ID exists; a filing ID typed into the text belongs to a result |
| Where a figure comes from | It must match a source cited **in the same sentence**. Citations directly after the full stop count |
| Numbers from tools | May be rounded, but correctly and at two or more significant digits |
| Direction | "Fell 6.4%" is refused if the calculated change is a rise |
| Numbers from passages | The strict rule of the text lane: same digits, stated scale |
| Dates | The as-of date and a period's end may be written out |
| Complete | A reply cut off at the length limit fails |

**Rounding, by example**

| Written | Exact value | Result |
|---|---|---|
| "$130.5 billion" | 130,497,000,000 | Pass |
| "$1 trillion" | 619 billion | Fail: one digit only |
| "$5 billion" | 5,000,000,000 | Pass: one digit is enough if it is exact |
| "0.7%" | 0.72% | Pass: a percentage may be written to a tenth of a point |
| "6%" | 6.43% | Fail: write 6.4% |
| "7" | 7.46 per share | Fail: a bare whole number never matches a ratio or a per-share value |

**Direction** is checked only where code can be sure: the result is a change that `calculate` worked out for
one metric of one company, and a listed word or a minus sign stands directly beside the figure.

**Why the same sentence?** Before, a figure passed if it matched any result. "Apple's revenue was $391.0
billion [r2]" could then hold the value of `r1`, another year, and the reader would open the wrong filing.

**Questions to the user** (`check_clarifying_question`) may hold only years and period labels. A figure
repeated from the user's question would look confirmed by us. If the LLM's question holds anything else, it
is replaced at once by a fixed one: "I need one more detail to answer this. Which company, which figure and
which fiscal period do you mean?" There is no retry, and it does not count as a failed check.

After the first failed final check, the LLM gets the reasons. After the second, the lane abstains with
`check_failed: …`.

**How strict is it?** (engineer's measurement, commit `c8ed0ef`) 68 correct and 73 wrong sentences were all
judged correctly. Of 32 correct sentences in a freer style, 4 were refused: "an increase of 0.7 points", "$6
billion" for 6.03 billion, a citation only in the next sentence, and "Over the 2 years". Each refusal costs
the one retry. How often a real LLM writes like that is not measured yet.

**Still not checked**

- what a figure refers to;
- direction words that are not beside the figure, or not on the list, and the sign of a plain result;
- small number words without a unit, "doubled", "a third of", and a count that looks like a year;
- a claim without numbers inside a question to the user.

## 6. What the LLM sees

Every number result is always shown, together with a readable form ("$130.50 billion"), so that the LLM
has nothing to convert. Passage texts are limited to twice the token budget, newest search first. The
others keep a one-line entry and can still be cited. Filing text stands between marks that it cannot
close itself.

## 7. How it ends

| End | Status and reason |
|---|---|
| Check passed | `answered`; caveats of the cited numbers are added as notes |
| Two failed checks | `abstained`, `check_failed: …` |
| No steps left | `abstained`, `step_budget`, with a list of what was found |
| The LLM asks the user | `clarify`, `agent_question`; in the LLM's words or the fixed ones |
| The LLM is down | The question goes to the text lane, `agent_unavailable`; an error in strict mode |

The trace records for each step: the action, its arguments, the results, the error, the time, the
prompt version and the tokens. A `finish` that cites a number also lists the metrics that the question
names and no tool looked up (`metrics_not_looked_up`). That is a note for the reader, not a refusal.

## 8. Tests that pin this

`test_agent_actions.py` (format), `test_agent_tools.py` (tools and arithmetic), `test_agent_loop.py`
(steps, checks, endings), `test_agent_segments.py` (product questions), `test_agent_net_sales.py` (net sales is not revenue), and six checks in gate R1, the
script that proves the promises of this build step. All use a stand-in LLM that returns prepared
replies.
