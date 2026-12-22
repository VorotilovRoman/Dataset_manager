from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.domain.jobs import (
    Artifact, JobError, Snapshot, acknowledge_cancel, advance, complete, fail,
    idempotency_digest, matching_request, new_job, recover_interrupted,
    request_cancel, request_digest, retry, start,
)

NOW = datetime(2026, 12, 4, tzinfo=timezone.utc)
LATER = NOW + timedelta(seconds=1)


def queued():
    return new_job(uuid4(), "yolo_detect_export", "owner-key", {"version": "v1", "revision": 3},
                   Snapshot(uuid4(), "a"*64), NOW)


def artifact():
    return Artifact(uuid4(), 128, "b"*64)


def test_job_complete_and_cas():
    q = queued()
    running = start(q, 1, NOW, 10)
    assert q.state == "queued" and running.revision == 2
    with pytest.raises(JobError, match="revision or state"):
        advance(running, 1, NOW, 1)
    with pytest.raises(JobError):
        complete(running, 2, NOW, artifact())
    p = advance(running, 2, LATER, 10)
    done = complete(p, 3, LATER, artifact())
    assert done.state == "completed" and done.progress == 1 and done.revision == 4
    assert done.snapshot == q.snapshot and done.finished_at == LATER
    for operation in (lambda: retry(done, 4, LATER), lambda: request_cancel(done, 4, LATER)):
        with pytest.raises(JobError):
            operation()
    assert recover_interrupted(done, LATER) is done


def test_job_cancel_queue_and_running_race():
    q = queued()
    cancelled = request_cancel(q, 1, NOW)
    assert cancelled.state == "cancelled" and cancelled.started_at is None
    r = start(q, 1, NOW, 1)
    p = advance(r, 2, NOW, 1)
    c = request_cancel(p, 3, LATER)
    assert c.state == "running" and c.cancel_requested
    with pytest.raises(JobError):
        complete(c, 3, LATER, artifact())
    with pytest.raises(JobError):
        complete(c, 4, LATER, artifact())
    assert acknowledge_cancel(c, 4, LATER).state == "cancelled"
    assert recover_interrupted(c, LATER).state == "cancelled"
    with pytest.raises(JobError):
        acknowledge_cancel(p, 3, LATER)


def test_job_restart_and_retry_frozen_input():
    q = queued()
    assert recover_interrupted(q, NOW) is q
    r = start(q, 1, NOW, 100)
    p = advance(r, 2, NOW, 25)
    failed = recover_interrupted(p, LATER)
    assert failed.state == "failed" and failed.error_code == "JOB_INTERRUPTED"
    assert failed.retryable and failed.done == 25 and failed.artifact is None
    again = retry(failed, 4, LATER)
    assert again.state == "queued" and again.attempt == 2 and again.revision == 5
    assert again.id == q.id and again.snapshot == q.snapshot
    assert again.request_sha256 == q.request_sha256 and again.key_sha256 == q.key_sha256
    assert again.done == 0 and again.total is None and again.finished_at is None
    bad = fail(start(again, 5, LATER, 1), 6, LATER, "JOB_INVALID_INPUT", retryable=False)
    with pytest.raises(JobError):
        retry(bad, 7, LATER)


def test_job_idempotency_normalized_request():
    q = queued()
    assert matching_request(q, q.kind, "owner-key", {"revision": 3, "version": "v1"})
    assert not matching_request(q, q.kind, "another-key", {"revision": 3, "version": "v1"})
    with pytest.raises(JobError) as err:
        matching_request(q, q.kind, "owner-key", {"revision": 4, "version": "v1"})
    assert (err.value.status, err.value.code) == (409, "IDEMPOTENCY_CONFLICT")
    assert request_digest(q.kind, {"a": 1, "b": 2}) == request_digest(q.kind, {"b": 2, "a": 1})
    for key in ("", "a b", "x"*129, "x\n", "ключ"):
        with pytest.raises(JobError):
            idempotency_digest(key)
    with pytest.raises(JobError):
        request_digest(q.kind, {"bad": float("nan")})


def test_job_progress_and_invalid_persisted_record():
    q = queued()
    r = start(q, 1, NOW, 2)
    p = advance(r, 2, NOW, 1)
    for bad in (0, 3, True):
        with pytest.raises(JobError):
            advance(p, 3, NOW, bad)
    with pytest.raises(JobError):
        advance(p, 3, NOW-timedelta(seconds=1), 2)
    with pytest.raises(JobError):
        replace(q, revision=True)
    with pytest.raises(JobError):
        replace(q, state="completed")
    with pytest.raises(JobError):
        replace(q, created_at=NOW.replace(tzinfo=None))
    with pytest.raises(JobError):
        fail(r, 2, NOW, "raw exception /unsafe/path", retryable=True)
    with pytest.raises(JobError):
        Artifact(uuid4(), 0, "a"*64)
    with pytest.raises(JobError):
        Snapshot(uuid4(), "invalid")
    zero = start(q, 1, NOW, 0)
    assert complete(zero, 2, NOW, artifact()).progress == 1


@pytest.mark.parametrize("kind, code", [
    (None, "JOB_NO_PINNED_ANNOTATIONS"),
    ("classification", "JOB_NO_DETECTION_ANNOTATIONS"),
    ("detection", "JOB_NO_SUPPORTED_IMAGES"),
])
def test_empty_export_persists_specific_reason(kind, code):
    from io import BytesIO
    from app.jobs.yolo_export import YoloExport
    skipped = {"original": {}, "annotation_revision_id": None, "asset_id": "a"}
    items = [skipped]
    if kind:
        items.append(dict(asset_id="b", annotation_revision_id="r", task_kind=kind,
                          original={"mime_type": "image/tiff"}))
    doc = dict(policy={}, classes_snapshot=[], items=items, validation_warnings=[])
    running = start(queued(), 1, NOW, len(items))
    with pytest.raises(JobError) as exc:
        YoloExport(None).run((doc, "hash"), BytesIO(), lambda *_: None)
    assert fail(running, running.revision, LATER, exc.value.code, retryable=False).error_code == code
