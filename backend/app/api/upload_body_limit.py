"""Bound upload HTTP request bodies *before* FastAPI parses multipart.

The ASGI receive stream is spooled to a bounded-memory temporary file with a
hard count of encoded bytes. On overflow, reject without invoking the route:
no partial images are committed. The temporary file is always cleaned up.
"""
from __future__ import annotations

import json
import re
import tempfile

from starlette.types import ASGIApp, Receive, Scope, Send

from app.domain.datasets import MAX_DATASET_JSON_BYTES

UPLOAD_PATH = re.compile(
    r"^/api/v1/projects/[^/]+/assets(?:/batch)?/?$"
)
ANNOTATION_PATH = re.compile(r"^/api/v1/annotation-sets(?:/[^/]+/revisions)?/?$")
DATASET_ITEMS_PATH = re.compile(r"^/api/v1/dataset-versions/[^/]+/items/?$")
DATASET_SPLIT_PATH = re.compile(r"^/api/v1/dataset-versions/[^/]+/(?:split|validate|publish)/?$")
REPLAY_CHUNK_BYTES = 1024 * 1024
SPOOL_MEMORY_BYTES = 8 * 1024 * 1024


class UploadBodyLimitMiddleware:
    def __init__(
        self, app: ASGIApp, *, single_limit: int, batch_limit: int,
        annotation_limit: int | None = None,
    ) -> None:
        self.app = app
        self.single_limit = single_limit
        self.batch_limit = batch_limit
        self.annotation_limit = annotation_limit

    @staticmethod
    async def _reject(scope: Scope, send: Send, status: int,
                      code: str, message: str) -> None:
        request_id = (scope.get("state") or {}).get("request_id", "")
        data = json.dumps({
            "error": {"code": code, "message": message, "details": {}},
            "request_id": request_id,
        }).encode("utf-8")
        await send({
            "type": "http.response.start", "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(data)).encode("ascii")),
            ],
        })
        await send({"type": "http.response.body", "body": data})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT"}:
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        dataset = (scope["method"] == "PUT" and DATASET_ITEMS_PATH.fullmatch(path)) or (
            scope["method"] == "POST" and DATASET_SPLIT_PATH.fullmatch(path))
        annotation = scope["method"] == "POST" and self.annotation_limit is not None and ANNOTATION_PATH.fullmatch(path)
        upload = scope["method"] == "POST" and UPLOAD_PATH.fullmatch(path)
        if not upload and not annotation and not dataset:
            await self.app(scope, receive, send)
            return

        limit = (MAX_DATASET_JSON_BYTES if dataset else self.annotation_limit if annotation else
                 self.batch_limit if path.rstrip("/").endswith("/batch") else self.single_limit)
        assert limit is not None
        label = "Dataset JSON" if dataset else "Annotation JSON" if annotation else "Multipart request"
        raw_length = [value for key, value in scope.get("headers", [])
                      if key.lower() == b"content-length"]
        if raw_length:
            try:
                declared = int(raw_length[0])
                if declared < 0:
                    raise ValueError("negative")
            except ValueError:
                await self._reject(scope, send, 400, "INVALID_CONTENT_LENGTH",
                                   "Invalid Content-Length")
                return
            if declared > limit:
                await self._reject(scope, send, 413, "REQUEST_TOO_LARGE",
                                   f"{label} exceeds configured limit")
                return

        # Temp spool never becomes the authoritative storage: the downstream
        # endpoint still uses ImageInspector and the chosen AssetRepository.
        with tempfile.SpooledTemporaryFile(max_size=SPOOL_MEMORY_BYTES, mode="w+b") as spool:
            total = 0
            while True:
                event = await receive()
                if event["type"] == "http.disconnect":
                    return
                if event["type"] != "http.request":
                    continue
                chunk = event.get("body", b"")
                total += len(chunk)
                if total > limit:
                    await self._reject(scope, send, 413, "REQUEST_TOO_LARGE",
                                       f"{label} exceeds configured limit")
                    return
                spool.write(chunk)
                if not event.get("more_body", False):
                    break

            spool.seek(0)
            body_finished = False

            async def replay() -> dict:
                nonlocal body_finished
                if body_finished:
                    # Do not busy-loop with empty http.request events.
                    return {"type": "http.disconnect"}
                part = spool.read(REPLAY_CHUNK_BYTES)
                body_finished = spool.tell() >= total
                return {
                    "type": "http.request", "body": part,
                    "more_body": not body_finished,
                }

            await self.app(scope, replay, send)
