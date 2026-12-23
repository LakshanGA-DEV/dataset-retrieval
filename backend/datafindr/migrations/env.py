"""Alembic environment. The database URL comes from the application settings."""

from alembic import context

from datafindr.config import get_settings
from datafindr.db import make_engine
from datafindr.models import Base

url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url
engine = make_engine(url)
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=connection.dialect.name == "sqlite",
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
