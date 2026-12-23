"""`python -m datafindr`: apply migrations, then serve."""

import argparse

import uvicorn
from alembic import command
from alembic.config import Config

from .config import PACKAGE_DIR, get_settings


def migrate() -> None:
    config = Config()
    config.set_main_option("script_location", str(PACKAGE_DIR / "migrations"))
    command.upgrade(config, "head")


def main() -> None:
    parser = argparse.ArgumentParser(prog="datafindr")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--migrate-only", action="store_true")
    args = parser.parse_args()
    get_settings()
    migrate()
    if not args.migrate_only:
        # One worker process: the job runner and rate limiter live in memory.
        uvicorn.run(
            "datafindr.main:create_app", factory=True, host=args.host, port=args.port, log_config=None
        )


if __name__ == "__main__":
    main()
