import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.storage.factory import make_storage_backend


def test_s3_missing_credentials_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, storage_mode="s3", s3_access_key=None, s3_secret_key=None, api_token="test-token-change-me-123")


def test_unknown_storage_mode_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, storage_mode="hybrid", api_token="test-token-change-me-123")


def test_sql_storage_factory(tmp_path):
    settings = Settings(_env_file=None, storage_mode="sql", database_url=f"sqlite:///{tmp_path / 'factory.sqlite3'}", api_token="test-token-change-me-123")
    storage = make_storage_backend(settings)
    try:
        assert type(storage).__name__ == "SQLBackend"
    finally:
        storage.close()
