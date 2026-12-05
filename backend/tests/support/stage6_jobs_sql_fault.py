"""Completion metadata rollback on disposable SQLite/PostgreSQL."""
from contextlib import contextmanager
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError

from app.domain.jobs import JobError
from app.main import create_app
from app.storage.sql.models import audit_events
from tests.support.stage6_executor import KIND, Echo

DATA = b"SQL completion fixture"


@contextmanager
def capture():
    yield BytesIO(DATA)


def exercise_sql_completion(settings):
    auth = {"Authorization": "Bearer " + settings.api_token.get_secret_value()}
    for phase in ("update jobs", "insert into audit_events"):
        app = create_app(settings, job_handlers={})
        with TestClient(app) as client:
            worker = app.state.job_executor
            engine = app.state.storage.engine
            hits = []

            def inject(conn, cursor, statement, parameters, context, many):
                if statement.lstrip().lower().startswith(phase):
                    hits.append(phase)
                    raise OperationalError("injected completion failure", None, RuntimeError("fixture"))

            class Armed(Echo):
                def run(self, plan, output, checkpoint):
                    super().run(plan, output, checkpoint)
                    event.listen(engine, "after_cursor_execute", inject)

            worker.handlers[KIND] = Armed()
            job = worker.submit(KIND, "sql-complete-" + phase.replace(" ", "-"), {}, capture)
            try:
                with pytest.raises(JobError) as error:
                    worker.run_once()
                assert error.value.status == 503 and hits == [phase]
            finally:
                if event.contains(engine, "after_cursor_execute", inject):
                    event.remove(engine, "after_cursor_execute", inject)
            durable = worker.repo.get_job(job.id)
            assert durable.state == "running" and durable.revision == 4
            assert durable.artifact is None and durable.done == 2
            with engine.connect() as conn:
                rows = conn.execute(select(audit_events.c.action).where(
                    audit_events.c.entity_id == str(job.id), audit_events.c.entity_type == "job")).all()
            assert len(rows) == 4 and not any(row.action == "complete" for row in rows)
            assert client.get("/api/v1/health/ready").status_code == 503
        app = create_app(settings, job_handlers={})
        with TestClient(app) as client:
            worker = app.state.job_executor
            worker.handlers[KIND] = Echo()
            recovered = worker.repo.get_job(job.id)
            assert recovered.state == "failed" and recovered.retryable
            assert recovered.snapshot == job.snapshot
            response = client.post(f"/api/v1/jobs/{job.id}/retry", headers=auth,
                                   json={"expected_revision": recovered.revision})
            assert response.status_code == 200 and worker.run_once()
            finished = worker.repo.get_job(job.id)
            assert finished.state == "completed" and finished.attempt == 2
            assert finished.snapshot == job.snapshot
            response = client.get(f"/api/v1/jobs/{job.id}/download", headers=auth)
            assert response.status_code == 200 and response.content == DATA+b"!"
            with app.state.storage.engine.connect() as conn:
                events = conn.execute(select(audit_events.c.action).where(
                    audit_events.c.entity_id == str(job.id), audit_events.c.entity_type == "job")).all()
            assert len(events) == finished.revision
            assert sum(row.action == "complete" for row in events) == 1
            assert sum(row.action == "recover" for row in events) == 1
        print("STAGE6 D4 SQL COMPLETION ROLLBACK PASS", phase, flush=True)
