"""Shared managed job repository contract; synthetic snapshot/artifact descriptors.

D.2 validates metadata only. Durable artifact bytes and worker are D.3.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest

from app.domain.jobs import Artifact, JobError, Snapshot, new_job

NOW = datetime(2026, 12, 4, tzinfo=timezone.utc)
LATER = NOW + timedelta(seconds=1)


def proposed(key=None, request=None):
    return new_job(uuid4(), "yolo_detect_export", key or uuid4().hex,
                   request or {"version": "fixture", "revision": 1},
                   Snapshot(uuid4(), "a"*64), NOW)


def race(a, b):
    barrier = Barrier(2)
    def run(fn):
        barrier.wait(timeout=10)
        try:
            return fn()
        except JobError as exc:
            return exc
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run, fn) for fn in (a,b)]
        return [f.result(timeout=60) for f in futures]


def exercise(factory, audits):
    repo = factory()
    initial_events = audits()
    count = len(initial_events)
    key = uuid4().hex
    a, b = proposed(key), proposed(key)
    q, same = race(lambda: repo.create_job(a), lambda: repo.create_job(b))
    assert q == same and q in (a,b)
    assert repo.find_job(q.kind,q.key_sha256)==q
    assert repo.get_job(q.id)==q
    # Diagnose absent versus duplicate events without exposing request data.
    def field(row, name):
        return row[name] if isinstance(row, dict) else getattr(row, name)
    initial_ids = {field(event, "id") for event in initial_events}
    after_create = audits()
    delta = [event for event in after_create if field(event, "id") not in initial_ids]
    assert len(after_create) == count+1, (
        f"job create audit count: before={count}, after={len(after_create)}"
    )
    assert len(delta) == 1
    assert field(delta[0], "entity_id") == str(q.id)
    assert field(delta[0], "action") == "create"
    assert repo.get_job(b.id if q.id == a.id else a.id) is None
    assert repo.list_jobs().total == 1
    print("STAGE6 D2 CREATE AUDIT PASS - one record, one audit, same returned identity", flush=True)
    with pytest.raises(JobError) as err:
        repo.create_job(proposed(key, {"version":"different"}))
    assert err.value.code=="IDEMPOTENCY_CONFLICT"
    assert len(audits())==count+1
    r, s = race(lambda: repo.transition(q.id,1,"start",NOW,total=2),
                lambda: repo.transition(q.id,1,"start",NOW,total=2))
    success = [x for x in (r,s) if not isinstance(x,JobError)]
    failures = [x for x in (r,s) if isinstance(x,JobError)]
    assert len(success)==len(failures)==1 and failures[0].code=="JOB_CONFLICT"
    running=success[0]
    assert running.revision==2 and len(audits())==count+2
    p=repo.transition(q.id,2,"progress",NOW,done=1)
    assert p.done==1 and p.progress==0.5
    repo=factory()
    assert repo.get_job(q.id)==p
    failed=repo.transition(q.id,3,"recover",LATER)
    assert failed.error_code=="JOB_INTERRUPTED" and failed.retryable
    queued=repo.transition(q.id,4,"retry",LATER)
    assert queued.attempt==2 and queued.snapshot==q.snapshot
    r=repo.transition(q.id,5,"start",LATER,total=2)
    p=repo.transition(q.id,6,"progress",LATER,done=2)
    result=repo.transition(q.id,7,"complete",LATER,artifact=Artifact(uuid4(),128,"b"*64))
    assert result.revision==8 and result.progress==1 and result.state=="completed"
    assert repo.create_job(proposed(key))==result
    assert len(audits())==count+8
    assert repo.list_jobs(state="completed").items==[result]
    q2=repo.create_job(proposed())
    repo.transition(q2.id,1,"start",NOW,total=1)
    repo.transition(q2.id,2,"cancel",NOW)
    with pytest.raises(JobError):
        repo.transition(q2.id,3,"complete",NOW,artifact=Artifact(uuid4(),128,"c"*64))
    cancelled=repo.transition(q2.id,3,"recover",LATER)
    assert cancelled.state=="cancelled"
    q3=repo.create_job(proposed())
    cancelled3=repo.transition(q3.id,1,"cancel",NOW)
    assert cancelled3.started_at is None
    repo=factory()
    assert repo.get_job(q.id)==result and repo.get_job(q2.id)==cancelled and repo.get_job(q3.id)==cancelled3
    assert repo.list_jobs(limit=1,offset=1).total==3
    assert set(x.id for x in repo.list_jobs(state="cancelled").items)=={q2.id,q3.id}
    assert len(audits())==count+14
    final_events = [event for event in audits() if field(event, "id") not in initial_ids]
    for job in (result, cancelled, cancelled3):
        events = [event for event in final_events if field(event, "entity_id") == str(job.id)]
        assert len(events) == job.revision
        assert sum(field(event, "action") == "create" for event in events) == 1
    print("STAGE6 D2 JOB LIFECYCLE PASS - concurrent idempotency and CAS, retry, cancel, reopen, exact audit",flush=True)


def exercise_sql(storage, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import select, insert, event
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.core.config import Settings
    from tests.support.stage6_corpus import exercise as golden, read
    from tests.integration.test_asset_api import API, AUTH
    from tests.integration.test_dataset_publication import _publish
    from hashlib import sha256
    from app.storage.sql.models import jobs, audit_events
    from app.storage.sql.backend import BACKEND_ROOT
    from app.storage.sql.job_repository import SQLJobRepository

    def migrate(direction, revision):
        cfg=Config(str(BACKEND_ROOT/"alembic.ini"))
        with storage.engine.begin() as conn:
            cfg.attributes["connection"]=conn
            getattr(command,direction)(cfg,revision)
    # Populate an actual 0007 schema before upgrading; never fabricate new
    # managed metadata for a legacy record without an immutable snapshot.
    migrate("upgrade","0007_dataset_publication")
    settings=Settings(_env_file=None,storage_mode="sql",auto_migrate=False,
                      database_url=storage.database_url,api_token="test-token-change-me-123")
    def api_factory():
        return TestClient(create_app(settings))
    snapshot, originals, published_url, publication_command=golden(api_factory)
    legacy_id=str(uuid4())
    old_fields=["id","kind","state","progress","result_ref","error_code","created_at","finished_at"]
    with storage.engine.begin() as conn:
        conn.execute(insert(jobs).values(id=legacy_id,kind="old-export",state="completed",
                     progress=1.0,result_ref="legacy-result",created_at=NOW,finished_at=NOW))
        before_legacy=conn.execute(select(*(jobs.c[k] for k in old_fields))).one()
    migrate("upgrade","0008_durable_jobs")
    with storage.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()=="0008_durable_jobs"
        assert conn.execute(select(*(jobs.c[k] for k in old_fields))).one()==before_legacy
        row=conn.execute(select(jobs)).one()
        assert row.job_document is None and row.job_key_sha256 is None and row.job_revision is None

    with api_factory() as api:
        for path, doc in snapshot.items():
            assert read(api,path)==doc
        for aid, raw in originals.items():
            response=api.get(f"{API}/assets/{aid}/file",headers=AUTH)
            assert response.status_code==200 and response.content==raw
            assert response.headers["X-Content-SHA256"]==sha256(raw).hexdigest()
        assert _publish(api,published_url,publication_command).json()==snapshot[published_url]

    def factory():
        repo=SQLJobRepository(storage.engine)
        repo.initialize()
        return repo
    def audits():
        with storage.engine.connect() as conn:
            return conn.execute(select(audit_events).where(audit_events.c.entity_type=="job").order_by(audit_events.c.id)).all()
    assert factory().get_job(UUID(legacy_id)) is None
    exercise(factory,audits)
    repo=factory()
    # Force failure after actual SQL DML (including audit INSERT).
    for action, target in (("create","insert into jobs"),("create","insert into audit_events"),
                           ("start","update jobs"),("start","insert into audit_events")):
        q=proposed()
        if action=="start":
            repo.create_job(q)
        old=repo.get_job(q.id)
        before=audits()
        hits=[]
        def fail(conn,cursor,statement,parameters,context,many):
            if statement.lstrip().lower().startswith(target):
                hits.append(target)
                raise RuntimeError("injected SQL job failure")
        event.listen(storage.engine,"after_cursor_execute",fail)
        try:
            with pytest.raises(RuntimeError,match="injected SQL job failure"):
                if action=="create":
                    repo.create_job(q)
                else:
                    repo.transition(q.id,1,"start",NOW,total=1)
        finally:
            event.remove(storage.engine,"after_cursor_execute",fail)
        assert hits==[target] and repo.get_job(q.id)==old and audits()==before
        if action=="create":
            assert repo.create_job(q)==q
        else:
            assert repo.transition(q.id,1,"start",NOW,total=1).state=="running"
    with pytest.raises(RuntimeError,match="Managed jobs exist"):
        migrate("downgrade","0007_dataset_publication")
    with storage.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()=="0008_durable_jobs"
        assert conn.execute(select(*(jobs.c[k] for k in old_fields)).where(jobs.c.id==legacy_id)).one()==before_legacy
        assert conn.execute(select(jobs.c.result_ref).where(jobs.c.id==legacy_id)).scalar_one()=="legacy-result"
    print("STAGE6 D2 SQL MIGRATION/ATOMICITY PASS - populated 0007 golden graph, legacy retained, four DML failures",flush=True)


def exercise_s3(storage, monkeypatch):
    from app.storage.s3.catalog_repository import S3CatalogRepository
    from app.storage.s3.job_repository import S3JobRepository
    storage.initialize()
    def factory():
        catalog=S3CatalogRepository(storage)
        catalog.initialize()
        repo=S3JobRepository(storage,catalog)
        repo.initialize()
        return repo
    def audits():
        catalog=S3CatalogRepository(storage)
        return [row for key in catalog._keys("records/audit/") if (row:=catalog._read(key))["entity_type"]=="job"]
    exercise(factory,audits)
    # Both before and after the durable SDK write, on real S3 as well as fake.
    for phase in ("intent","record","audit","delete"):
        for after in (False,True):
            repo=factory()
            q=repo.create_job(proposed())
            before=len(audits())
            sdk=repo.client
            put,delete=sdk.put_object,sdk.delete_object
            hits=[]
            suffix={"intent":"/system/jobs/transactions/","record":"/records/jobs/",
                    "audit":"/records/audit/","delete":"/system/jobs/transactions/"}[phase]
            def fail_put(**kw):
                if phase!="delete" and suffix in kw["Key"]:
                    hits.append(kw["Key"])
                    if after:
                        put(**kw)
                    raise OSError("injected job write failure")
                return put(**kw)
            def fail_delete(**kw):
                if phase=="delete" and suffix in kw["Key"]:
                    hits.append(kw["Key"])
                    if after:
                        delete(**kw)
                    raise OSError("injected job delete failure")
                return delete(**kw)
            with monkeypatch.context() as patch:
                patch.setattr(sdk,"put_object",fail_put)
                patch.setattr(sdk,"delete_object",fail_delete)
                with pytest.raises(JobError) as exc:
                    repo.transition(q.id,1,"start",NOW,total=1)
                assert exc.value.status==503 and len(hits)==1
            with pytest.raises(JobError):
                repo.get_job(q.id)
            reopened=factory()
            committed=phase!="intent" or after
            actual=reopened.get_job(q.id)
            assert actual.state==("running" if committed else "queued")
            assert actual.revision==(2 if committed else 1)
            assert len(audits())==before+int(committed)
            assert not reopened._keys("system/jobs/transactions/")
            print(f"STAGE6 D2 SDK FAULT PASS {phase} after={after} committed={committed}",flush=True)
