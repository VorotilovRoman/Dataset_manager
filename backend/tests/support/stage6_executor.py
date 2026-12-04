"""Shared executor acceptance, trusted synthetic handlers, real persistent stores."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID
from hashlib import sha256
from io import BytesIO
from threading import Event
from time import monotonic, sleep

import pytest

from app.domain.jobs import JobError
from app.jobs.blobs import LIMITS
from app.jobs import executor as executor_module
from app.jobs.executor import JobExecutor

KIND = "yolo_detect_export"


class Echo:
    def prepare(self, stream):
        return 2, stream.read()

    def run(self, plan, output, checkpoint):
        output.write(plan)
        checkpoint(1)
        output.write(b"!")
        checkpoint(2)


class Paused(Echo):
    def __init__(self):
        self.entered, self.release = Event(), Event()

    def run(self, plan, output, checkpoint):
        output.write(plan)
        checkpoint(1)
        self.entered.set()
        if not self.release.wait(15):
            raise RuntimeError("fixture timeout")
        checkpoint()
        output.write(b"!")
        checkpoint(2)


def wait_state(repo, job_id, state):
    deadline = monotonic()+15
    while monotonic()<deadline:
        job = repo.get_job(job_id)
        if job.state == state:
            return job
        sleep(0.05)
    pytest.fail("Job did not reach expected state: "+state)


def exercise(factory, monkeypatch):
    repo, blobs = factory()
    worker = JobExecutor(repo, blobs, {KIND: Echo()}, max_queue=2)
    worker.recover()
    captures = []
    source = [b"original"]

    @contextmanager
    def capture():
        captures.append(source[0])
        yield BytesIO(source[0])

    q = worker.submit(KIND, "one", {"revision": 1}, capture)
    source[0] = b"changed"
    assert worker.submit(KIND, "one", {"revision": 1}, capture) == q
    assert captures == [b"original"]
    with pytest.raises(JobError) as e:
        worker.submit(KIND, "one", {"revision": 2}, capture)
    assert e.value.code == "IDEMPOTENCY_CONFLICT"
    q2 = worker.submit(KIND, "two", {}, capture)
    with pytest.raises(JobError) as e:
        worker.submit(KIND, "three", {}, capture)
    assert e.value.status == 429 and captures == [b"original", b"changed"]
    assert worker.submit(KIND, "two", {}, capture) == q2
    with pytest.raises(JobError):
        with worker.artifact(q.id):
            pytest.fail("Queued job exposed artifact")
    worker.cancel(q2.id, q2.revision)
    # Snapshot write error must leave no accepted job.
    with monkeypatch.context() as patch:
        def fail(*args):
            raise JobError(503, "JOB_STORAGE_UNAVAILABLE", "fixture")
        patch.setattr(blobs, "_persist", fail)
        with pytest.raises(JobError):
            worker.submit(KIND, "snapshot-fault", {}, capture)
    assert repo.list_jobs().total == 2
    assert worker.run_once() and not worker.run_once()
    done = repo.get_job(q.id)
    assert done.state == "completed" and done.done == 2 and done.revision == 5
    assert done.artifact.sha256 == sha256(b"original!").hexdigest()
    with worker.artifact(q.id) as (ref, stream):
        assert stream.read() == b"original!" and ref == done.artifact
    assert worker.close()

    # Reopen persistent repo/blob adapters; exact artifact and idempotency
    # remain available without reading mutable external input.
    repo, blobs = factory()
    paused = Paused()
    worker = JobExecutor(repo, blobs, {KIND: paused}, max_queue=2)
    worker.recover()
    with worker.artifact(q.id) as (_, stream):
        assert stream.read() == b"original!"
    assert worker.submit(KIND, "one", {"revision": 1}, capture) == done
    source[0] = b"cancel me"
    cancel = worker.submit(KIND, "cancel-running", {}, capture)
    worker.start()
    try:
        assert paused.entered.wait(15)
        running = repo.get_job(cancel.id)
        assert running.state == "running" and running.done == 1
        with pytest.raises(JobError):
            worker.run_once()
        with pytest.raises(JobError):
            worker.cancel(cancel.id, 1)
        requested = worker.cancel(cancel.id, running.revision)
        assert requested.cancel_requested
        paused.release.set()
        cancelled = wait_state(repo, cancel.id, "cancelled")
        assert cancelled.artifact is None
    finally:
        paused.release.set()
        assert worker.close()

    # Recover a committed running record after process loss. The input
    # remains frozen across retries; an orphan result is never inferred.
    repo, blobs = factory()
    worker = JobExecutor(repo, blobs, {KIND: Echo()}, max_queue=2)
    worker.recover()
    source[0] = b"before crash"
    crash = worker.submit(KIND, "crash", {}, capture)
    running = repo.transition(crash.id, crash.revision, "start", crash.updated_at, total=2)
    orphan = blobs.save("artifact", BytesIO(b"unbound"))
    assert orphan is not None and running.artifact is None
    assert worker.close()
    repo, blobs = factory()
    worker = JobExecutor(repo, blobs, {KIND: Echo()}, max_queue=2)
    worker.recover()
    failed = repo.get_job(crash.id)
    assert failed.state == "failed" and failed.error_code == "JOB_INTERRUPTED" and failed.retryable
    source[0] = b"after crash"
    retry = worker.retry(crash.id, failed.revision)
    assert retry.snapshot == crash.snapshot and retry.attempt == 2
    assert worker.run_once()
    with worker.artifact(crash.id) as (_, stream):
        assert stream.read() == b"before crash!"
    # Fail before durable result descriptor: completion must not occur.
    fault = worker.submit(KIND, "artifact-fault", {}, capture)
    original_save = blobs.save
    with monkeypatch.context() as patch:
        def fail_result(kind, stream):
            if kind == "artifact":
                raise JobError(503, "JOB_ARTIFACT_INVALID", "fixture")
            return original_save(kind, stream)
        patch.setattr(blobs, "save", fail_result)
        assert worker.run_once()
    assert repo.get_job(fault.id).state == "failed" and repo.get_job(fault.id).artifact is None
    # Bound handler output before provider persistence.
    cap = worker.submit(KIND, "output-limit", {}, capture)
    with monkeypatch.context() as patch:
        patch.setitem(LIMITS, "artifact", 2)
        assert worker.run_once()
    limited = repo.get_job(cap.id)
    assert limited.state == "failed" and limited.error_code == "JOB_RESOURCE_LIMIT"
    assert worker.close()

    # Cooperative shutdown while running, then reopen and retry.
    repo, blobs = factory()
    paused = Paused()
    worker = JobExecutor(repo, blobs, {KIND: paused}, max_queue=2)
    worker.recover()
    stop = worker.submit(KIND, "shutdown", {}, capture)
    worker.start()
    try:
        assert paused.entered.wait(15)
        assert not worker.close(timeout=0)
    finally:
        paused.release.set()
        assert worker.close()
    repo, blobs = factory()
    worker = JobExecutor(repo, blobs, {KIND: Echo()}, max_queue=2)
    worker.recover()
    interrupted = repo.get_job(stop.id)
    assert interrupted.state == "failed" and interrupted.error_code == "JOB_INTERRUPTED"
    assert interrupted.artifact is None
    worker.retry(stop.id, interrupted.revision)
    assert worker.run_once() and repo.get_job(stop.id).state == "completed"
    assert worker.close()

    # Simulate an uncertain completion acknowledgement after a real commit.
    # A worker must stop rather than issue an erroneous second transition.
    repo, blobs = factory()
    fixed = max(datetime.now(timezone.utc), repo.list_jobs(limit=1).items[0].created_at)
    worker = JobExecutor(repo, blobs, {KIND: Echo()}, max_queue=2, clock=lambda: fixed)
    worker.recover()
    # Explicitly reproduce coarse-clock ties and reverse lexical UUID order.
    # No sleeps or assumptions about host clock resolution.
    ids = iter((UUID("ffffffff-ffff-4fff-bfff-ffffffffffff"),
                UUID("00000000-0000-4000-8000-000000000001")))
    with monkeypatch.context() as patch:
        patch.setattr(executor_module, "uuid4", lambda: next(ids))
        uncertain = worker.submit(KIND, "lost-completion-response", {}, capture)
        queued = worker.submit(KIND, "queued-across-restart", {}, capture)
    assert str(uncertain.id) > str(queued.id)
    assert queued.created_at == uncertain.created_at + timedelta(microseconds=1)
    # Reopen before execution with a backward clock; durable order must win.
    assert worker.close()
    repo, blobs = factory()
    worker = JobExecutor(repo, blobs, {KIND: Echo()}, max_queue=2,
                         clock=lambda: fixed-timedelta(seconds=1))
    worker.recover()
    completed_ids = []
    transition = repo.transition
    def lost(job_id, revision, action, now, **params):
        result = transition(job_id, revision, action, now, **params)
        if action == "complete":
            completed_ids.append(job_id)
            raise JobError(503, "JOB_STORAGE_UNAVAILABLE", "fixture")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(repo, "transition", lost)
        with pytest.raises(JobError) as error:
            worker.run_once()
        assert error.value.status == 503
        assert completed_ids == [uncertain.id]
        with pytest.raises(JobError):
            worker.run_once()
    assert worker.close()
    repo, blobs = factory()
    worker = JobExecutor(repo, blobs, {KIND: Echo()}, max_queue=2,
                         clock=lambda: fixed-timedelta(seconds=2))
    worker.recover()
    assert repo.get_job(uncertain.id).state == "completed"
    assert repo.get_job(queued.id) == queued
    with worker.artifact(uncertain.id) as (_, stream):
        assert stream.read() == source[0]+b"!"
    # The durable maximum must survive restart, including terminal jobs.
    next_job = worker.submit(KIND, "backward-clock-admission", {}, capture)
    assert next_job.created_at == queued.created_at + timedelta(microseconds=1)
    assert worker.run_once() and repo.get_job(queued.id).state == "completed"
    assert repo.get_job(next_job.id) == next_job
    assert worker.run_once() and repo.get_job(next_job.id).state == "completed"
    assert worker.close()
    print("STAGE6 D3.2 FIFO PASS - fixed clock, reverse UUID, backward clock, restart", flush=True)
    print("STAGE6 D3.2 EXECUTOR PASS - frozen input, queue bound, cancel, restart, retry, verified result, shutdown", flush=True)


def exercise_sql(storage, monkeypatch):
    from app.storage.sql.job_repository import SQLJobRepository
    from app.storage.sql.job_blobs import SQLJobBlobStore
    storage.initialize()
    def factory():
        repo = SQLJobRepository(storage.engine)
        repo.initialize()
        return repo, SQLJobBlobStore(storage.engine)
    exercise(factory, monkeypatch)


def exercise_s3(storage, monkeypatch):
    from app.storage.s3.catalog_repository import S3CatalogRepository
    from app.storage.s3.job_repository import S3JobRepository
    from app.storage.s3.job_blobs import S3JobBlobStore
    storage.initialize()
    def factory():
        catalog = S3CatalogRepository(storage)
        catalog.initialize()
        repo = S3JobRepository(storage, catalog)
        repo.initialize()
        return repo, S3JobBlobStore(storage)
    exercise(factory, monkeypatch)
