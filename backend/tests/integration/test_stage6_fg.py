from app.core.config import Settings
from app.storage.sql.backend import SQLBackend
from app.storage.s3.backend import S3Backend
from app.storage.s3.dataset_layout import activate_empty
from tests.contract.test_s3_storage import MemoryS3Client,s3_settings
from tests.support.stage6_fg import exercise_fg


def test_stage6_sqlite_fg(tmp_path,monkeypatch):
    settings=Settings(_env_file=None,storage_mode="sql",auto_migrate=True,
                      database_url=f"sqlite:///{tmp_path/'fg.sqlite3'}",api_token="test-token-change-me-123")
    exercise_fg(settings,lambda:SQLBackend(settings),tmp_path,monkeypatch,large=True)


def test_stage6_fake_s3_fg(tmp_path,monkeypatch):
    settings=s3_settings()
    fake=MemoryS3Client()
    def factory():
        return S3Backend(settings,client=fake)
    monkeypatch.setattr("app.main.make_storage_backend",lambda current:factory())
    storage=factory()
    try:
        storage.initialize()
        assert activate_empty(storage)["schema_version"]==2
    finally:
        storage.close()
    exercise_fg(settings,factory,tmp_path,monkeypatch,large=False)
