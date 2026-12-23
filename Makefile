.PHONY: install dev build run demo check test e2e benchmark backup

install:
	cd backend && uv sync --all-groups
	cd frontend && npm ci

dev:  ## interface on :5173 with reload, API on :8000
	@trap 'kill 0' EXIT; (cd backend && uv run python -m datafindr) & (cd frontend && npm run dev)

build:
	cd frontend && npm run build

run: build  ## everything on http://localhost:8000
	cd backend && DATAFINDR_STATIC_DIR=../frontend/dist uv run python -m datafindr

demo: build  ## the same with labelled sample data and no outside requests for searches
	cd backend && DATAFINDR_DEMO_MODE=1 DATAFINDR_DATABASE_URL=sqlite:///./demo.db \
	  DATAFINDR_STATIC_DIR=../frontend/dist uv run python -m datafindr

check:
	cd backend && uv run ruff check . ../benchmark && uv run ruff format --check . && uv run mypy datafindr
	cd frontend && npm run lint && npm run typecheck

test:
	cd backend && uv run pytest
	cd frontend && npm test

e2e: build
	cd frontend && npm run e2e

benchmark:
	cd backend && uv run python ../benchmark/run.py --check

backup:
	cd backend && uv run python ../scripts/backup.py
