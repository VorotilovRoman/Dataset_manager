"""Shared byte contract on actual SQL/S3 storage; no worker or public API."""
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from uuid import uuid4

import pytest

from app.domain.jobs import JobError
from app.jobs.blobs import CHUNK, LIMITS


class Pattern:
    """Deterministic stream, never allocate the complete large artifact."""
    def __init__(self, size):
        self.remaining = size
        self.index = 0
        self.digest = sha256()

    def read(self, count):
        assert 0 < count <= CHUNK
        size = min(count, self.remaining)
        self.remaining -= size
        block = bytes([self.index % 251]) * size
        self.index += 1
        self.digest.update(block)
        return block


def checked(store, kind, ref, expected=None):
    digest = sha256()
    size = 0
    with store.open_verified(kind, ref) as stream:
        while block := stream.read(CHUNK):
            digest.update(block)
            size += len(block)
            if expected is not None:
                assert block == expected
    assert digest.hexdigest() == ref.sha256
    if kind == "artifact":
        assert size == ref.byte_size
    return size


def refuses(store, kind, ref):
    with pytest.raises(JobError) as error:
        with store.open_verified(kind, ref):
            pytest.fail("Unverified bytes exposed")
    assert error.value.code == "JOB_ARTIFACT_INVALID"


def exercise(factory, monkeypatch, *, large):
    store = factory()
    raw = b'{"fixture":"frozen snapshot"}'
    snap = store.save("snapshot", BytesIO(raw))
    assert snap.sha256 == sha256(raw).hexdigest()
    size = 128 * 1024 * 1024 + 1 if large else 2 * CHUNK + 1
    source = Pattern(size)
    artifact = store.save("artifact", source)
    assert artifact.byte_size == size and artifact.sha256 == source.digest.hexdigest()
    assert source.remaining == 0
    store = factory()
    assert checked(store, "snapshot", snap, raw) == len(raw)
    assert checked(store, "artifact", artifact) == size
    refuses(store, "snapshot", replace(snap, id=uuid4()))
    refuses(store, "snapshot", replace(snap, sha256="0"*64))
    refuses(store, "artifact", replace(artifact, byte_size=size+1))
    refuses(store, "artifact", snap)
    # The small patched cap exercises rejection before any provider write.
    with monkeypatch.context() as patch:
        patch.setitem(LIMITS, "snapshot", 8)
        with monkeypatch.context() as guard:
            def no_persist(*args):
                pytest.fail("Invalid size reached provider persistence")
            guard.setattr(store, "_persist", no_persist)
            for bad in (b"", b"123456789"):
                with pytest.raises(JobError) as error:
                    store.save("snapshot", BytesIO(bad))
                assert error.value.code == "JOB_RESOURCE_LIMIT"
        exact = store.save("snapshot", BytesIO(b"12345678"))
        assert checked(store, "snapshot", exact, b"12345678") == 8
    print(f"STAGE6 D3 BLOBS PASS size={size} sha256={artifact.sha256}", flush=True)
    return snap, artifact


