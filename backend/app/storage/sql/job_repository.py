"""SQL durable metadata and audit. Snapshot/artifact bytes follow in D.3."""
from contextlib import contextmanager
from datetime import timezone
import sqlite3
from time import monotonic, sleep

from sqlalchemy import select, update, insert, func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.jobs.records import (
    encode, decode, validate_new, same_request, apply, audit_doc, check_page,
    conflict, missing, unavailable,
)
from app.storage.contracts.repositories import CatalogPage
from app.storage.sql import models

J = models.jobs
MANAGED = J.c.job_document.is_not(None)


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def values(job):
    return dict(id=str(job.id), kind=job.kind, state=job.state, progress=job.progress,
                result_ref=str(job.artifact.id) if job.artifact else None,
                error_code=job.error_code, created_at=job.created_at, finished_at=job.finished_at,
                job_revision=job.revision, job_key_sha256=job.key_sha256, job_document=encode(job))


def from_row(row):
    if row is None:
        return None
    job = decode(row.job_document)
    expected = values(job)
    for name in ("id", "kind", "state", "progress", "result_ref", "error_code",
                 "job_revision", "job_key_sha256"):
        if getattr(row, name) != expected[name]:
            raise ValueError("SQL job projection mismatch")
    for name in ("created_at", "finished_at"):
        actual = getattr(row, name)
        if (utc(actual) if actual is not None else None) != expected[name]:
            raise ValueError("SQL job timestamp mismatch")
    return job


class SQLJobRepository:
    def __init__(self, engine):
        self.engine = engine

    def _read(self, query):
        """Retry only short SQLite reader contention, never replay mutations."""
        started = monotonic()
        for attempt in range(3):
            try:
                with self.engine.connect() as conn:
                    version = conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()
                    if version not in ("0008_durable_jobs", "0009_job_blobs", "0010_history_compat"):
                        raise unavailable()
                    return query(conn)
            except (SQLAlchemyError, ValueError) as exc:
                code = getattr(getattr(exc, "orig", None), "sqlite_errorcode", None)
                # The driver already waits for busy_timeout. Do not multiply
                # that timeout when the first attempt has already waited.
                if (self.engine.dialect.name != "sqlite" or not isinstance(code, int)
                        or (code & 0xff) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
                        or attempt == 2 or monotonic() - started >= 0.25):
                    raise unavailable() from exc
                sleep(0.025 * (attempt + 1))

    def check_ready(self):
        self._read(lambda conn: None)

    def initialize(self):
        self.check_ready()
        with self.engine.connect() as conn:
            for row in conn.execute(select(J).where(or_(MANAGED, J.c.job_revision.is_not(None), J.c.job_key_sha256.is_not(None)))):
                from_row(row)

    @contextmanager
    def _write(self):
        try:
            with self.engine.connect() as conn:
                if self.engine.dialect.name == "sqlite":
                    conn.exec_driver_sql("BEGIN IMMEDIATE")
                else:
                    conn.begin()
                try:
                    yield conn
                    conn.commit()
                except BaseException:
                    conn.rollback()
                    raise
        except (SQLAlchemyError, ValueError) as exc:
            raise unavailable() from exc

    @staticmethod
    def _audit(conn, job, action):
        event = audit_doc(job, action)
        conn.execute(insert(models.audit_events).values(id=event["id"], actor="job-repository",
                     action=action, entity_type="job", entity_id=str(job.id),
                     details={"revision": job.revision}, created_at=job.updated_at))

    def get_job(self, job_id):
        query = select(J).where(MANAGED, J.c.id == str(job_id))
        return self._read(lambda conn: from_row(conn.execute(query).first()))

    def find_job(self, kind, key_sha256):
        query = select(J).where(MANAGED, J.c.kind == kind, J.c.job_key_sha256 == key_sha256)
        return self._read(lambda conn: from_row(conn.execute(query).first()))

    def create_job(self, job):
        self.check_ready()
        validate_new(job)
        with self._write() as conn:
            dialect_insert = sqlite_insert if self.engine.dialect.name == "sqlite" else pg_insert
            # RETURNING is the authoritative outcome, not driver-dependent
            # rowcount (which may be unavailable for PostgreSQL INSERT).
            inserted_id = conn.execute(
                dialect_insert(J).values(**values(job)).on_conflict_do_nothing().returning(J.c.id)
            ).scalar_one_or_none()
            if inserted_id is not None:
                if inserted_id != str(job.id):
                    raise ValueError("Unexpected inserted job identity")
                self._audit(conn, job, "create")
                return job
            existing = from_row(conn.execute(select(J).where(MANAGED, J.c.kind == job.kind,
                                       J.c.job_key_sha256 == job.key_sha256)).first())
            if existing is None:
                raise conflict()
            return same_request(existing, job)

    def transition(self, job_id, revision, action, now, **params):
        self.check_ready()
        with self._write() as conn:
            query = select(J).where(MANAGED, J.c.id == str(job_id))
            if self.engine.dialect.name == "postgresql":
                query = query.with_for_update()
            old = from_row(conn.execute(query).first())
            if old is None:
                raise missing()
            new = apply(old, revision, action, now, **params)
            data = values(new)
            del data["id"]
            updated_id = conn.execute(
                update(J).where(J.c.id == str(job_id), J.c.job_revision == revision)
                .values(**data).returning(J.c.id)
            ).scalar_one_or_none()
            if updated_id != str(job_id):
                raise conflict()
            self._audit(conn, new, action)
            return new

    def list_jobs(self, limit=20, offset=0, state=None):
        check_page(limit, offset, state)
        criteria = MANAGED if state is None else MANAGED & (J.c.state == state)

        def page(conn):
            total = conn.scalar(select(func.count()).select_from(J).where(criteria))
            rows = conn.execute(select(J).where(criteria).order_by(J.c.created_at.desc(), J.c.id).limit(limit).offset(offset))
            return CatalogPage([from_row(row) for row in rows], total, limit, offset)

        return self._read(page)
