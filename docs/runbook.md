# Runbook

How to set the system up, run it, and repair it. Everything runs on one laptop (developed on an Apple
M2 with 8 GB of memory). Run every command from the repository root, `US_rag/`.

**The shortest path to an answer,** once the data is loaded:

```bash
make up          # start the database
make serve       # start the API; leave this terminal open
```

```bash
curl -s http://127.0.0.1:8000/query -H 'Content-Type: application/json' \
  -d '{"question": "What was Apple'\''s total net sales for fiscal year 2025?", "as_of": "2026-03-01"}'
```

The answer contains `$416,161 million` and its filing.

**Contents:** 1 Setup · 2 Settings · 3 Loading data · 4 Asking questions · 5 Chunk sets ·
6 Evaluation · 7 Graph extraction · 8 Before this leaves the laptop · 9 One model at a time ·
10 All make targets · 11 When something is wrong · 12 Working on a change

---

## 1. Setup

You need Docker Desktop (running) and `uv` (it installs Python 3.12). Optional keys:
`GEMINI_API_KEY`, `TIINGO_API_KEY`.

```bash
cp .env.example .env              # then set SEC_EDGAR_USER_AGENT with your contact address
cp .env.dev.example .env.dev      # settings of this machine; the defaults work
make up                           # PostgreSQL with pgvector on 127.0.0.1:5433
make sync                         # Python packages, including the model libraries (about 2 GB)
make migrate                      # create the tables
make seed                         # companies, tickers, names, fiscal periods
```

Use `make sync`, not a plain `uv sync`: the plain one removes the model libraries again. Run it before the
first `make gate`: the gates use the installed packages and do not install any.

## 2. Settings

Settings say where things are on this machine. They are read from three places, and the first that
has a value wins: the real environment, then `.env.dev`, then `.env`. A blank value means "not set".
Neither file is ever committed. `.env.dev.example` explains every name.

| You want | Set |
|---|---|
| The embedder (turns text into vectors) in this process | Nothing; this is the default |
| A reranker (re-orders search results) in this process | `RERANK_PROVIDER=in_process` |
| Both of them faster on this Mac | `US_RAG_EMBED_DEVICE=mps`, `RERANK_DEVICE=mps` |
| An LLM (large language model) on your own server | `LLM_PROVIDER=openai_compatible`, `LLM_URL=http://localhost:8003`, `LLM_MODEL=<name on the server>` |
| Gemini as the LLM (**sends filing text to Google**) | `LLM_PROVIDER=gemini`, `GEMINI_API_KEY` |
| The agent (an LLM that plans several steps) | `AGENT_ENABLED=true`, an LLM, and a configuration with the agent on |
| Another default configuration | `RAG_CONFIGURATION=keyword_any_words` |
| Costs in the evaluation report | `LLM_PRICE_PROMPT_PER_MILLION`, `LLM_PRICE_COMPLETION_PER_MILLION` (USD; blank means not known) |

- **Write a server's address without `/v1`** at the end.
- **A URL is enough:** it selects the HTTP provider. If the matching `*_PROVIDER` says something else,
  the program stops at the start and names the conflict. An older `.env.dev` may still contain such
  lines, for example `LLM_PROVIDER=none`; remove them.
- **`mps` is the Mac's graphics chip.** On this machine it gives the same vectors (cosine 1.0) and
  the same rankings as `cpu`. Reranking 20 passages of about 800 tokens took about 9 seconds instead
  of 90 (commits `37875b6`, `03a28eb`). It shares the 8 GB of memory with the display; if a job runs
  out of memory, go back to `cpu` and start it again.

**Suggested ports:** API 8000, embedder 8001, reranker 8002, LLM 8003. If the models run on a GPU
server, an SSH tunnel makes its ports appear on this laptop:

```bash
ssh -N -L 8001:localhost:8001 -L 8002:localhost:8002 -L 8003:localhost:8003 <user>@<gpu-server>
```

