from app.core.config import Settings
from app.storage.sql.backend import SQLBackend
from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.support.stage6_job_blobs import exercise_sql, exercise_s3


def test_stage6_sqlite_job_blobs(tmp_path, monkeypatch):
    storage = SQLBackend(Settings(_env_file=None, storage_mode="sql",
        database_url=f"sqlite:///{tmp_path / 'job_blobs.sqlite3'}", api_token="test-token-change-me-123"))
    try:
        exercise_sql(storage, monkeypatch)
    finally:
        storage.close()


def test_stage6_fake_s3_job_blobs(monkeypatch):
    storage = S3Backend(s3_settings(), client=MemoryS3Client())
    exercise_s3(storage, monkeypatch, large=False)
