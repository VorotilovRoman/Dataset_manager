from pathlib import Path

from sqlalchemy import inspect, select, func

from app.core.config import Settings
from app.services.storage_diagnostics import run_storage_self_test
from app.storage.sql.backend import SQLBackend
from app.storage.sql.models import probe_records, probe_blobs


def test_sqlite_migrations_and_storage_contract(tmp_path: Path):
    settings = Settings(_env_file=None, storage_mode="sql", database_url=f"sqlite:///{tmp_path / 'idm.sqlite3'}", api_token="test-token-change-me-123")
    storage = SQLBackend(settings)
    try:
        storage.initialize()
        names = set(inspect(storage.engine).get_table_names())
        assert {"schema_migrations", "domains", "projects", "assets", "asset_blobs", "asset_previews",
                "annotation_sets", "annotation_revisions", "dataset_versions", "jobs",
                "storage_probe_records", "storage_probe_blobs"} <= names
        status = storage.status()
        assert status.provider == "sqlite"
        assert status.mode == "sql"
        assert status.schema_version == 1
        result = run_storage_self_test(storage)
        assert result["ok"] is True
        with storage.engine.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(probe_records)) == 0
            assert conn.scalar(select(func.count()).select_from(probe_blobs)) == 0
    finally:
        storage.close()


def test_sqlite_bootstrap_is_idempotent(tmp_path: Path):
    settings = Settings(_env_file=None, storage_mode="sql", database_url=f"sqlite:///{tmp_path / 'idm.sqlite3'}", api_token="test-token-change-me-123")
    for _ in range(2):
        storage = SQLBackend(settings)
        storage.initialize()
        assert storage.status().state == "ready"
        storage.close()
