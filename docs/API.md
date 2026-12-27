# API

Interactive documentation runs at `/api/docs`, and the schema is at `/api/openapi.json`.

| Method and path | Purpose |
| --- | --- |
| `POST /api/understand` | Interpret a project without searching |
| `POST /api/documents` | Read a title and description from a file |
| `POST /api/check` | Inspect a table you send as `file`, with an optional `title`. Nothing is stored |
| `POST /api/searches` | Start a search; answers 202 with an id. `providers` limits it to some sources |
| `GET /api/searches`, `GET /api/searches/{id}` | History; one search with its progress, sources and gaps |
| `GET /api/searches/{id}/results` | Ranked datasets with scores and reasons |
| `POST /api/searches/{id}/refine` | Search again with corrections, including `keywords` |
| `PUT /api/searches/{id}/weights` | Reorder the results by your priorities. Parts you leave out count as zero; `null` restores the standard |
| `POST /api/searches/{id}/retry`, `.../cancel` | Repeat or stop a search |
| `DELETE /api/searches/{id}` | Delete a search |
| `GET /api/searches/{id}/report` | Export a report |
| `GET /api/datasets`, `GET /api/datasets/{id}` | Browse the index; one dataset with similar ones |
| `GET /api/datasets/{id}/notebook` | Starter notebook (`.ipynb`). `search_id` adapts it to a project |
| `POST /api/datasets/{id}/inspect` | Inspect the best file, or the listed file whose `url` is sent |
| `GET /api/datasets/{id}/report` | Export a dataset report (`md`) or citation (`bib`) |
| `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel` | Follow or stop a job |
| `POST /api/compare`, `POST /api/compare/report` | Compare datasets |
| `/api/collections` and `/api/collections/{id}/items/{dataset_id}` | Manage collections |
| `GET /api/collections/{id}/report` | Export a collection as `md`, `csv` or `bib` |
| `GET /api/notifications`, `POST /api/notifications/seen` | Finished and failed jobs |
| `GET /api/workspace`, `DELETE /api/workspace` | See or delete everything stored for this browser |
| `GET /api/health`, `/api/ready`, `/api/status`, `/api/providers`, `/api/config` | Service state |

```bash
curl -c jar -H 'Content-Type: application/json' \
  -d '{"title": "House Price Prediction"}' http://localhost:8000/api/searches
curl -b jar http://localhost:8000/api/searches/ID/results
```

A search belongs to the cookie that created it, so keep the cookie jar.

Errors have the form `{"detail": "message"}`. Every response carries `X-Request-ID`, which also appears in the log.
Default limits per client: 240 requests and 20 searches, uploads or inspections a minute. A 429 answer includes
`Retry-After`.
