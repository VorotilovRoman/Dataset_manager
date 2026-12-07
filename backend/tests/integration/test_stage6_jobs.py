from uuid import uuid4
import pytest

from app.core.config import Settings
from app.storage.sql.backend import SQLBackend
from app.storage.s3.backend import S3Backend
from app.storage.s3.catalog_repository import S3CatalogRepository
from app.storage.s3.job_repository import S3JobRepository
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.support.stage6_jobs import exercise_sql, exercise_s3, proposed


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


def test_stage6_s3_jobs_lifespan_recovery(monkeypatch):
    from tests.integration.test_s3_asset_api import s3_client
    from tests.integration.test_asset_api import API
    from tests.support.stage6_jobs import NOW
    from app.domain.jobs import JobError

    fake=MemoryS3Client()
    with s3_client(monkeypatch,fake) as api:
        repo=api.app.state.jobs
        q=repo.create_job(proposed())
        put=fake.put_object
        def fail(**kwargs):
            if "/records/jobs/" in kwargs["Key"]:
                raise OSError("interrupted job record")
            return put(**kwargs)
        with monkeypatch.context() as patch:
            patch.setattr(fake,"put_object",fail)
            with pytest.raises(JobError) as error:
                repo.transition(q.id,1,"start",NOW,total=1)
            assert error.value.status==503
        assert api.get(API+"/health/ready").status_code==503
    # Repository replay must restore the committed start before the executor
    # applies its separate conservative interrupted-job recovery policy.
    from app.jobs.executor import JobExecutor
    original_recover = JobExecutor.recover
    replayed = []
    def observe_recover(executor):
        job = executor.repo.get_job(q.id)
        assert job.state == "running" and job.revision == q.revision + 1
        assert job.total == 1
        assert not executor.repo._keys("system/jobs/transactions/")
        replayed.append(job)
        return original_recover(executor)

    with monkeypatch.context() as patch:
        patch.setattr(JobExecutor, "recover", observe_recover)
        with s3_client(monkeypatch,fake) as api:
            assert api.get(API+"/health/ready").status_code==200
            job = api.app.state.jobs.get_job(q.id)
            assert len(replayed) == 1
            assert job.state == "failed" and job.revision == q.revision + 2
            assert job.error_code == "JOB_INTERRUPTED" and job.retryable is True
            assert not api.app.state.jobs._keys("system/jobs/transactions/")
