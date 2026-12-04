"""Shared strict job serialization and persistence transition validation."""
from datetime import datetime
from uuid import UUID, uuid4
from dataclasses import fields

from app.domain.jobs import (
    Job, Snapshot, Artifact, JobError, start, advance, request_cancel,
    acknowledge_cancel, complete, fail, retry, recover_interrupted,
)

ACTIONS = {"start": start, "progress": advance, "cancel": request_cancel,
           "ack_cancel": acknowledge_cancel, "complete": complete, "fail": fail, "retry": retry}


def encode(job):
    result = {f.name: getattr(job, f.name) for f in fields(Job)}
    result["id"] = str(job.id)
    for k in ("created_at", "updated_at", "started_at", "finished_at"):
        result[k] = result[k].isoformat() if result[k] is not None else None
    result["snapshot"] = {"id": str(job.snapshot.id), "sha256": job.snapshot.sha256}
    result["artifact"] = None if job.artifact is None else {
        "id": str(job.artifact.id), "sha256": job.artifact.sha256, "byte_size": job.artifact.byte_size}
    return {"schema_version": 1, **result}


def decode(doc):
    try:
        if not isinstance(doc, dict) or type(doc.get("schema_version")) is not int or doc["schema_version"] != 1:
            raise ValueError("Invalid job schema")
        data = {k: v for k, v in doc.items() if k != "schema_version"}
        data["id"] = UUID(data["id"])
        snap = data["snapshot"]
        data["snapshot"] = Snapshot(UUID(snap["id"]), snap["sha256"])
        if data["artifact"] is not None:
            art = data["artifact"]
            data["artifact"] = Artifact(UUID(art["id"]), art["byte_size"], art["sha256"])
        for k in ("created_at", "updated_at", "started_at", "finished_at"):
            if data[k] is not None:
                data[k] = datetime.fromisoformat(data[k])
        job = Job(**data)
        if encode(job) != doc:
            raise ValueError("Noncanonical job record")
        return job
    except (KeyError, TypeError, ValueError, AttributeError, JobError) as exc:
        raise ValueError("Invalid persisted job record") from exc


def missing():
    return JobError(404, "NOT_FOUND", "Job not found")


def conflict():
    return JobError(409, "JOB_CONFLICT", "Job revision or state does not permit the operation")


def unavailable():
    return JobError(503, "JOB_STORAGE_UNAVAILABLE", "Job storage unavailable; recovery may be required")


def validate_new(job):
    if not isinstance(job, Job) or job.state != "queued" or job.revision != 1 or job.attempt != 1 or job.created_at != job.updated_at:
        raise conflict()
    decode(encode(job))


def same_request(existing, proposed):
    if existing.request_sha256 != proposed.request_sha256:
        raise JobError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key was used for a different request")
    return existing


def apply(job, revision, action, now, **params):
    if action == "recover":
        if job.revision != revision or type(revision) is not int or params or job.state != "running":
            raise conflict()
        return recover_interrupted(job, now)
    if action not in ACTIONS:
        raise conflict()
    return ACTIONS[action](job, revision, now, **params)


def validate_transition(before, after, action):
    if before is None:
        if action != "create":
            raise ValueError("Invalid creation action")
        validate_new(after)
        return
    kwargs = {}
    if action == "start":
        kwargs = {"total": after.total}
    elif action == "progress":
        kwargs = {"done": after.done}
    elif action == "complete":
        kwargs = {"artifact": after.artifact}
    elif action == "fail":
        kwargs = {"code": after.error_code, "retryable": after.retryable}
    if apply(before, before.revision, action, after.updated_at, **kwargs) != after:
        raise ValueError("Invalid persisted job transition")


def audit_doc(job, action):
    return {"schema_version": 1, "id": str(uuid4()), "entity_type": "job",
            "entity_id": str(job.id), "action": action, "created_at": job.updated_at.isoformat()}


def check_page(limit, offset, state):
    from app.domain.jobs import STATES
    if (type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int
            or not 0 <= offset <= 2**63-1 or (state is not None and state not in STATES)):
        raise JobError(422, "INVALID_JOB_QUERY", "Invalid job page or state")
