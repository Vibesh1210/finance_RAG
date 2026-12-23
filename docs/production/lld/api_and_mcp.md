# LLD · API and MCP server

There are two ways into the system from outside. The **web API** takes a question and returns an answer.
The **MCP server** offers single tools to another LLM application, which then writes the answer itself.
(MCP, Model Context Protocol, is a standard for offering tools to an LLM, a large language model.) Both
only read. This low-level design (LLD) covers both.

Code: `backend/src/us_rag/serve/`: `api.py`, `mcp_server.py`, `common.py`.

```text
 browser, curl ──1──► API ──────► ask() ───────► answer + trace
 LLM application ─2─► MCP server ► agent/tools ► one result
                          both ──3──► database, as the read-only user
```

Arrows: 1 HTTP with JSON; 2 a tool call over standard input and output; 3 fixed queries; the login cannot
write.

## 1. The API

```python
create_app(settings=None, models=None, connect=connect_ro, writer=None) -> FastAPI
```

### POST /query

| Field | Rule |
|---|---|
| `question` | 1 to 2,000 characters, no control characters |
| `as_of` | Required, `YYYY-MM-DD`: use only what was public by the start of that day (UTC) |
| `configuration` | Optional; the default is `RAG_CONFIGURATION` |
| `include_trace` | Optional; adds the trace, without unchecked model text (below) |

An unknown field is an error, so a misspelt `as_of` cannot go unnoticed.

The reply: `status`, `route`, `text`, `citations`, `reason`, `trace_id`, `trace`. **A refusal is a
successful reply (HTTP 200)**, because the system did what it should. The words are explained in
[answering.md](answering.md#1-the-entry-function-askpy).

**The trace in a reply is not the trace on disk.** Whatever a model wrote and no check accepted is left
out: raw replies, drafts, the details of failed checks, rewritten queries, the model router's own words, and what the agent typed into a
search or a failed call. A fixed note stands in its place, so `agent_steps[].arguments` can be a text
instead of an object. Reason: a program that shows the trace could otherwise show an unchecked figure. The
file in `traces/` keeps everything.

Half a character (a lone "surrogate", which cannot be sent as text) is replaced by the sign � in the reply.

| HTTP | `error` | When |
|---|---|---|
| 400 | `bad_configuration` | Unknown configuration |
| 413 | `request_too_large` | More than 64 KiB |
| 422 | `invalid_request` | A missing or wrong field |
| 400, 404, … | `invalid_request` | A body that cannot be read, an unknown path; same shape, with that status |
| 500 | `internal_error` | Unexpected; the details are only in the server's log |
| 503 | `model_unavailable`, `database_unavailable` | Something needed is down |
| 503 | `not_ready` | The chunk set does not exist or is unfinished; the message has the command |

### GET /health

Shows whether the database answers, and each **configured** model with name, state and detail. A missing
model does not stop the API: exact numbers need none.

### Rules

- One read-only database connection per question.
- Error messages are cleaned of keys, addresses and file paths (`common.clean`).
- It listens on `127.0.0.1:8000` (`API_HOST`, `API_PORT`) and warns if told to listen elsewhere,
  because **it has no login**.
- A wrong default configuration stops the start.

### The container

The image (Python 3.12 slim, 247 MB) holds no model libraries. It runs as an ordinary user without
special rights. The models must be reached over HTTP. Docker's own check asks for `/openapi.json` every
30 seconds, so a model that is down does not make the container "unhealthy". Text questions need a chunk
set built through the same HTTP embedder; until then they return `not_ready`, and number questions
work.

## 2. The MCP server

```python
create_server(settings=None, models=None, connect=connect_ro, writer=None) -> MCPServer
```

| Tool | Arguments, besides `as_of` | Gives |
|---|---|---|
| `lookup_metric` | `company`, `metric`, `period` | One figure |
| `get_series` | `company`, `metric`, `last_n` (2 to 5) | One figure per year |
| `compare_metrics` | `companies`, `metric`, `period` | One figure per company |
| `search_filings` | `query`, `companies` | Passages with citations |
| `calculate` | `operation`, `inputs` | An exact result |

They are the same functions the agent uses ([agent_lane.md](agent_lane.md)), with two differences:

- **`as_of` is a required argument.** Inside our own agent the code sets it. Here the other application
  must, and it can choose any date.
- **`calculate` takes two look-ups, not two numbers.** The server fetches both figures itself. The caller
  has no place to type a number in.

**What we cannot guarantee here.** The other application writes the final text. Our number check does not
run on it. The server's instructions ask the application not to calculate and to treat passages as
material, but cannot force it.

Control characters in an argument are refused. `net_sales` and `sales` are metrics apart from `revenue`,
and the tool's description says so. The metrics are exactly those of the numbers lane; an unknown one is an
error that lists them. The server never sees the user's question, so it cannot notice that the other
application asked for the wrong metric. A failed look-up is returned as the tool's error message. Every call, also a failed one, leaves a trace
with the tool, its arguments and its results.

## 3. Tests that pin this

`test_api.py` (every code in the table, no secrets in errors), `test_mcp.py` (the five tools through a
real client), `test_end_to_end.py`, and gate R1.
