"""Alembic environment; same revision chain for SQLite and PostgreSQL."""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import get_settings
from app.storage.sql.models import metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = metadata


def run_migrations_offline() -> None:
    url = get_settings().database_url
    if url is None:
        raise ValueError("DATABASE_URL required for Alembic")
    context.configure(url=url, target_metadata=target_metadata, version_table="schema_migrations", literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    existing_connection = config.attributes.get("connection")
    if existing_connection is not None:
        context.configure(connection=existing_connection, target_metadata=target_metadata, version_table="schema_migrations", compare_type=True, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    url = get_settings().database_url
    if url is None:
        raise ValueError("DATABASE_URL required for Alembic")
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, version_table="schema_migrations", compare_type=True, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
