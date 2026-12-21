"""SQLite reader contention and HTTP admission order, with real disposable stores."""
import sqlite3
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from app.domain.jobs import JobError
from app.main import create_app
from app.storage.sql.job_repository import SQLJobRepository
from tests.support.stage6_h import fresh_sqlite, sqlite_settings
from tests.support.stage6_jobs import proposed


def test_export_header_validation_precedes_unavailable_worker(tmp_path):
    settings = sqlite_settings(tmp_path / "jobs.sqlite3")
    app = create_app(settings, job_handlers={})
    with TestClient(app) as client:
        app.state.job_executor._broken = True
        path = f"/api/v1/dataset-versions/{uuid4()}/exports"
        body = {"expected_revision": 1, "allow_draft": True, "allow_unannotated": True}
        auth = {"Authorization": "Bearer " + settings.api_token.get_secret_value()}
        assert client.post(path, json=body).status_code == 401
        invalid = client.post(path, headers=auth, json=body)
        assert invalid.status_code == 422
        assert invalid.json()["error"]["details"]["errors"][0]["loc"] == ["header", "Idempotency-Key"]
        valid = client.post(path, headers={**auth, "Idempotency-Key": "export"}, json=body)
        assert valid.status_code == 503
        assert valid.json()["error"]["code"] == "JOB_STORAGE_UNAVAILABLE"
        assert app.state.jobs.list_jobs().total == 0


def test_job_poll_recovers_after_real_sqlite_busy(tmp_path):
    db = tmp_path / "jobs.sqlite3"
    with fresh_sqlite(db) as (_, storage):
        repo = SQLJobRepository(storage.engine)
        job = repo.create_job(proposed())
        with storage.engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA busy_timeout=0")
        blocker = sqlite3.connect(db)
        hits = []

        def release(context):
            hits.append(context.original_exception.sqlite_errorcode)
            blocker.rollback()

        event.listen(storage.engine, "handle_error", release)
        try:
            blocker.execute("BEGIN EXCLUSIVE")
            assert repo.get_job(job.id) == job
            assert hits == [sqlite3.SQLITE_BUSY]
        finally:
            event.remove(storage.engine, "handle_error", release)
            blocker.close()


@pytest.mark.parametrize("code,elapsed,expected", [
    (sqlite3.SQLITE_BUSY, 0, 3), (sqlite3.SQLITE_LOCKED, 0, 3), (sqlite3.SQLITE_BUSY, 5, 1),
    (sqlite3.SQLITE_CORRUPT, 0, 1), (sqlite3.SQLITE_IOERR, 0, 1),
])
def test_job_read_retries_are_bounded_and_specific(tmp_path, monkeypatch, code, elapsed, expected):
    ticks = iter([0, elapsed, elapsed])
    monkeypatch.setattr("app.storage.sql.job_repository.monotonic", lambda: next(ticks))
    with fresh_sqlite(tmp_path / "jobs.sqlite3") as (_, storage):
        repo = SQLJobRepository(storage.engine)
        hits = []

        def fault(conn, cursor, statement, parameters, context, many):
            if "FROM jobs" in statement:
                hits.append(statement)
                cause = sqlite3.OperationalError("private details")
                cause.sqlite_errorcode = code
                raise OperationalError(statement, None, cause)

        event.listen(storage.engine, "before_cursor_execute", fault)
        try:
            with pytest.raises(JobError) as error:
                repo.list_jobs()
            assert error.value.status == 503
            assert len(hits) == expected
        finally:
            event.remove(storage.engine, "before_cursor_execute", fault)


def test_busy_after_write_is_not_replayed(tmp_path):
    with fresh_sqlite(tmp_path / "jobs.sqlite3") as (_, storage):
        repo = SQLJobRepository(storage.engine)
        job = proposed()
        hits = []

        def fault(conn, cursor, statement, parameters, context, many):
            if statement.lower().startswith("insert into jobs"):
                hits.append(statement)
                cause = sqlite3.OperationalError("database is locked")
                cause.sqlite_errorcode = sqlite3.SQLITE_BUSY
                raise OperationalError(statement, None, cause)

        event.listen(storage.engine, "after_cursor_execute", fault)
        try:
            with pytest.raises(JobError) as error:
                repo.create_job(job)
            assert error.value.status == 503
            assert len(hits) == 1
            assert repo.get_job(job.id) is None
        finally:
            event.remove(storage.engine, "after_cursor_execute", fault)
