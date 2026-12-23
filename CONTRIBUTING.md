# Contributing

## Setup

```bash
make install
cd frontend && npx playwright install chromium   # only for the browser tests
```

`make dev` starts the interface on <http://localhost:5173> and the API on port 8000. Put settings in `backend/.env`.

## Layout

```
backend/datafindr/     server code (see docs/ARCHITECTURE.md)
backend/tests/         server tests and recorded answers
frontend/src/          interface: components/, pages/, styles/
frontend/e2e/          browser tests
benchmark/             judgments, evaluation and timings
scripts/               catalogue builder and database backup
docs/                  documentation
```

## Before opening a pull request

```bash
make check
make test
make benchmark
make e2e
```

- A change to scoring or relevance needs a new version constant, an updated `docs/SCORING.md` and new benchmark
  results (`uv run python ../benchmark/run.py --write`). Tune on the `dev` split only.
- A database change needs a migration: `uv run alembic revision --autogenerate -m "what changed"`.
- To test on PostgreSQL, set `DATAFINDR_TEST_DATABASE_URL` and run `uv run --extra postgres pytest`.
- Never fill in dataset facts that a source does not state.
- Never commit keys, databases, downloaded datasets or executables.

The visual design is fixed. Colours, type and spacing live in `frontend/src/styles/tokens.css`; please discuss a design change in
an issue first.