**Our own model server** offers the embedder and the reranker together on one port. Then
`EMBED_URL` and `RERANK_URL` are the same address, `http://localhost:8001`, and port 8002 is not needed.

```bash
make serve-models                              # on 127.0.0.1:8001; both models
make serve-models PORT=8002 MODELS=reranker    # or embedder
```

It loads the models before it listens, and it has no login: reach it through the tunnel only. Section 5 has
the commands for a machine with a graphics processor (GPU).

None of this has been tried with real models on another machine yet.

## 3. Loading data

The order matters, because each step uses the one before.

```bash
uv run --no-sync python -m us_rag.ingest.backfill            # filings from the SEC → blobs/
uv run --no-sync python -m us_rag.ingest.facts_load          # tagged numbers → facts, fiscal periods
uv run --no-sync python -m us_rag.ingest.narrative --embed   # text → chunks → vectors (slow)
make gate PHASE=4                                            # also loads the metric registry
```

Every step can be repeated: finished work is skipped. Add `--tickers AAPL MSFT` to load less.

Two more steps are prepared but have not been completed: figures from press releases
(`us_rag.ingest.headline extract`, then a human check, then `normalize` and `insert`), and share
prices (`us_rag.ingest.prices`, needs the Tiingo key).

**After changing `fixtures/metric_mappings.yaml`**, run `make gate PHASE=4` again to load it.

## 4. Asking questions

### The API

`make serve` starts it on `127.0.0.1:8000`; the documentation page is at `/docs`.

| Request | Gives |
|---|---|
| `POST /query` with `question`, `as_of`, and if you like `configuration`, `include_trace` | The answer |
| `GET /health` | Is the database there, and each model that is configured? |

`as_of` is required. Every outcome, also a refusal, is HTTP 200; read `status` and `reason`.

### From Python

```python
from datetime import date
from us_rag.db import connect_ro
from us_rag.query.ask import ask

with connect_ro() as conn:
    result = ask(conn, "What risks did Apple disclose about its supply chain?",
                 as_of=date(2026, 3, 1), configuration="today")
print(result.status, result.reason)
print(result.text)
print(result.trace.trace_id)          # find this ID in traces/<today>.jsonl
```

### In a container

```bash
docker compose --profile api up -d --build --wait
curl -s http://127.0.0.1:8000/health
```

- The container does not read `.env.dev`. Give it addresses in the shell or in `.env`:
  `DOCKER_EMBED_URL`, `DOCKER_RERANK_URL`, `DOCKER_LLM_URL`, `DOCKER_LLM_MODEL`,
  `DOCKER_LLM_API_KEY`. Inside a container this laptop is called `host.docker.internal`, not
  `localhost`.
- `RAG_CONFIGURATION`, `AGENT_ENABLED`, `AGENT_MAX_STEPS`, `CONTEXT_TOKEN_BUDGET` and the time limits are
  handed to the container in the same way. So are `EMBED_MODEL`,
  `US_RAG_EMBED_MAXLEN`, `RERANK_MODEL` and `LLM_MAX_OUTPUT_TOKENS`. The first two must be those that the
  chunk set was built with.
- `API_PUBLISHED_PORT` changes the port on the laptop.
- **Number questions work. Text questions return 503 `not_ready`** until a chunk set has been built
  through the HTTP embedder (section 5), because stored vectors may only be compared with vectors from
  the same source.
- `make down` stops the database and the API.

### For another LLM application (MCP)

MCP (Model Context Protocol) is a standard way to offer tools to an LLM application. The server
speaks over standard input and output, so the application starts it itself:

```json
{"mcpServers": {"us-filings": {"command": "make", "args": ["-s", "-C", "/path/to/US_rag", "mcp"]}}}
```

It offers five tools: one figure, a series, a comparison, a text search and a calculation. Each one
needs `as_of`. Net sales, sales and revenue are three different metrics there. Each call leaves a trace, like a question to the API.

## 5. Chunk sets

A chunk set is all filings cut into pieces in one particular way. `standard` is complete, with its token
counts.

