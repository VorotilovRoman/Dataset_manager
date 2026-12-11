from app.core.config import Settings
from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.support.stage6_jobs_api import exercise_api


def test_stage6_sqlite_jobs_api(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, storage_mode="sql", auto_migrate=True,
        database_url=f"sqlite:///{tmp_path / 'jobs-api.sqlite3'}", api_token="test-token-change-me-123")
    exercise_api(settings, monkeypatch)


def test_stage6_fake_s3_jobs_api(monkeypatch):
    settings = s3_settings()
    fake = MemoryS3Client()
    monkeypatch.setattr("app.main.make_storage_backend", lambda current: S3Backend(current, client=fake))
    exercise_api(settings, monkeypatch)
