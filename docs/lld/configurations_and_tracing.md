# LLD · Configurations, settings, prompts and tracing

These four parts make an experiment repeatable. A **configuration** says which version of each stage
runs. **Settings** say where things are on this machine. **Prompts** are files with a version number. A
**trace** records what happened to one question. This low-level design (LLD) describes each.

| File | Holds |
|---|---|
| `configurations.yaml` (in the root folder) | The named configurations |
| `configurations.py` | Loading and checking them |
| `settings.py` | The settings |
| `prompts/` | Nine text files and `run_prompt()` |
| `trace.py` | `Trace`, `TraceWriter` |

```text
 configurations.yaml ─1─┐
 .env.dev, .env ──────2─┼─► ask() ─4─► trace ─5─► traces/<date>.jsonl
 prompts/*.txt ───────3─┘
```

Arrows: 1 versions of stages; 2 addresses, models, limits; 3 the wording; 4 every step with its inputs and
results; 5 one line of JSON per question.

## 1. Configurations

There are 17; 11 have a measured row in the results table. `today` is the baseline: it searches as before R1, the step that rebuilt the answering
side, and has every new option off. Each other one names its parent (`based_on`) and changes
**exactly one thing**. So a difference between two rows of the results table has one possible cause. A
test enforces it.

```yaml
with_rerank:
  based_on: today
  rerank: cross_encoder
```

| Stage | Versions |
|---|---|
| `router` | `rules`, `model` |
| `rewrite` | `off`, `multi_query`, `multi_query_checked`, `hyde`, `decompose` |
| `search.meaning` | on, off |
| `search.keyword` | `off`, `all_words`, `any_words`, `learned_sparse` |
| `rerank` | `off`, `cross_encoder` |
| `context` | `top_results`, `parent_expansion`, `dedup` |
| `generate` | `written`, `passages` |
| `check` | `standard`, `with_groundedness` |
| `chunk_set` | `standard`, `small`, `parent_child` |
| `agent`, `graph` | on, off |
| `limits` | `leg_k` 50 (chunks per search list), `search_top_k` 20 (after merging), `passages_k` 8 (given to the writer) |

