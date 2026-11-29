"""N+1 regression on migrated, disposable SQLite (Stage 2.8-B)."""
import pytest

from app.core.config import Settings
from app.storage.sql.backend import SQLBackend
from tests.support.catalog_query_budget import assert_catalog_query_budget


@pytest.mark.parametrize("size", [1, 20, 100])
def test_sqlite_catalog_pagination_uses_bounded_queries(tmp_path, size):
    storage = SQLBackend(Settings(
        _env_file=None, storage_mode="sql",
        database_url=f"sqlite:///{tmp_path / 'query_budget.sqlite3'}",
        api_token="test-only-query-budget-token",
    ))
    try:
        storage.initialize()  # Real Alembic migrations; no create_all shortcut.
        assert_catalog_query_budget(storage.engine, size)
    finally:
        storage.close()
