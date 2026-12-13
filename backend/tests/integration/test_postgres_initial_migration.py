"""Isolated PostgreSQL 17 acceptance: DDL, indexes, constraints and transactions."""
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, insert, select
from sqlalchemy.exc import IntegrityError

from app.storage.sql.models import assets, domains, metadata, projects

TEST_URL = os.getenv("IDM_TEST_POSTGRES_URL", "")
ROOT = Path(__file__).resolve().parents[2]


def test_clean_postgresql_migrations_and_constraints():
    if not TEST_URL:
        pytest.skip("Run with isolated PostgreSQL and IDM_TEST_POSTGRES_URL")
    parsed = urlsplit(TEST_URL)
    assert parsed.scheme == "postgresql+psycopg"
    assert parsed.hostname in {"localhost", "127.0.0.1"}
    assert parsed.path.lstrip("/") == "idm_stage1_ci"
    engine = create_engine(TEST_URL)
    try:
        with engine.connect() as conn:
            assert not inspect(conn).get_table_names(), (
                "The CI database must be empty; refusing to modify existing data"
            )
        with engine.begin() as conn:
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
        inspector = inspect(engine)
        names = set(inspector.get_table_names())
        assert names == set(metadata.tables) | {"schema_migrations"}
        assert "catalog_history" in names
        assert {"schema_migrations", "assets", "projects", "datasets"} <= names
        assert sum(len(inspector.get_indexes(t)) for t in names) >= 11
        assert {"revision", "name_search"} <= {x["name"] for x in inspector.get_columns("projects")}
        assert {
            "ck_assets_size_positive", "ck_assets_dimensions_positive",
        } <= {x["name"] for x in inspector.get_check_constraints("assets")}
        assert inspector.get_foreign_keys("projects")
        with engine.connect() as conn:
            assert conn.exec_driver_sql(
                "SELECT version_num FROM schema_migrations"
            ).scalar_one() == "0010_history_compat"

        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(insert(assets).values(
                    id=str(uuid4()), sha256="a" * 64,
                    original_filename="bad.png", mime_type="image/png",
                    byte_size=-1, width=10, height=10,
                ))
        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(insert(projects).values(
                    id=str(uuid4()), name="orphan", slug="orphan",
                    domain_id=str(uuid4()),
                ))

        slug = "atomic-" + uuid4().hex
        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(insert(domains).values(
                    id=str(uuid4()), slug=slug, name="A",
                ))
                conn.execute(insert(domains).values(
                    id=str(uuid4()), slug=slug, name="B",
                ))
        with engine.connect() as conn:
            assert conn.execute(select(domains.c.id).where(
                domains.c.slug == slug
            )).all() == []
    finally:
        engine.dispose()
