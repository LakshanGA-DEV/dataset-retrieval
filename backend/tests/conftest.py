import json
import os
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from datafindr.config import PACKAGE_DIR, Settings
from datafindr.db import Database, make_engine

FIXTURES = Path(__file__).parent / "fixtures"


def openml_fixture(kind: str, number: int) -> dict:
    """Real OpenML API answers recorded by the scikit-learn project (BSD-3-Clause)."""
    return json.loads((FIXTURES / "openml" / f"{kind}-{number}.json").read_text(encoding="utf-8"))


def migrate(url: str, revision: str = "head") -> None:
    config = Config()
    config.set_main_option("script_location", str(PACKAGE_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, revision)


def database_url(tmp_path) -> str:
    """SQLite by default. DATAFINDR_TEST_DATABASE_URL runs the same tests on an empty PostgreSQL."""
    url = os.environ.get("DATAFINDR_TEST_DATABASE_URL")
    if not url:
        return f"sqlite:///{tmp_path / 'test.db'}"
    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    return url


@pytest.fixture
def settings(tmp_path, monkeypatch) -> Settings:
    for name in ("KAGGLE_USERNAME", "KAGGLE_KEY", "KAGGLE_API_TOKEN", "HF_TOKEN", "DATAGOV_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("DATAFINDR_DEMO_MODE", raising=False)
    return Settings(
        _env_file=None,
        environment="test",
        database_url=database_url(tmp_path),
        rate_limit_per_minute=10_000,
        search_limit_per_minute=10_000,
        log_level="ERROR",
        http_max_retries=2,
    )


@pytest.fixture
def db(settings):
    migrate(settings.database_url)
    database = Database(settings.database_url)
    yield database
    database.dispose()


def transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)
