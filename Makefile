.PHONY: up down sync migrate seed test test-unit test-integration lint check gate gates gate-r1 verify-live index eval eval-report serve mcp

PHASE ?= 0
PHASE_PADDED = $(shell printf '%02d' $(PHASE))
CONFIG ?= today
MODE ?= search_only

up:
	docker compose up -d --wait

down:
	docker compose down

# Includes the `embed` group (torch, about 2 GB): a plain `uv sync` would remove it again.
sync:
	uv sync --group embed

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
	uv run python backend/gates/phase_$(PHASE_PADDED).py

gates:
	uv run python backend/gates/run_all.py

gate-r1:
	uv run python backend/gates/r1.py

verify-live:
	uv run python backend/scripts/verify_live.py

# make index SET=small [SPARSE=1] [TICKERS=AAPL,MSFT]
index:
	uv run --group embed python -m us_rag.ingest.chunksets $(SET) $(if $(SPARSE),--sparse) $(if $(TICKERS),--tickers $(TICKERS))

# make eval SET=golden_text [CONFIG="today with_rerank"] [MODE=full] [LIMIT=5] [RESUME=<run id>]
eval:
	uv run --group embed python -m us_rag.eval.runner --set $(SET) --config $(CONFIG) --mode $(MODE) $(if $(LIMIT),--limit $(LIMIT)) $(if $(RESUME),--resume $(RESUME))

eval-report:
	uv run python -m us_rag.eval.runner --report

serve:
	uv run --group embed python -m us_rag.serve.api

mcp:
	uv run --group embed python -m us_rag.serve.mcp_server
