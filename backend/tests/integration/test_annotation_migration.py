"""Additive migration from the accepted Stage 3 schema."""
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, insert

from app.core.config import Settings
from app.storage.sql.backend import BACKEND_ROOT, SQLBackend
from app.storage.sql import models
from tests.integration.test_asset_api import API, AUTH, make_client, make_image, new_project, upload


def old_database(tmp_path):
    settings = Settings(_env_file=None, storage_mode="sql",
                        database_url=f"sqlite:///{tmp_path / 'assets_http.sqlite3'}",
                        api_token="test-token-change-me-123")
    db = SQLBackend(settings)
    try:
        cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
        with db.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "0003_asset_search")
    finally:
        db.close()


def test_populated_stage3_upgrade_preserves_original(tmp_path):
    old_database(tmp_path)
    with make_client(tmp_path, auto_migrate=False) as client:
        pid = new_project(client, "annotation-upgrade")
        aid = upload(client, pid, make_image()).json()["asset"]["id"]
        assert client.get(f"{API}/health/ready").status_code == 503
        assert client.get(f"{API}/projects/{pid}/assets/{aid}/annotation-sets", headers=AUTH).status_code == 503
    with make_client(tmp_path) as client:
        assert client.get(f"{API}/health/ready").status_code == 200
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()
        assert client.get(f"{API}/projects/{pid}/assets/{aid}/annotation-sets", headers=AUTH).json()["total"] == 0


def test_legacy_annotation_rows_refused_before_ddl(tmp_path):
    old_database(tmp_path)
    with make_client(tmp_path, auto_migrate=False) as client:
        pid = new_project(client, "legacy-annotation")
        aid = upload(client, pid, make_image()).json()["asset"]["id"]
        with client.app.state.storage.engine.begin() as conn:
            conn.execute(insert(models.annotation_sets).values(
                id=str(uuid4()), project_id=pid, asset_id=aid, name="Legacy", task_kind="mixed"))
    with pytest.raises(RuntimeError, match="Existing annotation history"):
        with make_client(tmp_path):
            pass
    db = SQLBackend(Settings(_env_file=None, storage_mode="sql",
                             database_url=f"sqlite:///{tmp_path / 'assets_http.sqlite3'}",
                             api_token="test-token-change-me-123"))
    try:
        with db.engine.connect() as conn:
            assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one() == "0003_asset_search"
            assert conn.exec_driver_sql("SELECT COUNT(*) FROM annotation_sets").scalar_one() == 1
            assert "object_key" not in {c["name"] for c in inspect(conn).get_columns("object_annotations")}
    finally:
        db.close()
