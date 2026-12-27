# Architecture

One Python process serves the API, runs background jobs and, in production, serves the built interface.

```mermaid
flowchart TB
  UI[React interface] -->|JSON| API[api/]
  API --> DB[(SQLite or PostgreSQL)]
  API --> JOBS[jobs.py]
  JOBS --> PIPE[pipeline.py]
  JOBS --> INS[inspection/]
  PIPE --> UND[understanding/]
  PIPE --> PROV[providers/]
  PIPE --> INT[intelligence/]
  PROV -->|HTTPS, cached| EXT[Dataset sources]
  INS -->|HTTPS, allowlist| FILES[Published files]
  INS --> WORKER[Isolated profiling process]
```

| Module | Responsibility |
| --- | --- |
| `understanding/` | Turns text into a structured project. Each field records whether it was stated, inferred or is unknown. `engine.py` uses the lexicon; `llm.py` is optional and falls back to the rules |
| `queries.py` | Builds at most six search queries from the project's concepts |
| `providers/` | One adapter per source. `http.py` adds retries, pacing, caching and a circuit breaker |
| `places.py` | Recognises places without confusing similar names |
| `normalize.py` | Maps licences, tasks, data types, dates and formats onto one vocabulary |
| `intelligence/` | Relevance, scoring, duplicates, explanations, gaps and combination checks |
| `inspection/` | Downloads one file safely and profiles it in a separate process |
| `sandbox.py` | Runs parsers for untrusted files in a limited process |
| `snippets.py`, `notebook.py` | Python examples and starter notebooks for a dataset |
| `similar.py` | Finds datasets with the same subject among those already discovered |
| `pipeline.py` | Runs a search from start to finish and applies retention |
| `jobs.py` | Database-backed queue |
| `api/` | Routes, anonymous workspaces, rate limits and response shapes |

## A search

1. `POST /api/searches` saves the search and queues a job, then answers at once with an id.
2. The project is interpreted, or taken from the user's corrections.
3. All configured sources are queried at the same time, each with its own time limit. Every outcome is stored,
   so the interface can say which source answered and why another did not.
4. Records are normalised, up to six records per source get extra detail, and duplicates are grouped.
5. Everything above the relevance floor (0.12) is scored. The best 60 are stored with their explanations.
6. The interface polls for progress and then loads the results.

## Decisions

| Decision | Reason | Cost |
| --- | --- | --- |
| Rules first, language model optional | Works without a key, is reproducible and can be tested | Unusual topics are understood less well |
| Scores are plain arithmetic | Every number can be explained and repeated | Weights are judgement, not learned |
| Queue in the database | Jobs survive a restart without Redis or a second service | Suited to one process; see below |
| SQLite by default | Nothing to set up | One writer at a time; use PostgreSQL for more load |
| Anonymous workspace cookie | No accounts and no personal data | Clearing cookies loses the history |
| Bundled catalogue | Useful results offline and a fixed corpus for the benchmark | Covers mostly well-known machine learning datasets |
| Downloads go directly from the publisher | Respects licences and avoids re-hosting | No download progress inside the app |

## Limits of the design

The rate limiter, the provider health figures and the circuit breakers live in memory, so the app is meant to run
as **one process**. Job claims are safe with several processes, but at start-up a process puts every running job
back in the queue, which would repeat another process's work. Running several needs a shared rate limiter
and a start-up that only recovers stale jobs.
