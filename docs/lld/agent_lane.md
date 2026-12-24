# LLD · Agent lane

The agent lane answers questions that need several steps, such as "How fast did NVIDIA's revenue grow in
fiscal 2025?". An LLM (large language model) chooses each step; our code carries it out, does all
arithmetic and checks the final text. It is off by default. It has answered one question with a real LLM,
and it has no results row, so do not rely on it yet. This low-level design (LLD) describes the loop, the
tools and the check.

| File in `backend/src/us_rag/` | Holds |
|---|---|
| `agent/types.py` | `Action`, `NumberResult`, `Subject`, `ResultList`, `ToolError`, `ActionError` |
| `agent/actions.py` | The allowed actions; `parse_action(text) -> Action` |
| `agent/tools.py` | The five tools, as plain functions. The MCP server uses the same ones |
| `agent/loop.py` | `run_agent(ctx) -> LaneResult` and the final check |
| `agent/subjects.py` | What a sentence says a figure is about: company, period, metric |
| `prompts/agent_step.txt` | The instructions to the LLM, version `agent_step.v6` |

## 1. The loop

```text
              ┌───────────2── one action, as JSON ────────┐
              │                                           ▼
 question ─1─► LLM                                    parse_action
              ▲                                           │ 3
              │                                           ▼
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
| 3 | `{"action": "finish", "answer": "NVIDIA's revenue grew by 114.2% in fiscal 2025 [r3].", "citations": ["r3"]}` | Check passes; `[r3]` becomes the two filings |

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

`parse_action` forgives one code fence and one leading `<think>` block, because some models add them. It
refuses text around the JSON, repeated keys, unknown arguments, control characters, and any argument that
sets a date. A refused reply still uses a step.

There are fourteen metrics, `gross_margin`, `net_sales` and `sales` included. The list is the numbers
lane's own (`HELD_METRICS`), so the two cannot differ. If the question says "net sales" and the LLM looks
up `revenue`, the call is refused, unless both are the same line in that company's filing. A period is
written `FY2025` or `Q3 FY2025`; "2025" alone is refused, because it does not say whether the fiscal or
the calendar year is meant.

**Calculations** (inputs `a`, `b`; exact decimals, never floating point)

| Operation | Formula | Condition |
|---|---|---|
| `difference` | b − a | Same unit; not two metrics **and** two periods at once |
| `percent_change` | (b − a) / a | The same, and a above 0 |
| `ratio` | a / b | Same unit, b not 0 |
| `growth_rate` | (b / a)^(1 / years) − 1 | Same company and metric, full fiscal years, a earlier, both above 0 |

If the inputs run backwards in time, the result carries the note "this goes back in time".

**What a number result carries** (`NumberResult`): `label`, `value`, `unit`, `citations`, `ticker`,
`metric`, `period`, `period_end`, `computation`, `caveat`, `result_id`, and four fields for the final
check:

| Field | Holds |
|---|---|
| `inputs` | The IDs of the results a calculation was made from |
| `also_called` | Other metric names for the same line of this company's filing. Apple's revenue is also its net sales; Walmart's is not |
| `about` | For a calculation: every looked-up figure behind it, each with company, metric and period |
| `totals` | For a calculated quarter of cash flow: the two filed totals it was made from (`FiledTotal`: label, value, period such as `6M FY2025`, period end, citation, note) |

**A calculated quarter of cash flow.** Its two totals ([ADR-0026](../adr/ADR-0026-quarterly-cash-flow-by-subtraction.md))
become results of their own, placed before it. The LLM may quote and cite them, for example "$53,887
million in the first six months of fiscal 2025". The citation of that total reads "Q2 FY2025", because the filing
is the one for the second quarter; only the label says "first 6 months". The result carries the note "calculated from two filed
year-to-date totals, not filed itself".

## 3. What the LLM cannot do

| It cannot | Because |
|---|---|
| Change the as-of date | Code adds the date to every call; an action that names one is refused |
| Type a number into a calculation | `inputs` accepts result IDs only |
| Get a company total for a product question | See the next heading |
| Run for ever | 6 steps by default (`AGENT_MAX_STEPS`). One reply is one step, also an unreadable one |
| Repeat a call | The same call is not run twice; the LLM is told where its result is |
| Show an unchecked figure | Final answers are checked; a question to the user may hold no figure at all |

A tool that finds nothing raises a `ToolError`. The LLM reads the reason, in the numbers lane's own words,
and can try something else. An unknown metric gives an error that lists the valid ones.

## 4. Questions about one product or segment

"How fast did iPhone revenue grow?" is dangerous here: the metric tools hold whole-company figures, so the
LLM could present Apple's total growth as the iPhone's.

When `router.segment_named(question)` finds a product or segment, `ask()` puts the word into the context.
Then `lookup_metric`, `get_series` and `compare_metrics` are left out of the prompt and refused if called
anyway. Without them there are no number results, so `calculate` has nothing to work on either. The figure
can only come from a passage, word for word. If the filing states "up 4%", that can be answered. If growth
would have to be calculated from two figures in the text, it cannot.

## 5. The final check

```python
check_agent_answer(answer, citations, results, question, as_of, notes=None) -> CheckResult
```

```text
 one figure in a sentence
      │ 1  which results are cited in this sentence?
      ▼
 is there one with this value, correctly rounded? ── no ──► does a cited passage hold it?
      │ 2                                                        │ 4
      ▼                                                          ▼
 is it about the company, period and metric               yes: accept
 that the sentence names, and the right direction?        no: refuse
      │ 3
      ├── yes ──► accept
      └── no ───► refuse, unless a cited passage holds the figure
