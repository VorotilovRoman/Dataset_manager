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


def exercise_populated_postgres_upgrade(storage):
    """Only called with the random disposable pg_schema fixture."""
    from fastapi.testclient import TestClient
    from sqlalchemy import delete, select
    from app.main import create_app
    from tests.support.annotation_parity import new_class, create_set

    def migrate(revision):
        config = Config(str(BACKEND_ROOT / "alembic.ini"))
        with storage.engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, revision)

    def client(auto):
        return TestClient(create_app(Settings(_env_file=None, storage_mode="sql",
                           database_url=storage.database_url, auto_migrate=auto,
                           api_token="test-token-change-me-123")))

    def snapshot():
        tables = (models.domains, models.projects, models.classes, models.assets,
                  models.asset_blobs, models.asset_previews, models.project_assets,
                  models.audit_events)
        with storage.engine.connect() as conn:
            return {t.name: sorted((dict(row) for row in conn.execute(select(t)).mappings()),
                                   key=repr) for t in tables}

    migrate("0003_asset_search")
    with client(False) as http:
        pid = new_project(http, "migration-pg-before")
        other = new_project(http, "migration-pg-other")
        new_class(http, pid)
        original = make_image()
        uploaded = upload(http, pid, original, display_name="migration-original.png")
        assert uploaded.status_code == 201, uploaded.text
        aid = uploaded.json()["asset"]["id"]
        assert http.post(f"{API}/projects/{other}/assets/{aid}", headers=AUTH,
                         json={}).status_code == 201
        assert http.get(f"{API}/health/ready").status_code == 503
        assert http.get(f"{API}/projects/{pid}/assets/{aid}/annotation-sets",
                        headers=AUTH).status_code == 503
        before = snapshot()
        legacy_id = str(uuid4())
        with storage.engine.begin() as conn:
            conn.execute(insert(models.annotation_sets).values(
                id=legacy_id, project_id=pid, asset_id=aid, name="Legacy", task_kind="mixed"))
    with pytest.raises(RuntimeError, match="Existing annotation history"):
        migrate("0004_annotation_revisions")
    with storage.engine.begin() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one() == "0003_asset_search"
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM annotation_sets").scalar_one() == 1
        assert "object_key" not in {c["name"] for c in inspect(conn).get_columns("object_annotations")}
        # Remove only the deliberately injected legacy fixture, never user data.
        conn.execute(delete(models.annotation_sets).where(models.annotation_sets.c.id == legacy_id))
    assert snapshot() == before
    with client(True) as http:
        assert http.get(f"{API}/health/ready").status_code == 200
        assert snapshot() == before
        response = http.get(f"{API}/assets/{aid}/file", headers=AUTH)
        assert response.status_code == 200 and response.content == original
        assert http.get(f"{API}/projects/{pid}/assets/{aid}/annotation-sets", headers=AUTH).json()["total"] == 0
        create_set(http, pid, aid, "After upgrade")
    print("STAGE4 POSTGRES POPULATED MIGRATION AND LEGACY REFUSAL PASS", flush=True)
