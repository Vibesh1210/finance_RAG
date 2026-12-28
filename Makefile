.PHONY: up down sync migrate seed test test-unit test-integration lint check gate gates gate-r1 verify-live index serve-models models-check token-counts graph-extract eval check-quotes eval-report keys-states keys-source keys-tasks keys-take spot-sheet spot-result records-tasks records-take judge judge-tasks judge-take judge-test judge-test-take questions questions-take serve mcp site-data site-record site-results site-check

PHASE ?= 0
# PHASE=3 -> phase_03.py, PHASE=r1 -> r1.py
GATE = $(if $(filter r1 R1,$(PHASE)),r1,phase_$(shell printf '%02d' $(PHASE)))
CONFIG ?= today
MODE ?= search_only

up:
	docker compose up -d --wait

# With the profile, so that the API container stops too.
down:
	docker compose --profile api down

# Includes the `embed` group (torch, about 2 GB): a plain `uv sync` would remove it again.
sync:
	uv sync --group embed

# The R1 targets below use --no-sync: they run in the environment as it is and never change it,
# also while a long job is using it. After a pull, run `make sync` first.

migrate:
	uv run python -m us_rag.store.migrate

seed:
	uv run python -m us_rag.store.seed

test:
	uv run pytest -q

test-unit:
	uv run pytest -q -m "not integration"

test-integration:
	uv run pytest -q -m integration

lint:
	uv run ruff check backend/src backend/gates backend/scripts backend/tests

check: lint test-unit

gate:
	uv run --no-sync python backend/gates/$(GATE).py

# Gates 0 to 5, then R1; stops at the first one that fails.
gates:
	uv run --no-sync python backend/gates/run_all.py

# Stand-in models only. CI runs the part that needs no loaded data: r1.py --no-data
gate-r1:
	uv run --no-sync python backend/gates/r1.py

verify-live:
	uv run python backend/scripts/verify_live.py

# make index SET=small [SPARSE=1] [TICKERS=AAPL,MSFT]
# The set is built for the embedder that the settings select. For a model server:
# EMBED_PROVIDER=http EMBED_URL=http://localhost:8001 make index SET=standard
# With SPARSE=1 that server must be `make serve-models`; another one is refused at the start.
index:
	uv run --no-sync python -m us_rag.ingest.chunksets $(SET) $(if $(SPARSE),--sparse) $(if $(TICKERS),--tickers $(TICKERS))

# Our own model server, for the GPU machine: embedder (also sparse vectors) and reranker over HTTP
# on 127.0.0.1. Loads the real models before it listens.
# make serve-models [PORT=8001] [MODELS=both|embedder|reranker]
serve-models:
	uv run --no-sync python -m us_rag.models.serve_models $(if $(PORT),--port $(PORT)) $(if $(MODELS),--models $(MODELS))

# Do the model servers named in the settings do what our clients need? Loads no model, needs no
# database. On the GPU machine, which has no settings file, name the servers in front:
# EMBED_URL=http://127.0.0.1:8001 RERANK_URL=http://127.0.0.1:8001 make models-check [REPORT=file.md]
models-check:
	uv run --no-sync python -m us_rag.models.check_servers $(if $(REPORT),--report $(REPORT))

# Stores the exact token count of every `standard` chunk. Loads the tokenizer, not the model.
token-counts:
	uv run --no-sync python -m us_rag.ingest.chunksets standard --token-counts

# Finds supplier, customer and competitor links in filings with the working LLM, so the number of
# calls must be given. LIST=1 only shows the passages it would read.
# make graph-extract TICKERS=CAT,DE MAX_CALLS=20 | LIST=1  [CHUNKS=5524,899: only these passages]
comma := ,
graph-extract:
	$(if $(TICKERS),,$(error TICKERS is required, for example TICKERS=CAT,DE))
	$(if $(MAX_CALLS)$(LIST),,$(error MAX_CALLS is required: the most LLM calls this run may make))
	uv run --no-sync python -m us_rag.graph.extract --tickers $(subst $(comma), ,$(TICKERS)) $(if $(MAX_CALLS),--max-calls $(MAX_CALLS)) $(if $(LIST),--list) $(if $(CHUNKS),--chunks $(subst $(comma), ,$(CHUNKS)))

# make eval SET=golden_text [CONFIG="today with_rerank"] [MODE=full] [LIMIT=5] [MAX_CALLS=100] [RESUME=<run id>]
eval:
	uv run --no-sync python -m us_rag.eval.runner --set $(SET) --config $(CONFIG) --mode $(MODE) $(if $(LIMIT),--limit $(LIMIT)) $(if $(MAX_CALLS),--max-calls $(MAX_CALLS)) $(if $(RESUME),--resume $(RESUME))

# The three checks of an answer key (docs/runbook.md, section 6). No target here calls a model.
# How far has each question set been checked?
keys-states:
	uv run --no-sync python -m us_rag.eval.check_keys --states

# Check 1: code compares every key with the filings and facts in the database.
# make keys-source SET=golden_text [DRY_RUN=1]
keys-source:
	uv run --no-sync python -m us_rag.eval.check_keys --source $(SET) $(if $(DRY_RUN),--dry-run)

