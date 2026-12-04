"""Shared real SQLite/PostgreSQL HTTP contract for Stage 5-B."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select, text

from app.core.config import Settings
from app.storage.sql.backend import BACKEND_ROOT, SQLBackend
from app.storage.sql import models
from tests.integration.test_asset_api import API, AUTH, assert_error, make_client, new_project


def exercise_catalog(client):
    project = new_project(client, "dataset-" + uuid4().hex)
    other = new_project(client, "dataset-" + uuid4().hex)
    path = f"{API}/projects/{project}/datasets"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=AUTH).json()["total"] == 0
    created = client.post(path, headers=AUTH, json={"name": "  Ａ  "})
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["name"] == "A" and row["revision"] == 1
    url = f"{API}/datasets/{row['id']}"
    assert created.headers["Location"] == url
    assert created.headers["ETag"] == '"rev-1"'
    assert_error(client.post(path, headers=AUTH, json={"name": "a"}), 409, "DATASET_CONFLICT")
    assert client.post(f"{API}/projects/{other}/datasets", headers=AUTH,
                       json={"name": "a"}).status_code == 201
    assert_error(client.post(path, headers=AUTH, json={"name": "  "}), 422, "INVALID_DATASET_NAME")
    assert client.get(path, headers=AUTH).json()["total"] == 1
    assert client.get(path + "?offset=1", headers=AUTH).json()["items"] == []
    patch = client.patch(url, headers=AUTH, json={"name": "B", "expected_revision": 1})
    assert patch.status_code == 200, patch.text
    assert patch.json()["revision"] == 2
    assert_error(client.patch(url, headers=AUTH, json={"name": "C", "expected_revision": 1}),
                 409, "DATASET_CONFLICT")
    versions = url + "/versions"
    draft = client.post(versions, headers=AUTH, json={"expected_revision": 2})
    assert draft.status_code == 201, draft.text
    v = draft.json()
    assert v["state"] == "draft" and v["version_no"] == v["revision"] == 1
    assert client.get(url, headers=AUTH).json()["revision"] == 3
    assert_error(client.post(versions, headers=AUTH, json={"expected_revision": 3}),
                 409, "DATASET_CONFLICT")
    assert client.get(versions, headers=AUTH).json()["items"] == [v]
    assert client.delete(url + "?expected_revision=2", headers=AUTH).status_code == 409
    assert client.delete(url + "?expected_revision=3", headers=AUTH).status_code == 204
    assert client.get(path, headers=AUTH).json()["total"] == 0
    assert client.get(path + "?include_archived=true", headers=AUTH).json()["total"] == 1
    assert client.get(url, headers=AUTH).json()["deleted_at"] is not None
    assert client.get(f"{API}/dataset-versions/{v['id']}", headers=AUTH).json() == v
    assert_error(client.patch(url, headers=AUTH, json={"name": "C", "expected_revision": 4}),
                 409, "DATASET_CONFLICT")
    assert_error(client.post(path, headers=AUTH, json={"name": "b"}), 409, "DATASET_CONFLICT")
    return url, v


def exercise_races(client, *, sql_rollback=True):
    project = new_project(client, "dataset-race-" + uuid4().hex)
    created = client.post(f"{API}/projects/{project}/datasets", headers=AUTH, json={"name": "Race"})
    assert created.status_code == 201, created.text
    did = UUID(created.json()["id"])
    repo = client.app.state.datasets

    def race(action):
        barrier = Barrier(2)
        def run(i):
            from app.domain.datasets import DatasetError
            barrier.wait(timeout=5)
            try:
                action(i)
                return 200
            except DatasetError as exc:
                return exc.status
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(run, range(2))) == [200, 409]

    race(lambda i: repo.patch_dataset(did, {"name": f"Race {i}"}, 1))
    race(lambda i: repo.create_draft(did, 2))
    assert repo.get_dataset(did).revision == 3
    assert repo.list_versions(did, 20, 0).total == 1
    if not sql_rollback:
        return
    # Failure after executing the business INSERT: audit and entity must rollback together.
    original = repo._audit
    def fail(conn, action, kind, entity_id):
        original(conn, action, kind, entity_id)
        raise RuntimeError("synthetic audit failure")
    with repo.engine.connect() as conn:
        before = conn.scalar(select(func.count()).select_from(models.audit_events))
    repo._audit = fail
    try:
        with pytest.raises(RuntimeError, match="synthetic"):
            repo.create_dataset(UUID(project), {"name": "Rollback"})
    finally:
        repo._audit = original
    assert repo.list_datasets(UUID(project), 20, 0).total == 1
    with repo.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(models.audit_events)) == before


def exercise_upgrade(storage):
    def migrate(target):
        cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
        with storage.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, target)

    migrate("0004_annotation_revisions")
    project, dataset = str(uuid4()), str(uuid4())
    with storage.engine.begin() as conn:
        conn.execute(models.projects.insert().values(id=project, name="Before", slug="before-" + project))
        conn.execute(text("INSERT INTO datasets (id, project_id, name, created_at, updated_at) "
                          "VALUES (:id,:pid,'Legacy',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"),
                     {"id": dataset, "pid": project})
    with pytest.raises(RuntimeError, match="Existing datasets"):
        migrate("head")
    with storage.engine.begin() as conn:
        assert "name_search" not in {c["name"] for c in inspect(conn).get_columns("datasets")}
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one() == "0004_annotation_revisions"
        assert conn.execute(text("SELECT name FROM datasets WHERE id=:id"), {"id": dataset}).scalar_one() == "Legacy"
        # Remove only the intentional test fixture.
        conn.execute(text("DELETE FROM datasets WHERE id=:id"), {"id": dataset})
    migrate("head")
    with storage.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one() == "0007_dataset_publication"
        assert conn.scalar(select(models.projects.c.name).where(models.projects.c.id == project)) == "Before"


def test_sqlite_dataset_catalog_and_restart(tmp_path):
    with make_client(tmp_path) as client:
        url, version = exercise_catalog(client)
    with make_client(tmp_path) as client:
        assert client.get(url, headers=AUTH).json()["deleted_at"] is not None
        assert client.get(url + "/versions", headers=AUTH).json()["items"] == [version]


def test_sqlite_dataset_races_and_rollback(tmp_path):
    with make_client(tmp_path) as client:
        exercise_races(client)


def test_sqlite_dataset_upgrade_and_refusal(tmp_path):
    storage = SQLBackend(Settings(_env_file=None, storage_mode="sql",
                                  database_url=f"sqlite:///{tmp_path / 'upgrade.sqlite3'}",
                                  api_token="test-token-change-me-123"))
    try:
        exercise_upgrade(storage)
    finally:
        storage.close()
