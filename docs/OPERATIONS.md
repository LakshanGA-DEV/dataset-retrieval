# Operations

## Monitoring

| Check | Meaning |
| --- | --- |
| `/api/health` | The process is alive |
| `/api/ready` | The database answers |
| `/api/status` | Jobs of the last 24 hours, their durations, peak memory and provider health |

Logs are JSON lines on standard error with a request id. Keys, cookies, SQL parameters and uploaded text are not logged.

## Backup and restore

SQLite can be backed up while the app runs:

```bash
python scripts/backup.py                                   # writes to backups/ and checks the copy
python scripts/backup.py --restore backups/FILE.db         # stop the app first
```

Before a restore the current database is saved next to the backups.

PostgreSQL:

```bash
pg_dump --format=custom --file=datafindr.dump "$DATABASE"
pg_restore --clean --if-exists --dbname="$DATABASE" datafindr.dump
```

## Upgrades and rollback

Back up, update the code, restart. Migrations are applied at start-up. To go back, stop the app, restore the backup and
start the earlier version.

## Retention

Cleaning runs every six hours. Searches are deleted after 90 days and unused workspaces after 180. Finished jobs follow the search period. Expired cache entries go too,
and so do datasets that nobody saved. Both periods can be changed in `.env`.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| A source shows "needs a key" | Add its key to `backend/.env` and restart |
| A source stays paused | It failed four times in a row. It is tried again after 60 seconds, or with Retry |
| "Not on the list of trusted dataset hosts" | The file is on another host. Download it from the source page, or extend `DATAFINDR_DOWNLOAD_HOSTS` if you trust it |
| "Within the memory and time limits" | The file is too large to inspect here |
| "database is locked" | Too much writing for SQLite; move to PostgreSQL |
