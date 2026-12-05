"""Real TCP cuts through the existing loopback proxy, never a developer store.

Actual S3 provider I/O and fresh ASGI lifespan for each recovery. The
synthetic handler arms the proxy only after final progress, so metadata
cuts hit completion rather than admission/start/progress. No production
fault hooks, no SDK mocks, no process-kill certification.
"""
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from app.domain.jobs import JobError
from app.main import create_app
from app.storage.s3.backend import S3Backend
from tests.support.stage6_executor import KIND, Echo

API = "/api/v1"
DATA = b"physical job TCP fixture"
PHASES = (
    ("chunk", "PUT", "/00000000.bin"),
    ("manifest", "PUT", "/manifest.json"),
    ("intent", "PUT", "system/jobs/transactions/"),
    ("record", "PUT", "records/jobs/"),
    ("audit", "PUT", "records/audit/"),
    ("delete", "DELETE", "system/jobs/transactions/"),
)


@contextmanager
def capture():
    yield BytesIO(DATA)


def exercise_tcp(settings, monkeypatch):
    endpoint = urlsplit(settings.s3_endpoint_url)
    assert endpoint.scheme == "http" and endpoint.hostname == "127.0.0.1" and endpoint.port
    assert settings.s3_bucket.startswith("idm-stage3-minio-")
    assert settings.s3_prefix.startswith("idm/stage3/")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "scripts"))
    from stage3_i_s3_tcp_proxy import s3_fault_proxy
    from app.storage.sql import backend as sql_module
    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 TCP acceptance accessed SQL")))

    auth = {"Authorization": "Bearer " + settings.api_token.get_secret_value()}
    direct_storage = S3Backend(settings)
    direct = direct_storage.client
    bucket = settings.s3_bucket

    def keys(prefix):
        return [entry["Key"] for page in direct.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=prefix) for entry in page.get("Contents", [])]

    def read(key):
        body = direct.get_object(Bucket=bucket, Key=key)["Body"]
        try:
            return json.loads(body.read())
        finally:
            body.close()

    cases = []
    try:
        with s3_fault_proxy(endpoint.port) as (port, gate):
            for phase, method, target in PHASES:
                for after in (False, True):
                    prefix = f"{settings.s3_prefix}/{phase}-{'after' if after else 'before'}"
                    assert not keys(prefix + "/")
                    proxied = settings.model_copy(update={
                        "s3_endpoint_url": f"http://127.0.0.1:{port}", "s3_prefix": prefix})

                    class Arming(Echo):
                        def run(self, plan, output, checkpoint):
                            super().run(plan, output, checkpoint)
                            if after:
                                gate.arm_after_commit(method, path_contains=target)
                            else:
                                gate.arm(method, after_bytes=0 if method == "DELETE" else 1,
                                         path_contains=target)

                    app = create_app(proxied, job_handlers={})
                    with TestClient(app) as client:
                        worker = app.state.job_executor
                        worker.handlers[KIND] = Arming()
                        queued = worker.submit(KIND, "physical", {"fixture": 1}, capture)
                        try:
                            with pytest.raises(JobError) as error:
                                worker.run_once()
                            assert error.value.status == 503
                            assert gate.fired.is_set(), (phase, after, "no actual cut")
                            cut = gate.snapshot()
                            assert cut.cut_count > 0
                        finally:
                            gate.disarm()
                        assert client.get(API + "/health/ready").status_code == 503
                        assert client.get(API + "/storage/status", headers=auth).status_code == 503
                        assert client.get(API + "/jobs", headers=auth).status_code == 503
                        assert client.get(API + "/health/live").status_code == 200
                        assert client.get(f"{API}/jobs/{queued.id}/download", headers=auth).status_code == 503
                        journal = prefix + "/system/jobs/transactions/"
                        pending = len(keys(journal))
                        expected_pending = int(phase in ("record", "audit", "delete")
                                               or (phase == "intent" and after))
                        if phase == "delete" and after:
                            expected_pending = 0
                        assert pending == expected_pending, (phase, after, pending)
                        durable = read(prefix + f"/records/jobs/{queued.id}.json")
                        committed = phase in ("record", "audit", "delete") or (phase == "intent" and after)
                        record_completed = (phase in ("audit", "delete") or (phase == "record" and after))
                        assert durable["state"] == ("completed" if record_completed else "running")
                        assert (durable["artifact"] is not None) == record_completed
                        if pending:
                            intent = read(keys(journal)[0])
                            assert intent["action"] == "complete"
                            assert intent["after"]["id"] == str(queued.id)
                    # Fresh provider/client, catalog and executor recovery.
                    app = create_app(proxied, job_handlers={})
                    with TestClient(app) as client:
                        worker = app.state.job_executor
                        worker.handlers[KIND] = Echo()
                        assert not keys(journal)
                        assert client.get(API + "/health/ready").status_code == 200
                        job = worker.repo.get_job(queued.id)
                        assert job.snapshot == queued.snapshot
                        assert job.state == ("completed" if committed else "failed"), (phase, after, job.state)
                        with worker.blobs.open_verified("snapshot", job.snapshot) as stream:
                            assert stream.read() == DATA
                        url = f"{API}/jobs/{queued.id}"
                        if not committed:
                            assert job.retryable and job.error_code == "JOB_INTERRUPTED"
                            assert job.artifact is None
                            assert client.get(url + "/download", headers=auth).status_code == 409
                            retry = client.post(url + "/retry", headers=auth,
                                                json={"expected_revision": job.revision})
                            assert retry.status_code == 200, retry.text
                            assert worker.run_once()
                        else:
                            assert client.post(url + "/retry", headers=auth,
                                               json={"expected_revision": job.revision}).status_code == 409
                        finished = worker.repo.get_job(queued.id)
                        assert finished.state == "completed" and finished.snapshot == queued.snapshot
                        assert finished.attempt == (1 if committed else 2)
                        assert worker.repo.list_jobs().total == 1
                        def forbid_capture():
                            raise AssertionError("Exact replay recaptured input")
                        assert worker.submit(KIND, "physical", {"fixture": 1}, forbid_capture) == finished
                        response = client.get(url + "/download", headers=auth)
                        assert response.status_code == 200 and response.content == DATA+b"!"
                        assert response.headers["X-Content-SHA256"] == sha256(DATA+b"!").hexdigest()
                        events = [read(key) for key in keys(prefix + "/records/audit/")]
                        events = [event for event in events if event["entity_type"] == "job"]
                        assert len(events) == finished.revision
                        assert all(event["entity_id"] == str(queued.id) for event in events)
                        assert len({event["id"] for event in events}) == len(events)
                        assert sum(event["action"] == "complete" for event in events) == 1
                        assert sum(event["action"] == "recover" for event in events) == int(not committed)
                        assert not keys(journal)
                        if phase == "delete" and after:
                            # Cut an actual completed artifact GET. Verification
                            # must fail before sending a successful response.
                            gate.arm("GET", after_bytes=1, path_contains=(
                                f"/artifact/{finished.artifact.id}/00000000.bin"))
                            try:
                                refused = client.get(url + "/download", headers=auth)
                                assert gate.fired.is_set() and refused.status_code == 503
                                assert refused.json()["error"]["code"] == "JOB_ARTIFACT_INVALID"
                                assert "Content-Disposition" not in refused.headers
                            finally:
                                gate.disarm()
                            assert client.get(url + "/download", headers=auth).content == DATA+b"!"
                            assert worker.repo.get_job(queued.id) == finished
                            print("STAGE6 D4 PHYSICAL GET PASS", flush=True)
                        evidence = {"phase": phase, "after_commit": after, "cuts": cut.cut_count,
                                    "cut_bytes": cut.cut_bytes, "pending_before": pending,
                                    "pending_after": 0, "recovered_completed": committed,
                                    "attempt": finished.attempt, "audit_events": len(events)}
                        cases.append(evidence)
                        print("STAGE6 D4 PHYSICAL CASE PASS", json.dumps(evidence), flush=True)
        assert len(cases) == 12
    finally:
        direct_storage.close()
    print("STAGE6 D4 PHYSICAL S3 TCP 12/12 + GET PASS", flush=True)