# Check 2: tasks for a second agent, then its verdicts. The checker must not be the writer.
# WRITER is needed where the set does not say who wrote it: WRITER=claude-code:unknown
# make keys-tasks SET=golden_text [DRY_RUN=1]
keys-tasks:
	uv run --no-sync python -m us_rag.eval.check_keys --tasks $(SET) $(if $(DRY_RUN),--dry-run)

# make keys-take HANDOVER=<id> CHECKER=claude-code:<model id> WRITER=claude-code:<model id>
keys-take:
	uv run --no-sync python -m us_rag.eval.check_keys --take $(HANDOVER) --checker "$(CHECKER)" $(if $(WRITER),--writer "$(WRITER)")

# Check 3: a random sample of about 25 keys as a PDF for the owner, then what the owner found.
# make spot-sheet SET=golden_text [DRY_RUN=1]
spot-sheet:
	uv run --no-sync python -m us_rag.eval.spot_check --sheet $(SET) $(if $(DRY_RUN),--dry-run)

# make spot-result SET=golden_text RIGHT=24 [WRONG=F12,F20] [NOTE="what is wrong"] [DRY_RUN=1]
spot-result:
	uv run --no-sync python -m us_rag.eval.spot_check --result $(SET) --right $(RIGHT) $(if $(WRONG),--wrong "$(WRONG)") $(if $(NOTE),--note "$(NOTE)") $(if $(DRY_RUN),--dry-run)

# The same check by a second agent for figures that a gate waits for.
# make records-tasks KIND=releases|facts|restatement [DRY_RUN=1]
records-tasks:
	uv run --no-sync python -m us_rag.eval.check_records --tasks $(KIND) $(if $(DRY_RUN),--dry-run)

# make records-take HANDOVER=<id> CHECKER=claude-code:<model id>
records-take:
	uv run --no-sync python -m us_rag.eval.check_records --take $(HANDOVER) --checker "$(CHECKER)"

# Is every answer key in the stored filing text, word for word? Runs no model.
# make check-quotes SET=golden_text
check-quotes:
	uv run --no-sync python -m us_rag.eval.runner --set $(SET) --check-quotes

eval-report:
	uv run --no-sync python -m us_rag.eval.runner --report

# The judge is a Claude Code agent, so grading is a handover by files (docs/runbook.md, section 6).
# No target here calls a model, unless you write JUDGE=gemini.
# 1. Blind tasks for the agent. DRY_RUN=1 only counts them.
# make judge-tasks RUN=<run id> [REPEAT=0.1] [DRY_RUN=1]
judge-tasks:
	uv run --no-sync python -m us_rag.eval.judge --write-tasks $(if $(RUN),--run $(RUN)) $(if $(REPEAT),--repeat $(REPEAT)) $(if $(DRY_RUN),--dry-run)

# 2. Check the agent's replies and save them. Repeat it after a correction.
# make judge-take HANDOVER=<id> JUDGE=claude-code:<model id>
judge-take:
	uv run --no-sync python -m us_rag.eval.judge --take $(HANDOVER) --judge "$(JUDGE)"

# 3. The run's row, from the saved grades.
# make judge RUN=<run id> [JUDGE=<name>] [MAX_CALLS=20] [DRY_RUN=1]
judge:
	uv run --no-sync python -m us_rag.eval.judge $(if $(RUN),--run $(RUN)) $(if $(JUDGE),--judge "$(JUDGE)") $(if $(MAX_CALLS),--max-calls $(MAX_CALLS)) $(if $(DRY_RUN),--dry-run)

# Can the judge be trusted? Good answers and copies with one planted mistake, as blind tasks; then
# how many it caught. The good answers come from the answer keys of a set, or from a run.
# make judge-test SET=golden_text | RUN=<run id>  [SEED=1] [DRY_RUN=1]
judge-test:
	uv run --no-sync python -m us_rag.eval.planted $(if $(RUN),--run $(RUN),--keys $(SET)) $(if $(SEED),--seed $(SEED)) $(if $(DRY_RUN),--dry-run)

# make judge-test-take HANDOVER=<id> JUDGE=claude-code:<model id>
judge-test-take:
	uv run --no-sync python -m us_rag.eval.planted --take $(HANDOVER) --judge "$(JUDGE)"

# A Claude Code agent writes the questions. `make questions` writes its tasks, `questions-take`
# checks and saves what it wrote, FREEZE=1 filters and freezes the set. None of them calls a
# model; LLM=1 asks the working LLM instead of an agent, at most MAX_CALLS times.
# make questions [PER_COMPANY=20] [SEED=1] [DRY_RUN=1] [FREEZE=1] [LLM=1 MAX_CALLS=30]
questions:
	uv run --no-sync python -m us_rag.eval.generate_questions $(if $(PER_COMPANY),--per-company $(PER_COMPANY)) $(if $(SEED),--seed $(SEED)) $(if $(LLM),--llm) $(if $(MAX_CALLS),--max-calls $(MAX_CALLS)) $(if $(DRY_RUN),--dry-run) $(if $(FREEZE),--freeze)