```bash
make index SET=small                        # 400 tokens per chunk
make index SET=parent_child                 # 200 tokens, inside parents of 1,000
make index SET=standard SPARSE=1            # add learned word weights to the existing set
make index SET=small TICKERS=AAPL,MSFT      # only some companies; the set stays unfinished
make token-counts                           # exact token counts for `standard`; no model needed
```

Vectors belong to the embedder that made them. To use an embedder on a server, build the set for it.
The text is copied, only the vectors are new:

```bash
EMBED_PROVIDER=http EMBED_URL=http://localhost:8001 make index SET=standard
```

- **You can stop it at any moment** (Ctrl-C) and run the same command again. At most 16 chunks are
  computed twice.
- **It takes hours on `cpu`.** It prints the speed and the time left. Set `US_RAG_EMBED_DEVICE=mps`.
- A set can be searched only when it is `complete`: all filings in, all vectors computed.
- Word weights (`SPARSE=1`) come from the embedder in this process or from our own model server. Another
  server program may not send them; the command asks first and stops before the long build. On the 8 GB Mac
  this ran at about 0.37 chunks per second (about five hours for `standard`) and was stopped twice for low
  memory. Repeat the command to continue; add `TICKERS=MSFT` to do one company at a time.
- **A new embedder starts new sets.** After moving to an embedder on a server, build each set again for it,
  and measure `today` again first: rows from two embedders differ in more than one thing.

### With a GPU machine

This builds `standard` with word weights, using the embedder on another machine. The tunnel and
`make models-check` were tried with the real server on 28 December 2026. **The build has not been run with it yet.**

**On the GPU machine,** everything is in one page: [The GPU machine, step by step](GPU/README.md)
([PDF](GPU/gpu_server_setup.pdf)). It starts the embedder, the reranker and Gemma, checks them, and ends with
a report.

**On the laptop,** in one terminal the tunnel (8001 is the embedder and the reranker, 8003 is Gemma):

```bash
ssh -N -L 8001:localhost:8001 -L 8003:localhost:8003 <user>@<gpu-server>
```

