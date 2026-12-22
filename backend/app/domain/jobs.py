"""Provider-neutral durable job lifecycle (Stage6-D.1).

No storage I/O or worker side effects. A repository must persist each
transition with compare-and-swap and append the corresponding audit event
atomically, or recover the transaction before serving further requests.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from hashlib import sha256
import json
import re
from typing import Literal
from uuid import UUID

JobKind = Literal["yolo_detect_export", "integrity_check"]
JobState = Literal["queued", "running", "completed", "failed", "cancelled"]
KINDS = ("yolo_detect_export", "integrity_check")
STATES = ("queued", "running", "completed", "failed", "cancelled")
TERMINAL = ("completed", "failed", "cancelled")
MAX_COUNTER = 2**63 - 1
ERROR_CODES = frozenset({
    "JOB_INTERRUPTED", "JOB_STORAGE_UNAVAILABLE", "JOB_INVALID_INPUT",
    "JOB_INTEGRITY_FAILED", "JOB_ARTIFACT_INVALID", "JOB_INTERNAL_ERROR",
    "JOB_NO_PINNED_ANNOTATIONS", "JOB_NO_DETECTION_ANNOTATIONS", "JOB_NO_SUPPORTED_IMAGES",
    "JOB_RESOURCE_LIMIT", "JOB_SNAPSHOT_CHANGED",
})


class JobError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.details: dict = {}


def _invalid():
    return JobError(422, "INVALID_JOB", "Invalid job data")


def _conflict():
    return JobError(409, "JOB_CONFLICT", "Job revision or state does not permit the operation")


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _counter(value, minimum=0):
    return type(value) is int and minimum <= value <= MAX_COUNTER


def _utc(value):
    return isinstance(value, datetime) and value.utcoffset() == timedelta(0)


def request_digest(kind: JobKind, normalized_request: dict) -> str:
    """Hash validated, normalized caller intent; never include a random snapshot ID.

    First acceptance freezes the input separately. Repeated acceptance must
    compare this digest BEFORE capturing a new snapshot. Callers supply only
    validated public request fields, not auth tokens, local paths or secrets.
    """
    if kind not in KINDS or not isinstance(normalized_request, dict):
        raise _invalid()
    try:
        raw = json.dumps({"kind": kind, "request": normalized_request},
                         sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                         allow_nan=False).encode("ascii")
    except (TypeError, ValueError, OverflowError) as exc:
        raise _invalid() from exc
    return sha256(b"idm-job-request-v1\0" + raw).hexdigest()


def idempotency_digest(key: str) -> str:
    """Store a digest rather than exposing caller-controlled key text."""
    if not isinstance(key, str) or re.fullmatch(r"[!-~]{1,128}", key) is None:
        raise JobError(422, "INVALID_IDEMPOTENCY_KEY", "Expected 1–128 printable ASCII characters")
    return sha256(b"idm-job-idempotency-v1\0" + key.encode("ascii")).hexdigest()


@dataclass(frozen=True, slots=True)
class Snapshot:
    id: UUID
    sha256: str

    def __post_init__(self):
        if not isinstance(self.id, UUID) or not _digest(self.sha256):
            raise _invalid()


@dataclass(frozen=True, slots=True)
class Artifact:
    id: UUID
    byte_size: int
    sha256: str

    def __post_init__(self):
        if (not isinstance(self.id, UUID) or not _counter(self.byte_size, 1)
                or not _digest(self.sha256)):
            raise _invalid()


@dataclass(frozen=True, slots=True)
class Job:
    id: UUID
    kind: JobKind
    request_sha256: str
    key_sha256: str
    snapshot: Snapshot
    created_at: datetime
    updated_at: datetime
    state: JobState = "queued"
    revision: int = 1
    attempt: int = 1
    done: int = 0
    total: int | None = None
    cancel_requested: bool = False
    started_at: datetime | None = None
    finished_at: datetime | None = None
    artifact: Artifact | None = None
    error_code: str | None = None
    retryable: bool = False

    def __post_init__(self):
        if (not isinstance(self.id, UUID) or self.kind not in KINDS or self.state not in STATES
                or not _digest(self.request_sha256) or not _digest(self.key_sha256)
                or not isinstance(self.snapshot, Snapshot)
                or not _counter(self.revision, 1) or not _counter(self.attempt, 1)
                or self.attempt > self.revision or not _counter(self.done)
                or type(self.cancel_requested) is not bool or type(self.retryable) is not bool
                or not _utc(self.created_at) or not _utc(self.updated_at)
                or self.updated_at < self.created_at):
            raise _invalid()
        if self.total is None:
            if self.done:
                raise _invalid()
        elif not _counter(self.total) or self.done > self.total:
            raise _invalid()
        for timestamp in (self.started_at, self.finished_at):
            if timestamp is not None and (not _utc(timestamp)
                    or not self.created_at <= timestamp <= self.updated_at):
                raise _invalid()
        if self.started_at is not None and self.finished_at is not None and self.finished_at < self.started_at:
            raise _invalid()
        if (self.finished_at is not None) != (self.state in TERMINAL):
            raise _invalid()
        if self.state == "queued":
            if self.started_at is not None or self.total is not None or self.cancel_requested:
                raise _invalid()
        elif self.state != "cancelled" or self.started_at is not None:
            if self.started_at is None or self.total is None:
                raise _invalid()
        elif self.total is not None:
            raise _invalid()
        if self.state == "completed":
            if not isinstance(self.artifact, Artifact) or self.done != self.total or self.cancel_requested:
                raise _invalid()
        elif self.artifact is not None:
            raise _invalid()
        if self.state == "failed":
            if self.error_code not in ERROR_CODES or self.cancel_requested:
                raise _invalid()
        elif self.error_code is not None or self.retryable:
            raise _invalid()
        if self.state == "cancelled" and not self.cancel_requested:
            raise _invalid()

    @property
    def progress(self) -> float:
        if self.state == "completed":
            return 1.0
        if not self.total:
            return 0.0
        return self.done / self.total


def new_job(job_id: UUID, kind: JobKind, key: str, normalized_request: dict,
            snapshot: Snapshot, now: datetime) -> Job:
    return Job(job_id, kind, request_digest(kind, normalized_request), idempotency_digest(key),
               snapshot, now, now)


def matching_request(job: Job, kind: JobKind, key: str, normalized_request: dict) -> bool:
    """Check a persisted same-kind key; mismatch is a stable HTTP 409 error."""
    if job.kind != kind or job.key_sha256 != idempotency_digest(key):
        return False
    if job.request_sha256 != request_digest(kind, normalized_request):
        raise JobError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key was used for a different request")
    return True


def _change(job: Job, expected_revision: int, now: datetime, allowed: tuple, **fields) -> Job:
    if type(expected_revision) is not int or job.revision != expected_revision or job.state not in allowed:
        raise _conflict()
    if not _utc(now) or now < job.updated_at or job.revision == MAX_COUNTER:
        raise _invalid()
    return replace(job, revision=job.revision + 1, updated_at=now, **fields)


def start(job: Job, revision: int, now: datetime, total: int) -> Job:
    if not _counter(total):
        raise _invalid()
    return _change(job, revision, now, ("queued",), state="running", started_at=now, total=total)


def advance(job: Job, revision: int, now: datetime, done: int) -> Job:
    if job.cancel_requested or job.total is None or not _counter(done) or not job.done <= done <= job.total:
        raise _conflict()
    return _change(job, revision, now, ("running",), done=done)


def request_cancel(job: Job, revision: int, now: datetime) -> Job:
    if job.state == "queued":
        return _change(job, revision, now, ("queued",), state="cancelled",
                       cancel_requested=True, finished_at=now)
    if job.cancel_requested:
        raise _conflict()
    return _change(job, revision, now, ("running",), cancel_requested=True)


def acknowledge_cancel(job: Job, revision: int, now: datetime) -> Job:
    if not job.cancel_requested:
        raise _conflict()
    return _change(job, revision, now, ("running",), state="cancelled", finished_at=now)


def complete(job: Job, revision: int, now: datetime, artifact: Artifact) -> Job:
    """Caller must already have verified durable artifact bytes and digest."""
    if job.cancel_requested or job.total is None or job.done != job.total:
        raise _conflict()
    if not isinstance(artifact, Artifact):
        raise _invalid()
    return _change(job, revision, now, ("running",), state="completed", artifact=artifact, finished_at=now)


def fail(job: Job, revision: int, now: datetime, code: str, *, retryable: bool) -> Job:
    if job.cancel_requested:
        raise _conflict()
    if code not in ERROR_CODES or type(retryable) is not bool:
        raise _invalid()
    return _change(job, revision, now, ("running",), state="failed",
                   error_code=code, retryable=retryable, finished_at=now)


def recover_interrupted(job: Job, now: datetime) -> Job:
    """Conservative recovery: never infer success from an orphan artifact."""
    if job.state != "running":
        return job
    if job.cancel_requested:
        return acknowledge_cancel(job, job.revision, now)
    return fail(job, job.revision, now, "JOB_INTERRUPTED", retryable=True)


def retry(job: Job, revision: int, now: datetime) -> Job:
    if job.state != "failed" or not job.retryable or job.attempt == MAX_COUNTER:
        raise _conflict()
    return _change(job, revision, now, ("failed",), state="queued", attempt=job.attempt+1,
                   done=0, total=None, started_at=None, finished_at=None,
                   error_code=None, retryable=False)
