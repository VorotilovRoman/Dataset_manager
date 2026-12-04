from uuid import uuid4
import pytest

from app.core.config import Settings
from app.storage.sql.backend import SQLBackend
from app.storage.s3.backend import S3Backend
from app.storage.s3.catalog_repository import S3CatalogRepository
from app.storage.s3.job_repository import S3JobRepository, pack, MAX_RECORD
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.support.stage6_jobs import exercise_sql, exercise_s3, proposed
from app.jobs.records import encode


def test_stage6_sqlite_jobs(tmp_path, monkeypatch):
    storage=SQLBackend(Settings(_env_file=None,storage_mode="sql",
        database_url=f"sqlite:///{tmp_path / 'jobs.sqlite3'}",api_token="test-token-change-me-123"))
    try:
        exercise_sql(storage,monkeypatch)
    finally:
        storage.close()


def test_stage6_fake_s3_jobs(monkeypatch):
    storage=S3Backend(s3_settings(),client=MemoryS3Client())
    exercise_s3(storage,monkeypatch)


def test_stage6_s3_job_corruption_and_cross_domain_guard():
    fake=MemoryS3Client()
    storage=S3Backend(s3_settings(),client=fake)
    storage.initialize()
    catalog=S3CatalogRepository(storage)
    catalog.initialize()
    repo=S3JobRepository(storage,catalog)
    repo.initialize()
    q=repo.create_job(proposed())
    k=repo._job_key(q.id)
    original=fake.objects[k]
    fake.objects[k]=b'{"schema_version":1,"schema_version":1}'
    before=dict(fake.objects)
    with pytest.raises(ValueError):
        S3JobRepository(storage,catalog).initialize()
    assert fake.objects==before
    fake.objects[k]=original
    # Reject two pending writes across domains BEFORE attempting replay.
    for suffix in ("system/jobs/transactions/","system/datasets/transactions-v2/"):
        fake.objects[storage.prefix+"/"+suffix+str(uuid4())+".json"]=b"{}"
    before=dict(fake.objects)
    with pytest.raises(RuntimeError,match="Multiple pending"):
        S3CatalogRepository(storage).initialize()
    assert fake.objects==before
