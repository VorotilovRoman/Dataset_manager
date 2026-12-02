"""Exact configured JSON byte limit, streamed and declared, plus ASGI disconnect."""
import asyncio
import json
from collections import deque

import pytest

from app.api.upload_body_limit import UploadBodyLimitMiddleware
from tests.integration.test_asset_api import API, AUTH, make_client, make_image, new_project, upload
from tests.support.annotation_parity import create_set

LIMIT = 4 * 1024 * 1024


@pytest.mark.parametrize("streamed", [False, True])
def test_real_annotation_body_boundary(tmp_path, streamed):
    with make_client(tmp_path, max_annotation_json_bytes=LIMIT) as client:
        pid = new_project(client, "boundary")
        aid = upload(client, pid, make_image()).json()["asset"]["id"]
        sid = create_set(client, pid, aid)["id"]
        raw = json.dumps({"base_revision_id": None, "image_labels": [], "objects": []}).encode()
        body = raw + b" " * (LIMIT - len(raw))
        def content(value):
            return (value[i:i+65536] for i in range(0, len(value), 65536)) if streamed else value
        headers = {**AUTH, "Content-Type": "application/json"}
        route = f"{API}/annotation-sets/{sid}/revisions"
        response = client.post(route, headers=headers, content=content(body + b" "))
        assert response.status_code == 413, response.text
        assert client.get(route, headers=AUTH).json()["total"] == 0
        response = client.post(route, headers=headers, content=content(body))
        assert response.status_code == 201, response.text
        assert client.get(route, headers=AUTH).json()["total"] == 1


def test_disconnected_annotation_body_never_reaches_route():
    called = []
    sent = []
    async def app(scope, receive, send):
        called.append(True)
    async def send(message):
        sent.append(message)
    events = deque([{"type": "http.request", "body": b"partial", "more_body": True},
                    {"type": "http.disconnect"}])
    async def receive():
        return events.popleft()
    gate = UploadBodyLimitMiddleware(app, single_limit=100, batch_limit=100, annotation_limit=LIMIT)
    asyncio.run(gate({"type": "http", "method": "POST",
                      "path": "/api/v1/annotation-sets/example/revisions", "headers": []}, receive, send))
    assert not called and not sent
