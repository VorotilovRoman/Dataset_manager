"""Durable job metadata for one S3 writer process, shared catalog lock.

All transitions journal the bounded before/after job documents and audit.
No snapshot/artifact binary persistence, executor or HTTP route in D.2.
"""
import json
from uuid import UUID, uuid4

from botocore.exceptions import ClientError

from app.jobs.records import (
    encode, decode, validate_new, validate_transition, same_request, apply,
    audit_doc, check_page, conflict, missing, unavailable,
)
from app.storage.contracts.repositories import CatalogPage

RECORDS = "records/jobs/"
JOURNAL = "system/jobs/transactions/"
MAX_RECORD = 8192
MAX_JOURNAL = 32768


def pack(value, limit):
    raw = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode("ascii")
    if len(raw) > limit:
        raise ValueError("Job document limit exceeded")
    return raw


def unpack(raw, limit):
    def pairs(entries):
        result = {}
        for key, value in entries:
            if key in result:
                raise ValueError("Duplicate job JSON key")
            result[key] = value
        return result
    value = json.loads(raw.decode("ascii"), object_pairs_hook=pairs)
    if not isinstance(value, dict) or pack(value, limit) != raw:
        raise ValueError("Invalid canonical job document")
    return value


class S3JobRepository:
    def __init__(self, backend, catalog):
        self.client, self.bucket, self.prefix = backend.client, backend.bucket, backend.prefix
        self.catalog = catalog
        self._lock = catalog.writer_lock
        self._dirty = True
        self._jobs = {}
        self._by_key = {}

    def _key(self, suffix):
        return self.prefix + "/" + suffix

    def _job_key(self, job_id):
        return self._key(RECORDS + str(job_id) + ".json")

    def _journal_key(self, operation):
        return self._key(JOURNAL + operation + ".json")

    def _audit_key(self, audit):
        return self._key("records/audit/" + audit["id"] + ".json")

    def _keys(self, suffix):
        return self.catalog._keys(suffix)

    def _read(self, key, limit, optional=False):
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if optional and str(exc.response.get("Error", {}).get("Code")) in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        body = obj["Body"]
        try:
            raw = body.read(limit + 1)
        finally:
            body.close()
        if len(raw) > limit:
            raise ValueError("Oversized job document")
        return unpack(raw, limit)

    def _put(self, key, doc, limit):
        self.client.put_object(Bucket=self.bucket, Key=key, Body=pack(doc, limit),
                               ContentType="application/json")

    def _fail(self):
        self._dirty = True
        self.catalog.require_recovery()

    def check_ready(self):
        with self._lock:
            if self._dirty:
                raise unavailable()
            self.catalog.check_ready()

    @staticmethod
    def _index(jobs):
        result = {}
        for job in jobs.values():
            key = (job.kind, job.key_sha256)
            if key in result:
                raise ValueError("Duplicate job idempotency key")
            result[key] = job.id
        return result

    def _plan(self, intent, key):
        if (set(intent) != {"schema_version", "operation", "action", "before", "after", "audit"}
                or type(intent["schema_version"]) is not int or intent["schema_version"] != 1
                or str(UUID(intent["operation"])) != intent["operation"]
                or self._journal_key(intent["operation"]) != key):
            raise ValueError("Invalid job journal")
        before = decode(intent["before"]) if intent["before"] is not None else None
        after = decode(intent["after"])
        validate_transition(before, after, intent["action"])
        audit = intent["audit"]
        if (set(audit) != {"schema_version", "id", "entity_type", "entity_id", "action", "created_at"}
                or type(audit["schema_version"]) is not int or audit["schema_version"] != 1
                or str(UUID(audit["id"])) != audit["id"] or audit["entity_type"] != "job"
                or audit["entity_id"] != str(after.id) or audit["action"] != intent["action"]
                or audit["created_at"] != after.updated_at.isoformat()):
            raise ValueError("Invalid job audit")
        pack(intent["after"], MAX_RECORD)
        return before, after, audit

    def _inspect(self, intent, key, recovery):
        before, after, audit = self._plan(intent, key)
        row = self._read(self._job_key(after.id), MAX_RECORD, True)
        event = self._read(self._audit_key(audit), MAX_RECORD, True)
        if row != intent["before"] and (not recovery or row != intent["after"]):
            raise ValueError("Job journal record conflict")
        if event is not None and (not recovery or event != audit or row != intent["after"]):
            raise ValueError("Job journal audit conflict or impossible write order")
        return before, after, audit, row, event

    def _replay(self, intent, key):
        _, after, audit, row, event = self._inspect(intent, key, True)
        record_key, audit_key = self._job_key(after.id), self._audit_key(audit)
        if row != intent["after"]:
            self._put(record_key, intent["after"], MAX_RECORD)
        if event is None:
            self._put(audit_key, audit, MAX_RECORD)
        if (self._read(record_key, MAX_RECORD) != intent["after"]
                or self._read(audit_key, MAX_RECORD) != audit):
            raise ValueError("Job transaction readback mismatch")
        self.client.delete_object(Bucket=self.bucket, Key=key)
        if self._read(key, MAX_JOURNAL, True) is not None:
            raise ValueError("Job journal cleanup failed")

    def initialize(self):
        with self._lock:
            self._dirty = True
            try:
                self.catalog.check_ready()
                pending = self._keys(JOURNAL)
                if len(pending) > 1:
                    raise ValueError("Multiple pending job intents")
                jobs = {}
                for key in self._keys(RECORDS):
                    job = decode(self._read(key, MAX_RECORD))
                    if key != self._job_key(job.id) or job.id in jobs:
                        raise ValueError("Invalid job record key")
                    jobs[job.id] = job
                if pending:
                    key = pending[0]
                    intent = self._read(key, MAX_JOURNAL)
                    before, after, _, _, _ = self._inspect(intent, key, True)
                    # Validate old and prospective indexes before any mutation.
                    old_view = dict(jobs)
                    if before is None:
                        old_view.pop(after.id, None)
                    else:
                        old_view[before.id] = before
                    self._index(old_view)
                    jobs[after.id] = after
                    self._index(jobs)
                    self._replay(intent, key)
                self._by_key = self._index(jobs)
                self._jobs = jobs
                self._dirty = False
            except Exception:
                self._fail()
                raise

    def _commit(self, before, after, action):
        operation = str(uuid4())
        intent = {"schema_version": 1, "operation": operation, "action": action,
                  "before": encode(before) if before else None, "after": encode(after),
                  "audit": audit_doc(after, action)}
        key = self._journal_key(operation)
        pack(intent, MAX_JOURNAL)
        try:
            if self._keys(JOURNAL):
                raise ValueError("Pending job transaction")
            self._inspect(intent, key, False)
            self._put(key, intent, MAX_JOURNAL)
            if self._read(key, MAX_JOURNAL) != intent:
                raise ValueError("Job intent readback mismatch")
            self._replay(intent, key)
        except Exception as exc:
            self._fail()
            raise unavailable() from exc
        self._jobs[after.id] = after
        self._by_key[(after.kind, after.key_sha256)] = after.id
        return after

    def get_job(self, job_id):
        with self._lock:
            self.check_ready()
            return self._jobs.get(job_id)

    def find_job(self, kind, key_sha256):
        with self._lock:
            self.check_ready()
            return self._jobs.get(self._by_key.get((kind, key_sha256)))

    def create_job(self, job):
        with self._lock:
            self.check_ready()
            validate_new(job)
            existing = self.find_job(job.kind, job.key_sha256)
            if existing is not None:
                return same_request(existing, job)
            if job.id in self._jobs:
                raise conflict()
            return self._commit(None, job, "create")

    def transition(self, job_id, revision, action, now, **params):
        with self._lock:
            self.check_ready()
            old = self._jobs.get(job_id)
            if old is None:
                raise missing()
            return self._commit(old, apply(old, revision, action, now, **params), action)

    def list_jobs(self, limit=20, offset=0, state=None):
        with self._lock:
            self.check_ready()
            check_page(limit, offset, state)
            jobs = [job for job in self._jobs.values() if state is None or job.state == state]
            jobs.sort(key=lambda job: str(job.id))
            jobs.sort(key=lambda job: job.created_at, reverse=True)
            return CatalogPage(jobs[offset:offset+limit], len(jobs), limit, offset)
