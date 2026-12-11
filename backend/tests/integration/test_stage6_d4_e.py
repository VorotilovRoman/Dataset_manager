from app.core.config import Settings
from app.storage.s3.backend import S3Backend
from app.storage.s3.dataset_layout import activate_empty
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.support.stage6_yolo_export import exercise_export
from tests.support.stage6_jobs_sql_fault import exercise_sql_completion


def test_stage6_sqlite_export_and_completion(tmp_path):
    settings = Settings(_env_file=None, storage_mode="sql", auto_migrate=True,
        database_url=f"sqlite:///{tmp_path / 'export.sqlite3'}", api_token="test-token-change-me-123")
    exercise_export(settings)
    exercise_sql_completion(settings)


def test_stage6_fake_s3_export(monkeypatch):
    settings = s3_settings()
    fake = MemoryS3Client()
    monkeypatch.setattr("app.main.make_storage_backend", lambda current: S3Backend(current, client=fake))
    storage = S3Backend(settings, client=fake)
    try:
        storage.initialize()
        assert activate_empty(storage)["schema_version"] == 2
    finally:
        storage.close()
    exercise_export(settings)