# make questions-take HANDOVER=<id> WRITER=claude-code:<model id>
questions-take:
	uv run --no-sync python -m us_rag.eval.generate_questions --take $(HANDOVER) --writer "$(WRITER)"

# Draws the tuning half and the final half of a set, once, before its first result (ADR-0033). Then
# evaluate one half by its name: make eval SET=generated_tuning
.PHONY: questions-split
questions-split:
	uv run --no-sync python -m us_rag.eval.halves --set $(SET) $(if $(SEED),--seed $(SEED))

serve:
	uv run --no-sync python -m us_rag.serve.api

# @: an MCP client reads this output, so make must not print the command into it.
mcp:
	@uv run --no-sync python -m us_rag.serve.mcp_server

# The data of the showcase site in frontend/ (docs/lld/site_export.md). `make site-data` writes
# everything but recordings; `make site-check` compares without writing.
site-data:
	uv run --no-sync python -m us_rag.site_export data

site-results:
	uv run --no-sync python -m us_rag.site_export results

site-check:
	uv run --no-sync python -m us_rag.site_export check

# IDS=no-llm, IDS=all or IDS=aapl-risks,tsla. LLM calls need CONFIRM=1. FROM_TRACE=1 asks nothing
# and exports the saved runs again.
site-record:
	uv run --no-sync python -m us_rag.site_export record --ids "$(IDS)" $(if $(CONFIRM),--confirm) $(if $(FROM_TRACE),--from-trace)

# Draws the pictures of README.md from the data in frontend/src/data/, light and dark. Run it after
# `make site-data`. It has its own environment, and takes the site's typefaces from
# frontend/node_modules (`npm install` there once). CHECK=1 writes nothing and fails if one is old.
.PHONY: readme-pictures
readme-pictures:
	uv run --script docs/tools/readme_pictures.py $(if $(CHECK),--check)

# Builds the PDFs for people from the Markdown pages. The script has its own environment; the
# project's packages are not touched. It stops if text is missing or a link leads nowhere.
# Every docs/learning/<name>.md becomes a <name>.pdf beside it; a new note needs no change here.
BUILD_PDF = uv run --script docs/tools/build_pdf.py
LEARNING_NOTES = $(filter-out docs/learning/README.md,$(wildcard docs/learning/*.md))
.PHONY: docs-pdf
docs-pdf:
	$(BUILD_PDF) --out docs/hld.pdf \
		--title "High-level design: a question-answering system for US company filings" \
		--subtitle "Questions about ten US companies, answered from their SEC filings: the parts of the system, how a question travels through them, and why." \
		docs/hld.md
	$(BUILD_PDF) --out docs/lld.pdf \
		--title "Low-level design: a question-answering system for US company filings" \
		--subtitle "Each part in detail: tables, functions, rules, and what happens when something fails." \
		$(patsubst %,docs/lld/%.md,README data_model ingestion numbers_engine retrieval model_gateway \
		answering agent_lane graph_example api_and_mcp configurations_and_tracing testing_and_evaluation site_export)
	$(BUILD_PDF) --style records --out docs/adr.pdf \
		--title "Decision records: why the system is built this way" --status "Decisions in force" \
		--subtitle "One short record for each decision: the situation, what was decided, and what follows from it." \
		docs/adr/README.md $(sort $(wildcard docs/adr/ADR-*.md))
	$(BUILD_PDF) --out docs/status.pdf \
		--title "Status: where the project is right now" --status "Changes with every step" \
		--subtitle "What is built, what comes next, what is broken, and what waits for the owner." docs/status.md
	$(BUILD_PDF) --out docs/runbook.pdf \
		--title "Runbook: set it up, run it, repair it" \
		--subtitle "The commands for daily work, and what to do when something is wrong." docs/runbook.md
	$(BUILD_PDF) --out docs/GPU/gpu_server_setup.pdf \
		--title "The GPU machine: start the models, step by step" --status "Models connected on 28 December 2026" \
		--subtitle "What to do on the machine with the graphics processor, how to prove that it works, and what follows on the laptop." \
		docs/GPU/README.md
	$(BUILD_PDF) --out docs/plans/EV1_evaluation_experiments.pdf \
		--title "EV1: the evaluation experiments, step by step" --status "Plan" \
		--subtitle "How we find out how good the system is: each experiment with its question, its score and its chart." \
		docs/plans/EV1_evaluation_experiments.md
	$(BUILD_PDF) --style reading --out docs/experiments.pdf \
		--title "The experiments, one by one" --status "Grows with every experiment" \
		--subtitle "What was asked, what we expected, what came out, and what it teaches." docs/experiments.md
	$(BUILD_PDF) --out frontend/docs/showcase_site_plan.pdf \
		--title "Showcase website: the plan" --status "Plan" \
		--subtitle "A site that shows how the filings system works, with pictures, animations and real recorded answers." \
		frontend/docs/showcase_site_plan.md
	$(if $(LEARNING_NOTES),$(foreach note,$(LEARNING_NOTES),$(BUILD_PDF) --style reading --out $(note:.md=.pdf) $(note) &&) true)
