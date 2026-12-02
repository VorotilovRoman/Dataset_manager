"""Regression tests: frozen 0001 and additive 0002/0003 and old-data compatibility."""
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, insert, select

from app.core.config import Settings
from app.storage.sql.backend import SQLBackend
from app.storage.sql.models import domains, metadata

ROOT = Path(__file__).resolve().parents[2]


def signature(inspector, table):
    columns = {(c["name"], str(c["type"]), c["nullable"], c.get("primary_key", 0))
               for c in inspector.get_columns(table)}
    foreign_keys = {
        (tuple(f["constrained_columns"]), f["referred_table"], tuple(f["referred_columns"]),
         (f.get("options") or {}).get("ondelete"))
        for f in inspector.get_foreign_keys(table)
    }
    indexes = {(i["name"], tuple(i["column_names"]), i["unique"])
               for i in inspector.get_indexes(table)}
    checks = {str(c["sqltext"]).replace(" ", "")
              for c in inspector.get_check_constraints(table)}
    uniques = {tuple(u["column_names"]) for u in inspector.get_unique_constraints(table)}
    return columns, foreign_keys, indexes, checks, uniques


def test_frozen_migration_matches_original_sqlite_schema(tmp_path):
    reference = create_engine(f"sqlite:///{tmp_path / 'original.sqlite3'}")
    try:
        metadata.create_all(reference)
        storage = SQLBackend(Settings(
            _env_file=None,
            storage_mode="sql",
            database_url=f"sqlite:///{tmp_path / 'snapshot.sqlite3'}",
            api_token="test-token-for-migration",
        ))
        try:
            storage.initialize()
            original = inspect(reference)
            actual = inspect(storage.engine)
            assert set(original.get_table_names()) == (
                set(actual.get_table_names()) - {"schema_migrations"}
            )
            for table in metadata.tables:
                assert signature(original, table) == signature(actual, table), table
            with storage.engine.connect() as conn:
                assert conn.exec_driver_sql(
                    "SELECT version_num FROM schema_migrations"
                ).scalar_one() == "0004_annotation_revisions"
        finally:
            storage.close()
    finally:
        reference.dispose()


def test_existing_v1_sqlite_database_is_not_recreated(tmp_path):
    """An existing database stamped with 0001 retains all business data."""
    url = f"sqlite:///{tmp_path / 'existing.sqlite3'}"
    engine = create_engine(url)
    domain_id = str(uuid4())
    try:
        with engine.begin() as conn:
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = conn
            command.upgrade(config, "0001_initial")
        with engine.begin() as conn:
            conn.execute(insert(domains).values(
                id=domain_id, name="  СВАРКА  ", slug="existing"
            ))
    finally:
        engine.dispose()
    storage = SQLBackend(Settings(
        _env_file=None,
        storage_mode="sql",
        database_url=url,
        api_token="test-token-for-migration",
    ))
    try:
        storage.initialize()
        with storage.engine.connect() as conn:
            assert conn.scalar(select(domains.c.name).where(
                domains.c.id == domain_id
            )) == "  СВАРКА  "
            assert conn.exec_driver_sql(
                "SELECT version_num FROM schema_migrations"
            ).scalar_one() == "0004_annotation_revisions"
            assert conn.scalar(select(domains.c.name_search).where(
                domains.c.id == domain_id
            )) == "сварка"
            assert conn.scalar(select(domains.c.revision).where(
                domains.c.id == domain_id
            )) == 1
    finally:
        storage.close()