def exercise_sql(storage, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import select, update, event, func
    from app.storage.sql.backend import BACKEND_ROOT
    from app.storage.sql.models import job_blobs, job_blob_chunks
    from app.storage.sql.job_blobs import SQLJobBlobStore
    from app.storage.sql.job_repository import SQLJobRepository
    from tests.support.stage6_jobs import proposed

    def migrate(direction, revision):
        cfg = Config(str(BACKEND_ROOT/"alembic.ini"))
        with storage.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            getattr(command, direction)(cfg, revision)

    migrate("upgrade", "0008_durable_jobs")
    repo = SQLJobRepository(storage.engine)
    repo.initialize()
    old = repo.create_job(proposed())
    migrate("upgrade", "0009_job_blobs")
    assert repo.get_job(old.id) == old
    def factory():
        return SQLJobBlobStore(storage.engine)
    snap, artifact = exercise(factory, monkeypatch, large=True)
    store = factory()
    criteria = (job_blob_chunks.c.blob_id == str(snap.id)) & (job_blob_chunks.c.part == 0)
    with storage.engine.begin() as conn:
        original = conn.scalar(select(job_blob_chunks.c.data).where(criteria))
        conn.execute(update(job_blob_chunks).where(criteria).values(data=b"X"+original[1:]))
    refuses(store, "snapshot", snap)
    with storage.engine.begin() as conn:
        conn.execute(update(job_blob_chunks).where(criteria).values(data=original))
    assert checked(store, "snapshot", snap) == len(original)

    def counts():
        with storage.engine.connect() as conn:
            return tuple(conn.scalar(select(func.count()).select_from(t))
                         for t in (job_blobs, job_blob_chunks))

    for table in ("job_blobs", "job_blob_chunks"):
        before = counts()
        hits = []
        def fail(conn, cursor, statement, parameters, context, many):
            if statement.lower().lstrip().startswith("insert into "+table+" "):
                hits.append(table)
                raise RuntimeError("injected blob DML failure")
        event.listen(storage.engine, "after_cursor_execute", fail)
        try:
            with pytest.raises(RuntimeError, match="injected blob"):
                store.save("snapshot", BytesIO(b"not committed"))
        finally:
            event.remove(storage.engine, "after_cursor_execute", fail)
        assert hits == [table] and counts() == before
    with pytest.raises(RuntimeError, match="Job blobs exist"):
        migrate("downgrade", "0008_durable_jobs")
    with storage.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one() == "0009_job_blobs"
    assert repo.get_job(old.id) == old
    assert checked(factory(), "artifact", artifact) == artifact.byte_size
    print("STAGE6 D3 SQL BLOBS PASS - additive migration, corruption refusal, rollback, retained metadata", flush=True)


def exercise_s3(storage, monkeypatch, *, large):
    from app.storage.s3.job_blobs import S3JobBlobStore
    storage.initialize()
    def factory():
        return S3JobBlobStore(storage)
    snap, artifact = exercise(factory, monkeypatch, large=large)
    store = factory()
    sdk = storage.client
    key = store.stem("snapshot", snap.id)+"00000000.bin"

    def raw(name):
        body = sdk.get_object(Bucket=storage.bucket, Key=name)["Body"]
        try:
            return body.read()
        finally:
            body.close()

    original = raw(key)
    sdk.delete_object(Bucket=storage.bucket, Key=key)
    refuses(store, "snapshot", snap)
    sdk.put_object(Bucket=storage.bucket, Key=key, Body=original)
    sdk.put_object(Bucket=storage.bucket, Key=key, Body=b"X"+original[1:])
    refuses(store, "snapshot", snap)
    sdk.put_object(Bucket=storage.bucket, Key=key, Body=original)
    assert checked(store, "snapshot", snap) == len(original)
    extra = store.stem("snapshot", snap.id)+"unexpected.bin"
    sdk.put_object(Bucket=storage.bucket, Key=extra, Body=b"x")
    refuses(store, "snapshot", snap)
    sdk.delete_object(Bucket=storage.bucket, Key=extra)

    for phase in ("chunk", "manifest"):
        for after in (False, True):
            put = sdk.put_object
            hits = []
            def fail(**kwargs):
                name = kwargs["Key"]
                if ("/blobs/jobs/" in name and
                        (name.endswith(".bin") if phase == "chunk" else name.endswith("manifest.json"))):
                    hits.append(name)
                    if after:
                        put(**kwargs)
                    raise OSError("injected blob SDK fault")
                return put(**kwargs)
            with monkeypatch.context() as patch:
                patch.setattr(sdk, "put_object", fail)
                with pytest.raises(JobError) as error:
                    store.save("snapshot", BytesIO(b"not returned"))
                assert error.value.status == 503
            assert len(hits) == 1
            # An uncertain immutable write may leave bytes, but cannot return a
            # descriptor for binding. Existing committed data remains intact.
            assert raw(key) == original
            print(f"STAGE6 D3 BLOB SDK FAULT PASS {phase} after={after}", flush=True)
    assert checked(factory(), "artifact", artifact) == artifact.byte_size
    print("STAGE6 D3 S3 BLOBS PASS - corruption and extra key refusal, four SDK faults", flush=True)
