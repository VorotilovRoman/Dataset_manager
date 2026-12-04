"""Shared HTTP acceptance using real lifespan and trusted test-only handlers."""
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app
from app.jobs.records import unavailable
from app.jobs.blobs import CHUNK
from tests.support.stage6_executor import KIND, Echo, Paused, wait_state

API = "/api/v1"


@contextmanager
def capture():
    yield BytesIO(b"frozen input")


def exercise_api(settings, monkeypatch):
    auth = {"Authorization": "Bearer " + settings.api_token.get_secret_value()}
    paused = Paused()
    app = create_app(settings, job_handlers={KIND: paused})
    with TestClient(app) as client:
        worker = app.state.job_executor
        try:
            assert client.get(API + "/health/ready").status_code == 200
            first = worker.submit(KIND, "http-first", {}, capture)
            assert paused.entered.wait(15)
            queued = worker.submit(KIND, "http-cancel", {}, capture)
            assert client.get(API + "/jobs").status_code == 401
            assert client.get(f"{API}/jobs/{first.id}/download").status_code == 401
            assert client.post(f"{API}/jobs/{queued.id}/cancel",
                               json={"expected_revision": 1}).status_code == 401
            page = client.get(API + "/jobs", headers=auth, params={"state": "queued", "limit": 1})
            assert page.status_code == 200 and page.json()["total"] == 1
            assert page.json()["items"][0]["id"] == str(queued.id)
            assert client.get(API + "/jobs", headers=auth, params={"limit": 101}).status_code == 422
            assert client.get(f"{API}/jobs/{uuid4()}", headers=auth).status_code == 404
            url = f"{API}/jobs/{queued.id}"
            assert client.get(url + "/download", headers=auth).status_code == 409
            read = client.get(url, headers=auth)
            assert read.status_code == 200 and read.headers["ETag"] == '"rev-1"'
            assert not {"key_sha256", "request_sha256", "snapshot"} & set(read.json())
            assert client.post(url + "/cancel", headers=auth,
                               json={"expected_revision": True}).status_code == 422
            assert client.post(url + "/cancel", headers=auth,
                               json={"expected_revision": 2}).status_code == 409
            cancelled = client.post(url + "/cancel", headers=auth, json={"expected_revision": 1})
            assert cancelled.status_code == 200 and cancelled.json()["state"] == "cancelled"
            paused.release.set()
            completed = wait_state(worker.repo, first.id, "completed")
            download = f"{API}/jobs/{first.id}/download"
            response = client.get(download, headers=auth)
            assert response.status_code == 200 and response.content == b"frozen input!"
            assert response.headers["X-Content-SHA256"] == sha256(response.content).hexdigest()
            assert int(response.headers["Content-Length"]) == len(response.content)
            assert "id" not in client.get(f"{API}/jobs/{first.id}", headers=auth).json()["artifact"]
            # Alter readback, not descriptor, and refuse before HTTP 200.
            original = worker.blobs._read_parts
            @contextmanager
            def damaged(kind, ref):
                with original(kind, ref) as (doc, parts):
                    yield doc, (bytes([block[0] ^ 1]) + block[1:] for block in parts)
            with monkeypatch.context() as patch:
                patch.setattr(worker.blobs, "_read_parts", damaged)
                refused = client.get(download, headers=auth)
                assert refused.status_code == 503
                assert refused.json()["error"]["code"] == "JOB_ARTIFACT_INVALID"
                assert "Content-Disposition" not in refused.headers
            assert client.get(download, headers=auth).content == b"frozen input!"
            # A worker health failure must propagate independently of storage.
            with monkeypatch.context() as patch:
                def broken():
                    raise unavailable()
                patch.setattr(worker, "check_ready", broken)
                assert client.get(API + "/health/ready").status_code == 503
                assert client.get(API + "/storage/status", headers=auth).status_code == 503
                assert client.get(API + "/jobs", headers=auth).status_code == 503
                assert client.get(API + "/health/live").status_code == 200
        finally:
            paused.release.set()
    assert app.state.job_executor is None
    # No handler means no worker thread: preserve queued data across restart.
    app = create_app(settings)
    with TestClient(app) as client:
        worker = app.state.job_executor
        assert client.get(download, headers=auth).content == b"frozen input!"
        # Trusted fixture creates a durable interrupted running record using
        # the already accepted internal storage contract, not a public route.
        from app.domain.jobs import new_job
        from datetime import datetime, timezone
        with capture() as stream:
            snapshot = worker.blobs.save("snapshot", stream)
        now = datetime.now(timezone.utc)
        interrupted = new_job(uuid4(), KIND, "http-interrupted", {}, snapshot, now)
        worker.repo.create_job(interrupted)
        worker.repo.transition(interrupted.id, 1, "start", now, total=2)
    app = create_app(settings, job_handlers={KIND: Echo()})
    with TestClient(app) as client:
        worker = app.state.job_executor
        url = f"{API}/jobs/{interrupted.id}"
        recovered = client.get(url, headers=auth).json()
        assert recovered["state"] == "failed" and recovered["retryable"]
        retry = client.post(url + "/retry", headers=auth,
                            json={"expected_revision": recovered["revision"]})
        assert retry.status_code == 200 and retry.json()["attempt"] == 2
        wait_state(worker.repo, interrupted.id, "completed")
        assert client.get(url + "/download", headers=auth).content == b"frozen input!"
    # A partially registered worker must not consume unsupported queued
    # jobs or overtake them. Cancellation allows the next FIFO job to run.
    app = create_app(settings)
    with TestClient(app) as client:
        worker = app.state.job_executor
        with capture() as stream:
            snapshot = worker.blobs.save("snapshot", stream)
        now = datetime.now(timezone.utc)
        unsupported = new_job(uuid4(), "integrity_check", "http-unsupported", {}, snapshot, now)
        worker.repo.create_job(unsupported)
        assert client.get(f"{API}/jobs/{unsupported.id}", headers=auth).json()["state"] == "queued"
    app = create_app(settings, job_handlers={KIND: Echo()})
    with TestClient(app) as client:
        worker = app.state.job_executor
        following = worker.submit(KIND, "http-following", {}, capture)
        assert client.get(f"{API}/jobs/{unsupported.id}", headers=auth).json()["state"] == "queued"
        assert worker.repo.get_job(following.id).state == "queued"
        assert client.post(f"{API}/jobs/{unsupported.id}/cancel", headers=auth,
                           json={"expected_revision": 1}).status_code == 200
        wait_state(worker.repo, following.id, "completed")
    # Exercise the large artifact through real persistence AND HTTP.
    # TestClient buffers its response; this is not a process RSS benchmark.
    class Large(Echo):
        def prepare(self, stream):
            return 1, None

        def run(self, plan, output, checkpoint):
            block = b"Z" * CHUNK
            for _ in range(32):
                output.write(block)
                checkpoint()
            output.write(b"!")
            checkpoint(1)

    app = create_app(settings, job_handlers={KIND: Large()})
    with TestClient(app) as client:
        worker = app.state.job_executor
        job = worker.submit(KIND, "http-large", {}, capture)
        from time import monotonic, sleep
        deadline = monotonic() + 180
        while monotonic() < deadline:
            saved = worker.repo.get_job(job.id)
            if saved.state == "completed":
                break
            assert saved.state in ("queued", "running"), saved.error_code
            sleep(0.1)
        assert saved.state == "completed"
        expected = sha256()
        block = b"Z" * CHUNK
        for _ in range(32):
            expected.update(block)
        expected.update(b"!")
        response = client.get(f"{API}/jobs/{job.id}/download", headers=auth)
        assert response.status_code == 200
        assert len(response.content) == 128 * 1024 * 1024 + 1
        assert int(response.headers["Content-Length"]) == len(response.content)
        assert sha256(response.content).hexdigest() == expected.hexdigest()
        assert response.headers["X-Content-SHA256"] == expected.hexdigest()
        print("STAGE6 D4 LARGE HTTP PASS - 134217729 bytes SHA256=" + expected.hexdigest(), flush=True)
    print("STAGE6 D4 HTTP PASS - auth, CAS, pagination, verified download, recovery, retry, readiness", flush=True)
