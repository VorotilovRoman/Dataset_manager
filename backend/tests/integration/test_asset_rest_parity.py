"""One identical Stage 3 Asset HTTP contract on disposable SQLite and S3 fake.

Real PostgreSQL 17 and real SILO call the SAME helper from their existing
isolated Docker acceptance fixtures. No production backend is selected.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.support.asset_rest_parity import exercise_asset_rest_parity


@pytest.mark.parametrize("provider", ["sqlite", "s3_memory"])
def test_stage3_asset_rest_parity_sqlite_and_memory_s3(tmp_path, monkeypatch, provider):
    if provider == "sqlite":
        settings = Settings(
            _env_file=None, storage_mode="sql",
            database_url=f"sqlite:///{tmp_path / 'stage3_rest_parity.sqlite3'}",
            api_token="test-token-change-me-123",
        )
    else:
        from app import main as main_module
        from app.storage.sql import backend as sql_module

        settings = s3_settings()
        fake = MemoryS3Client()
        monkeypatch.setattr(
            main_module, "make_storage_backend",
            lambda _settings: S3Backend(settings, client=fake),
        )
        monkeypatch.setattr(
            sql_module, "SQLBackend",
            lambda *_: (_ for _ in ()).throw(AssertionError("S3 accessed SQL")),
        )
    with TestClient(create_app(settings)) as client:
        exercise_asset_rest_parity(client)