The word `localhost` after the first number means the server's own localhost: the models listen only there. If
the server is reached through another machine, or a port is busy, see the
[last table of the GPU page](GPU/README.md#13-when-something-is-wrong).

In `.env.dev`, the addresses and the name under which the GPU machine serves Gemma:

```text
EMBED_URL=http://localhost:8001
RERANK_URL=http://localhost:8001
LLM_URL=http://localhost:8003
LLM_MODEL=<the short name from the report>
```

Then the check and the build:

```bash
make models-check
make index SET=standard SPARSE=1
```

`make models-check` runs the same checks as on the GPU machine, now through the tunnel, with the clients the
system itself uses: the embedder gives vectors and word weights and refuses a text that is too long, the
reranker ranks and reads our longest chunk, the LLM writes, returns JSON and takes a prompt as long as the
agent's. If it passes there and fails here, the fault is in the tunnel or in `.env.dev`.

- **`US_RAG_EMBED_MAXLEN` must be the same on both machines** (2048 by default). It is part of the embedder's
  identity, and the server refuses longer texts.
- The embedder is now a new one (`http` instead of `in-process`), so this makes a **new** `standard` set. The old one
  stays. `EMBED_URL` in `.env.dev` selects the new one.

### The state of the sets

```bash
docker exec us_rag_db psql -U usrag -d usrag \
  -c "select name, status, has_sparse, chunk_count from chunk_sets"
```

## 6. Evaluation

A configuration is a named choice of versions (`configurations.yaml`). One run adds one row per
configuration. How to read the result: [Testing and evaluation](lld/testing_and_evaluation.md#10-results-and-the-report-resultspy).

```bash
make eval SET=golden_text                                 # the baseline, search only
make eval SET=golden_text CONFIG="today with_rerank"      # two configurations
make eval SET=multi_step CONFIG=with_agent MODE=full MAX_CALLS=100  # whole answers, with an LLM
make eval SET=golden_text LIMIT=3                         # a trial; adds no row
make eval SET=golden_text CONFIG=today RESUME=<run id>    # continue a stopped run; old IDs work too
make check-quotes SET=golden_text                         # are all expected quotes in the filings?
make eval-report                                          # show the results table again
```

- Question sets: `golden_text`, `golden_numbers`, `multi_step`, `relationships` (4 questions for `with_graph`),
  `generated` (does not exist yet; how to make it is below).
- `MODE=search_only` (the default) scores search without a written answer. `MODE=full` asks for
  answers.
- **A full run may call Gemini without you asking for it.** `LLM_PROVIDER` in `.env.dev` decides which LLM
  writes answers. If it names one, `MODE=full` uses it for every configuration that writes, `today` included.
  That sends filing text out and uses up the quota. To prevent it, put `LLM_PROVIDER=none` in front of the
  command (and `LLM_URL` must then be blank), use `CONFIG=passages_only`, or set `MAX_CALLS`.
- Run evaluations in the foreground, and only one job with a real model at a time.
- The command first prints the most LLM calls it can make. `MAX_CALLS` stops it cleanly.
- Something missing gives a row "not run" with the reason. A model that disappears in the middle
  stops the run and prints the `RESUME` value.
- Run the parent first or in the same command, or the row has nothing to be compared with.

### Grade a run

A Claude Code agent grades the written answers
([why](adr/ADR-0031-claude-code-as-judge-and-question-writer.md)). No command here calls a model: a program writes tasks to
files, agents reply in files, the program checks the replies. You need a finished `full` run and a Claude Code session in
this repository.

**First test the judge** ([below](#test-the-judge-with-planted-mistakes)), once for each grading model and each version of its
instructions. Without a passed test the scores of the run are shown as those of an untested judge.

**Then grade the run:**

```bash
make judge-tasks RUN=<run id>        # 1. blind tasks: they do not say which version wrote an answer
                                     # 2. agents grade them (below)
make judge-take HANDOVER=<id> JUDGE=claude-code:<model id>    # 3. check and save the replies
make judge RUN=<run id>              # 4. add the grades to the run's row
make eval-report                     # 5. show the table
```

**How to let agents grade.** `make judge-tasks` prints two or more files. Each one is a whole brief. In the Claude Code
session, ask for **one fresh subagent for each file** and give it only this sentence:

> Read `<path of part_1.md>` to its last line and do exactly what it says. Open no other file.

- Do not tell the subagent which run or configuration it is grading. The tasks are blind so that it cannot favour a
  version.
- Do not give two parts to one agent. Repeated tasks lie in different parts, to test whether the grader agrees with
  itself.
- `JUDGE` is `claude-code:` and the ID of the model that graded, for example `claude-code:claude-opus-5-6`. Ask the
  session which model its subagents used. Code cannot check this, and it is stored with every grade. Use the same model
  for the test of the judge and for the runs.

**What `make judge-take` tells you.** How many grades it took in, how often the grader agreed with itself on the
repeated tasks, and each reply that is missing or unusable, with its file. In that case let an agent write the missing
lines into the same replies file, and run the command again. It adds only what is new. `make judge RUN=…` works only when no grade
is missing.

`DRY_RUN=1` only counts. `REPEAT=0.2` repeats one task in five (one in ten by default). `JUDGE=gemini` on `make judge`
is the older second way: it sends the answers to Google and is not the plan.

### Write a question set

Agents write the questions in the same way. The passages are sampled once and kept in
`evaluation_results/runs/generate_seed1_per20/`. If that folder is there, only the last step needs the database.

```bash
make questions DRY_RUN=1             # how many tasks
make questions                       # 1. one task for each passage; prints the files and the next command
                                     # 2. one fresh subagent for each file, with the sentence above
make questions-take HANDOVER=<id> WRITER=claude-code:<model id>    # 3. check and save the questions
make questions FREEZE=1              # 4. filter and save golden/generated_v1.yaml; needs `make up`
make check-quotes SET=generated      # 5. every quote again, against the stored text
```

- Step 3 names each unusable reply, and shows how many questions the filters refuse so far. The most important filter: the
  quote must stand word for word in the passage. Refused questions are kept with their reason.
- `make questions` again writes tasks only for passages that have no question yet.
- The frozen set is a draft. Put it through the three checks, below. Its writer is stored in the file, so `WRITER` is not needed.
- A frozen file is never overwritten.
- `make questions-split SET=generated` splits the set into a tuning half and a final half, once and before its first score
  ([ADR-0033](adr/ADR-0033-tuning-and-final-half.md)). Then `make eval SET=generated_tuning` scores one half.
- `make questions LLM=1 MAX_CALLS=30` asks the working LLM instead. This is not the plan.

### Check the answer keys of a set

A set is confirmed after three checks: by code, by a second agent, and by the owner on a random sample
([why](adr/ADR-0032-three-checks-no-manual-verification.md)). The steps for `golden_text`; for another set write its name. They need `make up`.

```bash
make keys-states                                   # how far each set has got
make keys-source SET=golden_text                   # check 1, by code
make keys-tasks SET=golden_text                    # check 2: writes the tasks; prints the files and the next command
                                                   # agents check them: one fresh subagent for each file, as for grading
make keys-take HANDOVER=<id> CHECKER=claude-code:<model id> WRITER=claude-code:unknown
make spot-sheet SET=golden_text                    # check 3: writes the sheet and its PDF
make spot-result SET=golden_text RIGHT=25          # what the owner found: all 25 right
```

1. **Check 1** lists each key that does not agree with the source. Repair the key in its file in `golden/`, or drop it, and
   run the command again. The set stays a draft until none is left.
2. **Check 2.** Use a new agent that has not written the keys. `CHECKER` and `WRITER` must differ. Who wrote the
   hand-made sets was not recorded, so write `WRITER=claude-code:unknown` for them.
   If the agent disagrees or cannot tell, the command names the key and the reason. Repair it and start again at check 1. Only
   keys that have changed are asked again.
3. **Check 3.** The owner reads the PDF in `evaluation_results/spot_checks/`, in 10 to 15 minutes, and says for example
   "24 right, F12 is wrong". Then: `make spot-result SET=golden_text RIGHT=24 WRONG=F12 NOTE="wrong year"`. A wrong key
   sends the set back: repair it, look for the same mistake in the other keys, and start again at check 1. The next sheet
   holds a new sample.
4. Commit `golden/set_states.yaml`. Then `make eval-report` shows the scores of this set without "provisional".

`DRY_RUN=1` on `keys-source`, `keys-tasks`, `spot-sheet` and `spot-result` writes nothing. Exit code 1 means that a key failed, 3 that
replies are missing.

> **Good practice.** *A failed sample condemns the set, not only the key.* If one of 25 random keys is wrong, others that nobody read are
> probably wrong too. Whoever repairs only the key that was found and calls the set good has used the sample as a list of errors.
>
> In an interview: "One wrong key in the sample sends the whole set back, and the next sample is a new one."

### Check figures that a gate waits for

The same way of working for figures that a person used to check. `KIND` is one of three:

| `KIND` | Holds | Used by |
|---|---|---|
| `releases` | Figures that Gemini copied out of press releases | `python -m us_rag.ingest.headline insert`, and gate 2 |
| `facts` | 20 stored facts, two for each company | Gate 2 |
| `restatement` | The restated revenue of Johnson & Johnson | Gate 2, and a flow of the website |

```bash
make records-tasks KIND=facts                      # code checks first, then writes the tasks
make records-take HANDOVER=<id> CHECKER=claude-code:<model id>
make gate PHASE=2
```

`releases` needs no database. The verdicts go to `golden/record_checks.yaml`; commit it. A figure that code refuses gets no
task: correct it in the staged file or remove it.

### Test the judge with planted mistakes

Code puts known mistakes into good answers, and the judge has to find them.

```bash
make judge-test SET=golden_text                    # 1. good answers from the answer keys; needs `make up`
                                                   # 2. agents grade them, exactly as for a run
make judge-test-take HANDOVER=<id> JUDGE=claude-code:<model id>    # 3. caught, by kind, and good answers failed
```

- **Do not tell the agents that it is a test.** The files look like normal grading. An agent that knows looks harder than it
  would on real answers.
- With a finished run, use its answers: `make judge-test RUN=<run id>`. They are closer to real work.
- `SEED=2` plants other mistakes. `DRY_RUN=1` only counts.
- The result goes to `evaluation_results/judge_tests.jsonl`; commit it. The limits for a pass are in
  [ADR-0032](adr/ADR-0032-three-checks-no-manual-verification.md#decision).
- If the judge fails, read the mistakes it missed; the command lists them. Improve the rubric (`prompts/judge.txt`) or use another model,
  then test again. New instructions need a new version number, and old grades do not count for them.

## 7. Graph extraction

This fills the small map of suppliers, customers and competitors. It needs an LLM.

```bash
make graph-extract TICKERS=CAT,DE LIST=1          # which passages would be read; no calls
make graph-extract TICKERS=CAT,DE MAX_CALLS=20    # read them
make graph-extract TICKERS=CAT CHUNKS=<numbers from the list> MAX_CALLS=5   # only these passages
```

`MAX_CALLS` is required. Passages already read are skipped, according to
`traces/graph_extraction.jsonl`, which also lists each rejected link with its reason. Then ask with
the configuration `with_graph`.

**After changing the list of company names** (`SAME_COMPANY` in `graph/names.py`), bring the stored links in line.
No model is needed:

```bash
uv run --no-sync python -m us_rag.graph.renormalize            # only shows what would change
uv run --no-sync python -m us_rag.graph.renormalize --apply    # changes it
```

There is no undo. Save the two tables first:

```bash
docker exec us_rag_db pg_dump -U usrag -d usrag -t graph_nodes -t graph_links > backups/graph.sql
```

## 8. Before this leaves the laptop

The passwords in this repository are **local defaults, not secrets**. The read-only login
`usrag_ro` / `usrag_ro` is written in `003_metrics.sql`, `db.py` and `docker-compose.yml`, and the
owner's login in `docker-compose.yml` and `db.py`. That is acceptable only because the database is
published on `127.0.0.1`: other machines in the network cannot reach it. To check:

```bash
docker port us_rag_db            # must show 127.0.0.1:5433
```

If it shows `0.0.0.0`, the container was made with an old rule. `make down` and `make up` create it again;
the data is kept.

Before running it anywhere else:

1. Set real passwords with `ALTER ROLE usrag_ro PASSWORD '…'` and the same for `usrag`. Editing the
   migration does nothing once the role exists.
2. Remove the default addresses from `db.py`, so that a missing setting stops the program.
3. Take the passwords in `docker-compose.yml` from secrets.
4. Put a login in front of the API. It has none, and must stay on `127.0.0.1` until then.

| Local default | Value | Used for |
|---|---|---|
| `DATABASE_URL` | `postgresql://usrag:usrag@localhost:5433/usrag` | Loading data |
| `DATABASE_URL_RO` | `postgresql://usrag_ro:usrag_ro@localhost:5433/usrag` | Answering; cannot write |

## 9. One model at a time

With 8 GB of memory, two processes that each load a model make both crawl. So a process takes a lock
(`backups/.model.lock`) before it loads a real model, and keeps it **until it ends**.

What this means in practice:

- An indexing job must end, or be stopped, before an evaluation can start.
- `make serve` holds the lock from its first text question until you stop it.
- A second process waits, and gives up after 30 minutes with a clear message. Indexing and
  evaluation say on the screen that they may be waiting; the API does not.

`MODEL_LOCK_WAIT_SECONDS` changes the waiting time. `MODEL_LOCK=off` switches the lock off; do this
only on a machine with enough memory. Models on a server do not need it.

## 10. All make targets

| Target | Does |
|---|---|
| `up`, `down` | Start and stop the database; `down` also stops the API container |
| `sync` | Install the Python packages |
| `migrate`, `seed` | Create tables; load companies and periods |
| `test`, `test-unit`, `test-integration` | All tests; without a database; with one |
| `lint`, `check` | Code style; code style and unit tests |
| `gate PHASE=N`, `gates` | One gate (a script that proves a step still works), `PHASE=r1` included; all of 0 to 5 and then R1, stopping at the first red one |
| `gate-r1` | The gate of R1, the step that rebuilt the answering side |
| `verify-live` | One live call: compare our company list with the SEC's |
| `index`, `token-counts` | Build a chunk set; count its tokens (section 5) |
| `serve-models` | Start our own model server: embedder and reranker over HTTP (section 2) |
| `models-check` | Check that the model servers in the settings do what our clients need; `REPORT=file.md` also writes the results (section 5, "With a GPU machine") |
| `eval`, `check-quotes`, `eval-report` | Evaluation (section 6) |
| `judge`, `judge-tasks`, `judge-take`, `questions`, `questions-take`, `questions-split` | Grading, and writing questions, with Claude Code agents (section 6) |
| `keys-states`, `keys-source`, `keys-tasks`, `keys-take`, `spot-sheet`, `spot-result` | The three checks of the answer keys (section 6) |
| `records-tasks`, `records-take` | Checking figures that a gate waits for (section 6) |
| `judge-test`, `judge-test-take` | Testing the judge with planted mistakes (section 6) |
| `graph-extract` | Fill the graph (section 7) |
| `serve`, `mcp` | Start the API; start the MCP server |
| `docs-pdf` | Build every PDF from its Markdown page (list below). Downloads its own tools the first time |
| `readme-pictures` | Draw the pictures of the front page (`docs/readme/`) from the data in `frontend/src/data/`. Run it after `site-data` or `site-results`; a test fails if a figure on the page no longer agrees |

The targets from `index` down, and the gates, use the installed packages as they are and never
change them. After pulling new code, run `make sync` once.

**`make docs-pdf`** builds the documents for people. Run it after changing one of these pages, and never edit a PDF:

| Source | PDF |
|---|---|
| `docs/hld.md` | `docs/hld.pdf` |
| `docs/lld/`, all pages | `docs/lld.pdf` |
| `docs/adr/`, the index and every record | `docs/adr.pdf` |
| `docs/status.md` | `docs/status.pdf` |
| `docs/runbook.md` | `docs/runbook.pdf` |
| `docs/GPU/README.md` | `docs/GPU/gpu_server_setup.pdf` |
| `docs/plans/EV1_evaluation_experiments.md` | The same name with `.pdf`, beside it |
| `docs/experiments.md` | `docs/experiments.pdf` |
| `frontend/docs/showcase_site_plan.md` | The same name with `.pdf`, beside it |
| `docs/learning/<name>.md`, each note | `docs/learning/<name>.pdf` |

It stops with an error if text is missing from a PDF, a link leads nowhere, something runs past the margin, or a
heading stands alone at the foot of a page. A new ADR or learning note is found by itself. A new LLD page has to be
added to the list in the `Makefile`. A block quote that opens with `**Good practice.**` becomes a green box in
every document. How to write the other boxes, the page breaks and the hidden answers of a learning note stands at the
top of `docs/tools/build_pdf.py`.

## 11. When something is wrong

| What you see | Cause | Do |
|---|---|---|
| `Cannot connect to the Docker daemon` | Docker Desktop is not running | Start it, then `make up` |
| Connected, but tables are missing | Another PostgreSQL answers on port 5432 | This project uses **5433**; check `DATABASE_URL` |
| 503 `model_unavailable` | A model server is down or the tunnel is closed | `GET /health` names it. Reopen the tunnel, or remove its URL and use `in_process`. Number questions keep working |
| Answers are only passages, reason `no_llm` | No LLM, or it failed | Look at `fallbacks` in the trace. Without an LLM this is normal |
| Reason `passages_only` | The configuration asks for passages | Normal; choose another configuration for written answers |
| Reason `groundedness_not_checked` | The LLM that checks claims could not run | The answer passed the code check only. Look at `fallbacks` |
| 503 `not_ready` | The chunk set does not exist for this embedder, or is unfinished | Run the `make index` command in the message |
| "another process has held a model in memory" | The lock (section 9) | Wait for the other job, or stop it |
| `check_failed: number` | The LLM wrote a number that its passage does not contain, or "million" that neither the passage nor the text above it in the same section states | Correct behaviour. The trace shows the draft and the reason |
| Growth question abstains, `needs_calculation` | The agent is off | Section 2, "The agent" |
| `clarify`: a company is not covered | The question names a company outside our ten | Correct behaviour. If the word is not a company, the question can be worded without it |
| A simple number question gets passages, or `not_a_company_total` | It holds a word that the numbers lane cannot account for; `routing.reason` in the trace quotes it | Ask without that word. If it is truly harmless, add it to `_HARMLESS` in `query/numbers.py`, with a test |
| `unresolved_period` | The company has no period that ends on that day, or the year is not loaded | Use one of the periods that the answer names |
| A quarter of cash flow says "calculated, not filed" | Companies file running totals; code subtracts one from the next | Correct behaviour; both filings are cited |
| A quarter of cash flow is declined | One of the two totals is missing on that date, or was restated in between | The message says which total is missing. Ask for a later date or the running total |
| `this server gives no sparse vectors` | `SPARSE=1` with a server that is not ours | Use `make serve-models` on that machine, or leave out `SPARSE=1` |
| Model server ends at once with `error: …` | It could not load a model | Read the message; `MODELS=embedder` needs less memory than both |
| `SettingsError` at the start | A setting has an impossible value; the message names it | Correct `.env.dev` |
| Embedding or reranking runs out of memory | `mps` shares memory with the display | Use `cpu`, or a smaller `US_RAG_EMBED_BATCH`, `RERANK_BATCH`; repeat the command |
| Reranker error about a pair that is too long | Question and chunk exceed 2,048 tokens together | On purpose: a silent cut would change the score without a word |
| Gemini: quota used up (HTTP 429) | Free daily limit; reached on 24 December 2026 after about 21 calls | Repeat the same command the next day; it continues |
| A long job stops without an error of ours | Too little memory: a background evaluation was stopped once for this reason on the 8 GB Mac | Close other programs, run it in the foreground, one model job at a time, and continue with `RESUME=<run id>` |
| Writing fails, or the database stops: no space | The disk was 98% full on 24 December 2026 (4.9 GB free) | Check with `df -h`. Free space before building another chunk set |
| `make gates` stops at gate 2 | Three checks wait for a second agent ([how](#check-figures-that-a-gate-waits-for)), one for the Tiingo key | Run later gates by themselves: `make gate PHASE=5` |
| Import errors for `torch` or `sentence_transformers` | A plain `uv sync` removed them | `make sync` |
| Gate 1 reports a fiscal date mismatch | A seed and the filing disagree | Check the filing and correct the seed. Never use a formula |

**Reading a trace.** Each question asked through `ask()` or the API is one line of JSON:

```bash
tail -n 1 traces/2026-12-24.jsonl | jq '{routing, fallbacks, checks, outcome}'
```

**Rebuilding from nothing.** `make down`, remove the Docker volume `db_data`, `make up`, then
sections 1 and 3. Files in `blobs/` are used again. A dump of the database from before R1 is in
`backups/usrag_pre_r1.dump` on this laptop only.

## 12. Working on a change

Changes reach `main` by pull request (ADR-0021; an ADR is a short record of one decision).

```bash
git switch main && git pull
git switch -c <step>/<topic>
make check && make test-integration && make gate-r1
git push -u origin <step>/<topic>         # then open the pull request
```

Run the gates your change touches (3, 4, 5) on the laptop, because GitHub cannot.
