"""Stage 3-B: HTTP batch uploads and pre-multipart request-size gates.

These tests use migrated disposable SQLite or a pure ASGI receive fake.
They never modify a developer database, running container or .env.
"""
from __future__ import annotations

import asyncio
import json
from io import BytesIO

from PIL import Image
from sqlalchemy import func, select

from app.api.upload_body_limit import UploadBodyLimitMiddleware
from app.storage.sql.models import assets, asset_blobs, project_assets
from tests.integration.test_asset_api import API, AUTH, make_client, make_image, new_project


def batch(client, project_id, specs):
    return client.post(
        f"{API}/projects/{project_id}/assets/batch", headers=AUTH,
        files=[("files", (name, content, mime)) for name, content, mime in specs],
    )


def count(client, table):
    with client.app.state.storage.engine.connect() as conn:
        return conn.scalar(select(func.count()).select_from(table))


def test_batch_mixed_success_error_dedup_and_16_bit_original(tmp_path):
    with make_client(tmp_path) as client:
        project_id = new_project(client, "batch-mixed")
        png = make_image()
        tiff = make_image("TIFF", mode="I;16")
        result = batch(client, project_id, [
            ("first.png", png, "image/png"),
            ("corrupt.png", b"broken", "image/png"),
            ("duplicate.png", png, "image/png"),
            ("deep.tif", tiff, "image/tiff"),
        ])
        assert result.status_code == 200, result.text
        payload = result.json()
        assert (payload["total"], payload["success"], payload["failed"]) == (4, 3, 1)
        first, corrupt, repeated, deep = payload["items"]
        assert first["status"] == "created"
        assert corrupt["status"] == "error"
        assert corrupt["error"]["code"] == "INVALID_IMAGE"
        assert corrupt["error"]["status"] == 422
        assert repeated["status"] == "already_linked"
        assert repeated["asset"]["id"] == first["asset"]["id"]
        assert deep["status"] == "created"
        assert deep["asset"]["bit_depth"] == 16
        assert client.get(f"{API}/assets/{deep['asset']['id']}/file", headers=AUTH).content == tiff
        assert count(client, assets) == 2
        assert count(client, asset_blobs) == 2
        assert count(client, project_assets) == 2


def test_batch_individual_mime_failure_does_not_cancel_other_uploads(tmp_path):
    with make_client(tmp_path) as client:
        project_id = new_project(client, "batch-isolated")
        image = make_image()
        result = batch(client, project_id, [
            ("bad.jpg", image, "image/jpeg"),
            ("good.png", image, "image/png"),
        ])
        assert result.status_code == 200
        payload = result.json()
        assert [item["status"] for item in payload["items"]] == ["error", "created"]
        assert payload["items"][0]["error"]["code"] == "FILE_EXTENSION_MISMATCH"
        assert count(client, assets) == 1


def test_batch_file_count_rejected_before_db_writes(tmp_path):
    with make_client(tmp_path, max_batch_files=2) as client:
        project_id = new_project(client, "batch-count")
        img = make_image()
        result = batch(client, project_id, [
            (f"file-{i}.png", img, "image/png") for i in range(3)
        ])
        assert result.status_code == 413, result.text
        assert result.json()["error"]["code"] == "BATCH_FILE_LIMIT"
        assert count(client, assets) == 0


def test_batch_aggregate_bytes_rejected_before_any_db_write(tmp_path):
    img = make_image()
    with make_client(tmp_path, max_batch_bytes=len(img) * 2 - 1) as client:
        project_id = new_project(client, "batch-byte-limit")
        result = batch(client, project_id, [
            ("1.png", img, "image/png"), ("2.png", img, "image/png"),
        ])
        assert result.status_code == 413, result.text
        assert result.json()["error"]["code"] == "BATCH_TOO_LARGE"
        assert count(client, assets) == 0


def test_single_and_batch_http_body_gate_reject_before_parser(tmp_path):
    with make_client(
        tmp_path, max_upload_bytes=128, max_batch_bytes=256,
        max_http_multipart_overhead_bytes=1024,
    ) as client:
        project_id = new_project(client, "http-gate")
        large = b"0" * 2048
        for path, field in [
            (f"{API}/projects/{project_id}/assets", "file"),
            (f"{API}/projects/{project_id}/assets/batch", "files"),
        ]:
            response = client.post(
                path, headers=AUTH, files={field: ("huge.png", large, "image/png")},
            )
            assert response.status_code == 413, response.text
            assert response.json()["error"]["code"] == "REQUEST_TOO_LARGE"
            assert response.json()["request_id"] == response.headers["X-Request-ID"]
        assert count(client, assets) == 0


def _asgi_run(events, *, headers=None, path="/api/v1/projects/abc/assets", limit=5):
    calls = []
    outgoing = []

    async def downstream(scope, receive, send):
        calls.append("called")
        result = b""
        while True:
            part = await receive()
            if part["type"] == "http.disconnect":
                break
            result += part.get("body", b"")
            if not part.get("more_body", False):
                break
        calls.append(result)
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        return events.pop(0)

    async def send(event):
        outgoing.append(event)

    scope = {
        "type": "http", "method": "POST", "path": path,
        "headers": headers or [], "state": {"request_id": "unit-request"},
    }
    asyncio.run(UploadBodyLimitMiddleware(
        downstream, single_limit=limit, batch_limit=limit,
    )(scope, receive, send))
    return calls, outgoing


def test_asgi_gate_rejects_streamed_body_without_content_length():
    calls, responses = _asgi_run([
        {"type": "http.request", "body": b"123", "more_body": True},
        {"type": "http.request", "body": b"456", "more_body": False},
    ])
    assert calls == []  # route/decoder/DB never called
    assert responses[0]["status"] == 413
    data = json.loads(responses[1]["body"])
    assert data["error"]["code"] == "REQUEST_TOO_LARGE"
    assert data["request_id"] == "unit-request"


def test_asgi_gate_rejects_declared_oversize_without_reading_request():
    calls, responses = _asgi_run(
        [], headers=[(b"content-length", b"9999")],
    )
    assert calls == []
    assert responses[0]["status"] == 413


def test_asgi_gate_replays_chunked_body_unchanged():
    calls, responses = _asgi_run([
        {"type": "http.request", "body": b"123", "more_body": True},
        {"type": "http.request", "body": b"45", "more_body": False},
    ])
    assert calls == ["called", b"12345"]
    assert responses[0]["status"] == 204
