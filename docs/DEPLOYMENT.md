# Deployment

Nothing in this repository deploys itself. The steps below are for your own server.

## Container

```bash
cp .env.example .env     # fill in what you need
docker compose up --build -d
```

The app listens on `127.0.0.1:8000`. It runs as an unprivileged user with a read-only file system, no added
capabilities and a 3 GB memory limit. Data lives in the `data` volume.

For PostgreSQL, set these in `.env` and start the profile:

```
POSTGRES_PASSWORD=a-long-random-password
DATAFINDR_DATABASE_URL=postgresql+psycopg://datafindr:a-long-random-password@postgres/datafindr
```

```bash
docker compose --profile postgres up --build -d
```

## Without a container

```bash
cd frontend && npm ci && npm run build
cd ../backend && uv sync --no-dev
DATAFINDR_ENVIRONMENT=production DATAFINDR_STATIC_DIR=../frontend/dist uv run --no-dev python -m datafindr
```

Migrations run at start-up. `python -m datafindr --migrate-only` runs them alone.

## Before opening it to the internet

1. Put a reverse proxy with HTTPS in front, and set `DATAFINDR_SECURE_COOKIES=true`.
2. Set `FORWARDED_ALLOW_IPS` to the proxy's address. Otherwise all visitors share one rate limit.
3. Set `DATAFINDR_CORS_ORIGINS` only if the interface runs on another domain.
4. Restrict `/api/status` and `/api/docs` at the proxy if they should not be public.
5. Run one process (see [Architecture](ARCHITECTURE.md#limits-of-the-design)).
6. Schedule backups and test a restore ([Operations](OPERATIONS.md)).
7. Check each source's terms for your use, and set a spending limit if you connect a paid language model.

There are no user accounts. If the app must be private, protect it at the proxy.

All settings are in `backend/datafindr/config.py` and can be set as `DATAFINDR_<NAME>`.