What each version does is on the pages [Answering](answering.md) (router, generate, check),
[Retrieval](retrieval.md) (rewrite, search, rerank, context), [Agent lane](agent_lane.md) and
[Graph example](graph_example.md). The chunk sets are in [Data model](data_model.md#chunk_sets).

`get_configuration(name) -> Configuration` checks the whole file. Unknown names, loops and impossible
combinations stop the program with a `ConfigurationError` before any question is answered. Example:
`parent_expansion` without the chunk set `parent_child`.

| Configuration | Its one change |
|---|---|
| `meaning_only` | No keyword search |
| `keyword_any_words`, `keyword_learned_sparse` | Another keyword search |
| `with_rerank` | The reranker |
| `rerank_50` (parent: `with_rerank`) | 50 chunks for the reranker instead of 20 |
| `rerank_50_any_words` (parent: `rerank_50`) | Any-word search in front of it |
| `with_multi_query`, `with_hyde`, `with_decompose` | A rewrite of the question |
| `multi_query_checked` (parent `with_multi_query`) | Wordings with an invented year are thrown away |
| `small_chunks`, `child_chunks` | Another chunk set |
| `parent_child` (parent: `child_chunks`) | Small chunks replaced by their larger passages |
| `with_dedup` | Repeated chunks dropped |
| `passages_only` | No LLM (large language model) writes the answer |
| `with_groundedness` | The second check, by an LLM |
| `with_model_router`, `with_agent`, `with_graph` | An LLM as router; the agent; the graph |

All but one start from `today` and not from the row with the reranker, because the reranker is by far the
slowest step without a graphics processor, and every other row would have to wait for it.

**Adding a version:** write the function in its stage module, add its name there and in
`configurations.VERSIONS` (a test compares the two), and add a configuration that differs from its
parent only in this.

## 2. Settings

`load_settings() -> Settings` reads the real environment, then `.env.dev`, then `.env`; the first value
found counts, and a blank one means "not set". Impossible values raise a `SettingsError` that names the
setting. So does a contradiction, such as an LLM address together with `LLM_PROVIDER=none`.
`Settings.public_dict()` leaves out the keys. The names and their use are in the
[runbook](../runbook.md#2-settings) and in `.env.dev.example`.

**Setting or configuration?** If it changes *what is being compared*, it is a configuration. If it only
changes *where or how fast* something runs, it is a setting. Two settings lie between: `AGENT_ENABLED`
is a safety switch on top of the configuration, and `CONTEXT_TOKEN_BUDGET` depends on the LLM. Both are recorded with an evaluation run.

## 3. Prompts

Each prompt is a file with a version line, a system part and a prompt part. `$name` marks a gap to fill.

| Prompt | Used for |
|---|---|
| `generate` | Writing an answer |
| `rewrite_multi_query`, `rewrite_hyde` | Rewriting the question |
| `route` | The router version `model` |
| `check_groundedness` | The second check |
| `agent_step` | One step of the agent |
| `judge` | Grading: the rubric |
| `write_question` | Writing test questions: the rules |
| `judge_agent`, `write_question_agent`, `check_key_agent` | The briefs for Claude Code agents. Code copies the rubric or the rules, and the tasks, into them ([Testing and evaluation](testing_and_evaluation.md#7-the-judge-judgepy)). The last one is for checking answer keys |
| `extract_links` | Reading relationships for the graph |

`run_prompt(llm, trace, name, **values)` fills the gaps, sends the prompt and records the call, also a
failed one. A missing value is an error, so a half-filled prompt is never sent. Changed wording needs a new version number,
because the number is all the trace keeps.

## 4. The trace

The rule: **every wrong answer must be explainable from its trace alone.**

| Field | Holds |
|---|---|
| `question`, `as_of`, `trace_id`, `started_at`, `total_ms` | The question, its date, the ID that finds this line, when it began and how long it took |
| `configuration`, `models`, `chunk_set`, `code_version`, `trace_version` | What ran |
| `routing` | The router's lane (`first_route`) and the final one (`route`), confidence, reason, companies, time (`ms`); the product word (`segment`) and figures not found (`missing`) if any |
| `stages` | For each stage: version, attempt, time, input, output, error |
| `numbers` | For each value: `type`, the full `result`, and `query`: which fixed lookup gave it, with its arguments. Never empty; a kind of result it does not know is named `unknown` |
| `llm_calls` | Prompt name and version, model, tokens, time, the full reply, or the kind of error; `adjustments` if the request had to be changed and sent again |
| `checks` | Each attempt: passed or not, and why |
| `agent_steps` | Action, arguments, results, error, time, tokens |
| `fallbacks` | Each time less was done than the configuration asked, and each changed LLM request. The latter does not stop strict mode |
| `outcome` | What the user got |

- Chunks appear as numbers with their filing and section; the text is in the database.
- The SQL itself is not stored. It is fixed in the code; the name of the lookup and `code_version`
  are enough to run it again.
- Keys and passwords are never written.
- Two states exist only in a trace: `error`, and `searched` for a run that only searched.
- Costs are not stored, only tokens: prices change, traces do not.
- Exact numbers are stored as text, because a floating-point number would lose digits.

**Where.** `traces/<UTC date>.jsonl`; an evaluation run keeps its own `traces.jsonl`. The files stay on
this machine and are not in git. They contain questions and model replies and grow without limit; there
is no automatic clean-up. The older entry point `answer()` writes no trace.
Every call to the MCP server (tools for other LLM applications) writes one, with `routing.version` = `mcp`.
The copy that the API returns leaves out unchecked model text; see [API and MCP](api_and_mcp.md).

**Example: why was an answer wrong?** Look at `routing` (right lane?), then `stages`: is the right filing
in the search output? In the rerank output? In the context? Then `llm_calls` (what was written) and
`checks` (why it was refused). The first step where the right piece is missing is the cause.

## 5. How it fails

| What is wrong | What happens |
|---|---|
| `configurations.yaml` has an unknown name or an impossible combination | `ConfigurationError` at the start, or HTTP 400 `bad_configuration` if a caller asks for an unknown name |
| A setting has an impossible value | `SettingsError` at the start, naming the setting |
| A prompt has a gap without a value | An error before anything is sent |
| A question ends in an error | The trace is still written, with the error |

## 6. Tests that pin this

`test_configurations.py` (one change per configuration, impossible combinations), `test_settings.py`,
`test_trace_and_prompts.py`.

## 7. Known limits

- Traces grow without limit, and nobody deletes them automatically.
- One configuration changes one thing. No combination of several good versions has been defined or measured.
- The trace names the prompt's version, not its wording. If a file is changed without a new number, the old
  wording is only in git.