```

Arrows: 1 the cited results and what they cover; 2 a result that fits; 3 the verdict; 4 the strict rule of
the text lane.

| Checked | Rule |
|---|---|
| Citations | At least one; every ID exists; a filing ID typed into the text belongs to a result |
| Where a figure comes from | It must match a source cited **in the same sentence**. Citations directly after the full stop count |
| Numbers from tools | May be rounded, but correctly and at two or more significant digits |
| What a figure is about | The company, fiscal period and metric named in the sentence must be the result's own |
| Direction | "Fell 6.4%" is refused if the calculated change is a rise. A plain ratio may not be called growth |
| Numbers from passages | Same digits, and a stated scale. The scale may also stand above the passage in its section, as in the [text lane](answering.md#4-checking-stagescheckpy) |
| Dates | The as-of date and a period's end may be written out |
| Complete | A reply cut off at the length limit fails |

### Company, period and metric (`subjects.py`)

Without this rule, "Microsoft's revenue was $416.2 billion [r2]" could pass, although `r2` is Apple's.

- **A name right beside the figure must match exactly:** "Apple's revenue was $416.2 billion", "$416.2
  billion in fiscal 2025".
- **A name elsewhere in the sentence** must be one that the result is about.
- **A name that is there for comparison** asks for nothing: "more than Microsoft", "compared with fiscal
  2024", "since 2023".
- **What the sentence does not name is not compared.** "It grew by 114.2% [r3]" says nothing about the
  company, so nothing can contradict it.
- **A calculation is compared through the looked-up figures behind it.** "From $60.92 billion in fiscal
  2024 to $130.50 billion in fiscal 2025" is checked at both ends.
- **Net sales, sales and revenue** count as the same only where the company's filing uses one line.
  "Profit" and "earned" are understood as looser names.
- **A running total must be called one.** The $53.9 billion of the first six months may be quoted as "the first
  six months", "the first half" or "year to date", never as "the second quarter" and never without a word on
  the period. Beside a fourth quarter, the total of the year is accepted when "full year" stands at the figure.

The reason that goes back to the LLM names both sides, for example "is r1, which is Microsoft, not Apple:
correct what the sentence says".

### Rounding, by example

| Written | Exact value | Result |
|---|---|---|
| "$130.5 billion" | 130,497,000,000 | Pass |
| "$1 trillion" | 619 billion | Fail: one digit only |
| "$5 billion" | 5,000,000,000 | Pass: one digit is enough if it is exact |
| "0.7%" | 0.72% | Pass: a percentage may be written to a tenth of a point |
| "6%" | 6.43% | Fail: write 6.4% |
| "0.7 points" | a difference of 0.007 between two ratios | Pass: read as percentage points |
| "7" | 7.46 per share | Fail: a bare whole number never matches a ratio or a per-share value |

**Direction** is checked only where code can be sure: the result is a change that `calculate` worked out
for one metric of one company, a change of margin between two years included, and a listed word or a minus
sign stands directly beside the figure.

### What a citation covers

A figure must match a source in the **same** sentence. Before, it passed if it matched any result. "Apple's
revenue was $391.0 billion [r2]" could then hold the value of `r1`, another year, and the reader would open
the wrong filing.

| Cited | Covers | Why |
|---|---|---|
| A calculation, `r3` | Also its inputs `r1` and `r2`, and theirs | Our code made it from them, and records them |
| All inputs of a calculation | Also the calculation | Nothing else goes into it |
| One input only | Not the calculation | It could belong to another one |
| One calculation | Never another calculation, even with a shared input | They may be about different things |
| Inputs of a change calculated backwards in time | Not the change | Only its own note tells that its rise is a fall |

A sentence without any citation may use the one of the sentence before or after it, on the same line, if the
later of the two brings in no new name. "The 2 years" or "the 2 companies" is not a claimed figure if that
many were looked up or the question says so.

### Questions to the user

`check_clarifying_question` allows only years and period labels. A figure repeated from the user's question
would look confirmed by us. If the LLM's question holds anything else, it is replaced at once by a fixed
one: "I need one more detail to answer this. Which company, which figure and which fiscal period do you
mean?" There is no retry, and it does not count as a failed check.

### After a failure

After the first failed final check, the LLM is shown its own answer again and, for each figure, what to do:
which citation to add, how to write it ("write 6.4%, not 6%"), or what the sentence says wrongly. After the
second, the lane abstains with `check_failed: …`.

**How strict is it?** The test tables (`test_agent_check_table.py`) hold 204 correct sentences, which must
pass, and 176 wrong ones, which must fail. One thing is refused on purpose although a person might
accept it: money rounded to one digit, "$6 billion" for 6.03 billion.

### The first run with a real LLM

On 24 December 2026 the lane was tried with Gemini as its LLM. These were trials, not results rows.

| Trial | "How fast did NVIDIA's revenue grow in fiscal 2025?" |
|---|---|
| First | Gemini looked up two years (`r1`, `r2`), had our code calculate the change (`r3`) and wrote a correct answer that cited only `r3`. Our check refused it twice, because the two revenues are `r1` and `r2`. The lane abstained |
| The correction | A cited calculation now covers its inputs (table above) |
| Second | "NVIDIA's revenue grew by 114.2% in fiscal 2025, from $60.92 billion in fiscal 2024 to $130.50 billion in fiscal 2025", with citations. Three steps, 4.7 seconds. **Answered** |

**The lesson.** A check that is tuned on prepared replies fits the replies its author imagined. This one was
too strict for a real model on the first try.

**What the trials do not show.** Both ran before the rule about company, period and metric and before prompt
version 6. No real model has met those two. The lane needs a real evaluation row before anyone relies on it.

### Still not caught

- two figures swapped in a list with "respectively": "Apple's and Microsoft's revenue were $281.7 billion
  and $416.2 billion, respectively";
- a company outside our ten, because the check knows only our names;
- a company or year that stands only in a heading or in the sentence before;
- a metric that we do not hold;
- a wrong name beside a figure that also stands in a passage cited in the sentence, because the passage
  supports the figure;
- a question that names both net sales and revenue: either may be looked up;
- direction words that are not beside the figure, or not on the list, and the sign of a plain result;
- small number words without a unit, "doubled", "a third of", and a count that looks like a year;
- text that another program's LLM writes from our tools over MCP: our check never sees it
  ([API and MCP](api_and_mcp.md#2-the-mcp-server)).

## 6. What the LLM sees

Every number result is always shown, together with a readable form ("$130.50 billion"), so that the LLM has
nothing to convert. Passage texts are limited to twice the token budget (a token is a piece of a word),
newest search first. The others keep a one-line entry and can still be cited. Filing text stands between
marks that it cannot close itself.

The prompt has nine rules. The last, new in version 6, says: "Give each figure the company, period and
metric of its own result, in the same sentence."

## 7. How it ends

| End | Status and reason |
|---|---|
| Check passed | `answered`; notes of the numbers behind it are added. `numbers` holds every result a figure rests on |
| Two failed checks | `abstained`, `check_failed: …` |
| No steps left | `abstained`, `step_budget`, with a list of what was found |
| The LLM asks the user | `clarify`, `agent_question`; in the LLM's words or the fixed ones |
| The LLM is down | The question goes to the text lane, `agent_unavailable`; an error in strict mode |

The trace records for each step: the action, its arguments, the results, the error, the time, the prompt
version and the tokens. A `finish` that cites a number also lists the metrics that the question names and
no tool looked up (`metrics_not_looked_up`). That is a note for the reader, not a refusal.

## 8. Tests that pin this

| File | Pins |
|---|---|
| `test_agent_actions.py` | The format of a reply |
| `test_agent_tools.py` | Tools and arithmetic |
| `test_agent_loop.py` | Steps, endings, the replayed answers of the first trial |
| `test_agent_check_table.py` | The two tables of right and wrong sentences |
| `test_agent_segments.py`, `test_agent_net_sales.py` | Product questions; net sales is not revenue |
| Gate R1, the script for this build step | The rules against a lying, looping or silent LLM |

All use a stand-in LLM that returns prepared replies.

## 9. Known limits

- One question answered by a real LLM, no results row.
- Growth of a product cannot be worked out, only repeated from a filing.
- Fiscal 2024 and 2025 only, so growth over more years cannot be calculated.
- The check reads patterns of words. An unusual sentence can be refused wrongly or pass wrongly; the known
  gaps are listed above.
