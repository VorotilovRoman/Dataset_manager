"""HTTP integration of Stage 3 Asset single-file SQL slice on migrated SQLite.

This does NOT claim S3 asset functionality or multi-file batch support.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.main import create_app

TOKEN = "test-token-change-me-123"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
API = "/api/v1"


def make_client(tmp_path, **overrides):
    settings = Settings(
        _env_file=None, storage_mode="sql",
        database_url=f"sqlite:///{tmp_path / 'assets_http.sqlite3'}",
        api_token=TOKEN, **overrides,
    )
    return TestClient(create_app(settings))


def make_image(fmt="PNG", *, mode="RGB"):
    with Image.new(mode, (12, 9), (30, 80, 110) if mode == "RGB" else 2048) as img, BytesIO() as target:
        img.save(target, format=fmt)
        return target.getvalue()


def new_project(client, slug):
    response = client.post(
        f"{API}/projects", headers=AUTH,
        json={"name": "Asset project", "slug": slug},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def upload(client, project_id, image: bytes, *, filename="test.png", mime="image/png",
           display_name=None):
    data = None if display_name is None else {"display_name": display_name}
    return client.post(
        f"{API}/projects/{project_id}/assets",
        headers=AUTH,
        files={"file": (filename, image, mime)},
        data=data,
    )


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["details"], dict)
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_upload_original_preview_metadata_and_reuse_across_projects(tmp_path):
    with make_client(tmp_path) as client:
        p1, p2 = new_project(client, "assets-p1"), new_project(client, "assets-p2")
        original = make_image()
        checksum = hashlib.sha256(original).hexdigest()
        first = upload(client, p1, original)
        assert first.status_code == 201, first.text
        info = first.json()
        assert info["asset_created"] and info["link_created"]
        assert info["asset"]["sha256"] == checksum
        assert info["asset"]["mime_type"] == "image/png"
        assert info["asset"]["byte_size"] == len(original)
        assert info["asset"]["width"] == 12
        assert info["asset"]["height"] == 9
        assert info["asset"]["bit_depth"] == 8
        asset_id = info["asset"]["id"]
        assert first.headers["Location"] == f"{API}/assets/{asset_id}"
        assert first.headers["X-Content-SHA256"] == checksum

        metadata = client.get(f"{API}/assets/{asset_id}", headers=AUTH)
        assert metadata.status_code == 200
        assert metadata.json() == info["asset"]
        raw = client.get(f"{API}/assets/{asset_id}/file", headers=AUTH)
        assert raw.status_code == 200
        assert raw.content == original
        assert raw.headers["Content-Type"] == "image/png"
        assert raw.headers["X-Content-SHA256"] == checksum
        assert "attachment" in raw.headers["Content-Disposition"]
        assert len(raw.content) == int(raw.headers["Content-Length"])
        preview = client.get(f"{API}/assets/{asset_id}/thumbnail", headers=AUTH)
        assert preview.status_code == 200
        assert preview.headers["Content-Type"] == "image/webp"
        with Image.open(BytesIO(preview.content)) as image:
            assert image.format == "WEBP"

        repeated = upload(client, p1, original)
        assert repeated.status_code == 200, repeated.text
        assert repeated.json()["asset_created"] is False
        assert repeated.json()["link_created"] is False
        other = upload(client, p2, original, display_name="second-project.png")
        assert other.status_code == 201, other.text
        assert other.json()["asset"]["id"] == asset_id
        assert other.json()["asset_created"] is False
        assert other.json()["link_created"] is True

        assert client.delete(f"{API}/projects/{p1}/assets/{asset_id}", headers=AUTH).status_code == 204
        assert client.get(f"{API}/assets/{asset_id}/file", headers=AUTH).content == original
        assert_error(client.delete(f"{API}/projects/{p1}/assets/{asset_id}", headers=AUTH),
                     404, "ASSET_LINK_NOT_FOUND")


def test_invalid_content_extension_and_decode_fail_safely(tmp_path):
    with make_client(tmp_path) as client:
        project = new_project(client, "invalid-images")
        image = make_image()
        assert_error(upload(client, project, image, filename="false.jpg"),
                     415, "FILE_EXTENSION_MISMATCH")
        assert_error(upload(client, project, image, mime="image/jpeg"),
                     415, "MIME_MISMATCH")
        assert_error(upload(client, project, b"not-an-image"),
                     422, "INVALID_IMAGE")
        assert_error(upload(client, project, b""),
                     422, "EMPTY_IMAGE")
        assert_error(upload(client, project, image, filename="../traversal.png"),
                     422, "INVALID_FILENAME")


def test_upload_max_bytes_and_nonexistent_project(tmp_path):
    data = make_image()
    with make_client(tmp_path, max_upload_bytes=len(data) - 1) as client:
        p = new_project(client, "small-limit")
        assert_error(upload(client, p, data), 413, "IMAGE_TOO_LARGE")
    with make_client(tmp_path) as client:
        assert_error(upload(client, str(uuid4()), data), 404, "PROJECT_NOT_FOUND")


def test_16_bit_tiff_is_downloaded_identically(tmp_path):
    data = make_image("TIFF", mode="I;16")
    with make_client(tmp_path) as client:
        p = new_project(client, "tiff-original")
        response = upload(client, p, data, filename="точный.tif", mime="image/tiff")
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["asset"]["bit_depth"] == 16
        assert body["asset"]["frame_count"] == 1
        raw = client.get(f"{API}/assets/{body['asset']['id']}/file", headers=AUTH)
        assert raw.content == data
        assert hashlib.sha256(raw.content).hexdigest() == body["asset"]["sha256"]
        assert "filename*=UTF-8''" in raw.headers["Content-Disposition"]


def test_protected_endpoints_and_missing_assets(tmp_path):
    with make_client(tmp_path) as client:
        p = new_project(client, "protected-assets")
        image = make_image()
        assert_error(client.post(
            f"{API}/projects/{p}/assets",
            files={"file": ("x.png", image, "image/png")},
        ), 401, "HTTP_401")
        asset_id = str(uuid4())
        assert_error(client.get(f"{API}/assets/{asset_id}", headers=AUTH),
                     404, "ASSET_NOT_FOUND")
        assert_error(client.get(f"{API}/assets/{asset_id}/file", headers=AUTH),
                     404, "ASSET_NOT_FOUND")
        assert_error(client.get(f"{API}/assets/{asset_id}/thumbnail", headers=AUTH),
                     404, "ASSET_NOT_FOUND")
        assert_error(client.delete(f"{API}/projects/{p}/assets/{asset_id}", headers=AUTH),
                     404, "ASSET_LINK_NOT_FOUND")
        assert_error(client.get(f"{API}/assets/{asset_id}"), 401, "HTTP_401")


def test_openapi_has_real_multipart_and_download_paths(tmp_path):
    with make_client(tmp_path) as client:
        paths = client.get("/openapi.json").json()["paths"]
        upload_spec = paths["/api/v1/projects/{project_id}/assets"]["post"]
        assert "multipart/form-data" in upload_spec["requestBody"]["content"]
        assert "/api/v1/assets/{asset_id}/file" in paths
        assert "/api/v1/assets/{asset_id}/thumbnail" in paths
        assert "/api/v1/projects/{project_id}/assets/{asset_id}" in paths


def test_s3_provider_uses_real_autonomous_asset_repository(monkeypatch):
    """S3 Asset endpoints never invoke SQL and persist actual original bytes."""
    from app import main as main_module
    from app.storage.s3.backend import S3Backend
    from tests.contract.test_s3_storage import MemoryS3Client, s3_settings

    settings = s3_settings()
    fake = MemoryS3Client()
    monkeypatch.setattr(
        main_module, "make_storage_backend",
        lambda _settings: S3Backend(settings, client=fake),
    )
    from app.storage.sql import backend as sql_module
    monkeypatch.setattr(
        sql_module, "SQLBackend",
        lambda *_: (_ for _ in ()).throw(AssertionError("S3 accessed SQL")),
    )
    original = make_image()
    with TestClient(create_app(settings)) as client:
        project = new_project(client, "s3-asset-live")
        response = upload(client, project, original)
        assert response.status_code == 201, response.text
        asset_id = response.json()["asset"]["id"]
        assert response.json()["asset_created"] is True
        assert client.get(
            f"{API}/assets/{asset_id}/file", headers=AUTH,
        ).content == original
        preview = client.get(f"{API}/assets/{asset_id}/thumbnail", headers=AUTH)
        assert preview.status_code == 200 and preview.headers["Content-Type"] == "image/webp"
        page = client.get(f"{API}/projects/{project}/assets", headers=AUTH)
        assert page.status_code == 200 and page.json()["total"] == 1
        assert client.delete(
            f"{API}/projects/{project}/assets/{asset_id}", headers=AUTH,
        ).status_code == 204
        assert client.get(f"{API}/projects/{project}/assets", headers=AUTH).json()["total"] == 0
        assert client.get(f"{API}/assets/{asset_id}/file", headers=AUTH).content == original
        assert_error(client.get(f"{API}/assets/{uuid4()}", headers=AUTH), 404, "ASSET_NOT_FOUND")
    assert any("/blobs/assets/" in key for key in fake.objects)
    assert any("/blobs/previews/" in key for key in fake.objects)



def test_sqlite_original_download_uses_incremental_verified_spool(tmp_path, monkeypatch):
    """The SQLite HTTP path must not call whole-BLOB read_original()."""
    from uuid import UUID
    from app.storage.sql.asset_repository import SQLAssetRepository

    with make_client(tmp_path) as client:
        project = new_project(client, "sqlite-incremental-download")
        original = make_image("TIFF")
        result = upload(client, project, original, filename="original.tif",
                        mime="image/tiff")
        assert result.status_code == 201
        aid = UUID(result.json()["asset"]["id"])
        repo = client.app.state.assets._repository
        assert isinstance(repo, SQLAssetRepository)

        def no_legacy(_asset_id):
            raise AssertionError("SQLite GET must not materialize full LargeBinary")

        monkeypatch.setattr(repo, "read_original", no_legacy)
        owned = repo.open_verified_sqlite_original(aid, chunk_bytes=7)
        try:
            assert owned.read(3) + owned.read() == original
        finally:
            owned.close()
        response = client.get(f"{API}/assets/{aid}/file", headers=AUTH)
        assert response.status_code == 200, response.text
        assert response.content == original
        assert response.headers["Content-Length"] == str(len(original))
        assert response.headers["X-Content-SHA256"] == hashlib.sha256(original).hexdigest()


def test_sqlite_corrupt_original_fails_before_http_stream(tmp_path):
    """Same-length BLOB corruption must return JSON 503, never HTTP 200."""
    from sqlalchemy import update
    from app.storage.sql.models import asset_blobs

    with make_client(tmp_path) as client:
        project = new_project(client, "sqlite-corrupt-download")
        original = make_image()
        result = upload(client, project, original)
        assert result.status_code == 201
        aid = result.json()["asset"]["id"]
        bad = bytearray(original)
        bad[len(bad) // 2] ^= 1
        with client.app.state.storage.engine.begin() as conn:
            conn.execute(
                update(asset_blobs).where(asset_blobs.c.asset_id == aid)
                .values(data=bytes(bad)),
            )
        response = client.get(f"{API}/assets/{aid}/file", headers=AUTH)
        assert_error(response, 503, "ASSET_INTEGRITY_ERROR")
        assert response.headers["Content-Type"].startswith("application/json")


def test_sqlite_missing_blob_fails_before_http_stream(tmp_path):
    from sqlalchemy import delete
    from app.storage.sql.models import asset_blobs

    with make_client(tmp_path) as client:
        project = new_project(client, "sqlite-missing-blob")
        result = upload(client, project, make_image())
        assert result.status_code == 201
        aid = result.json()["asset"]["id"]
        with client.app.state.storage.engine.begin() as conn:
            conn.execute(delete(asset_blobs).where(asset_blobs.c.asset_id == aid))
        assert_error(client.get(f"{API}/assets/{aid}/file", headers=AUTH),
                     503, "ASSET_INTEGRITY_ERROR")



def test_verified_sqlite_response_releases_spool_after_complete_send():
    """Normal ASGI streaming preserves bytes and closes the temporary file."""
    import asyncio
    import io
    from app.api.v1.assets import VerifiedSQLiteDownloadResponse

    class Tracked(io.BytesIO):
        closes = 0

        def close(self):
            self.closes += 1
            super().close()

    source = Tracked(b"immutable-original")
    emitted = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        emitted.append(message)

    async def exercise():
        response = VerifiedSQLiteDownloadResponse(
            source, chunk_bytes=4, media_type="image/png",
        )
        await response(
            {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
             "method": "GET", "path": "/api/v1/assets/id/file", "headers": []},
            receive, send,
        )

    asyncio.run(exercise())
    payload = b"".join(item["body"] for item in emitted
                       if item["type"] == "http.response.body")
    assert payload == b"immutable-original"
    assert source.closed and source.closes >= 1
    assert max(len(item["body"]) for item in emitted
               if item["type"] == "http.response.body") <= 4


@pytest.mark.parametrize("cancel_at", ["headers", "body"])
def test_verified_sqlite_response_releases_spool_when_client_disconnects(cancel_at):
    """Cancel before reading or after first chunk: both must close the file."""
    import asyncio
    import io
    from app.api.v1.assets import VerifiedSQLiteDownloadResponse

    class Tracked(io.BytesIO):
        closes = 0

        def close(self):
            self.closes += 1
            super().close()

    source = Tracked(b"file-contents")
    observed = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        observed.append(message["type"])
        if (cancel_at == "headers" and message["type"] == "http.response.start"
                or cancel_at == "body" and message["type"] == "http.response.body"):
            raise asyncio.CancelledError()

    async def exercise():
        response = VerifiedSQLiteDownloadResponse(
            source, chunk_bytes=4, media_type="image/tiff",
        )
        await response(
            {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
             "method": "GET", "path": "/api/v1/assets/id/file", "headers": []},
            receive, send,
        )

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(exercise())
    assert source.closed
    assert source.closes >= 1
    assert observed and observed[0] == "http.response.start"



def test_sqlite_temp_spool_full_is_507_before_http_200_and_closes(tmp_path, monkeypatch):
    """Disk quota exhaustion is not corrupt-blob 503 or a partial HTTP 200."""
    import errno
    import io
    from app.storage.sql.asset_repository import SQLAssetRepository

    with make_client(tmp_path) as client:
        project = new_project(client, "sqlite-temp-disk-full")
        original = make_image()
        result = upload(client, project, original)
        assert result.status_code == 201
        aid = result.json()["asset"]["id"]
        repo = client.app.state.assets._repository
        assert isinstance(repo, SQLAssetRepository)
        created = []

        class FullSpool(io.BytesIO):
            def write(self, data):
                raise OSError(errno.ENOSPC, "test-only simulated disk full")

        def factory():
            source = FullSpool()
            created.append(source)
            return source

        monkeypatch.setattr(repo, "_verified_download_spool", factory)
        response = client.get(f"{API}/assets/{aid}/file", headers=AUTH)
        assert_error(response, 507, "TEMP_STORAGE_FULL")
        assert response.headers["Content-Type"].startswith("application/json")
        assert len(created) == 1 and created[0].closed

        # Storage remains unmodified and a successful retry is possible.
        monkeypatch.undo()
        again = client.get(f"{API}/assets/{aid}/file", headers=AUTH)
        assert again.status_code == 200 and again.content == original


def test_sqlite_temp_spool_creation_error_is_507(tmp_path, monkeypatch):
    """No temporary file can be allocated: return structured 507, not 500."""
    import errno
    from app.storage.sql.asset_repository import SQLAssetRepository

    with make_client(tmp_path) as client:
        project = new_project(client, "sqlite-temp-create-full")
        original = make_image()
        result = upload(client, project, original)
        assert result.status_code == 201
        aid = result.json()["asset"]["id"]
        repo = client.app.state.assets._repository
        assert isinstance(repo, SQLAssetRepository)

        def cannot_create():
            raise OSError(errno.ENOSPC, "test-only disk full")

        monkeypatch.setattr(repo, "_verified_download_spool", cannot_create)
        assert_error(client.get(f"{API}/assets/{aid}/file", headers=AUTH),
                     507, "TEMP_STORAGE_FULL")


def test_parallel_sqlite_original_reads_keep_independent_owned_spools(tmp_path, monkeypatch):
    """Parallel SQLite BLOB verification never shares or leaks an owned spool."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier, Lock
    from uuid import UUID
    from app.storage.sql.asset_repository import SQLAssetRepository

    with make_client(tmp_path) as client:
        project = new_project(client, "sqlite-parallel-verified-download")
        original = make_image("TIFF")
        result = upload(client, project, original, filename="parallel.tif",
                        mime="image/tiff")
        assert result.status_code == 201
        aid = UUID(result.json()["asset"]["id"])
        repo = client.app.state.assets._repository
        assert isinstance(repo, SQLAssetRepository)

        original_factory = repo._verified_download_spool
        owned = []
        lock = Lock()
        barrier = Barrier(4, timeout=20)

        def factory():
            f = original_factory()
            with lock:
                owned.append(f)
            return f

        monkeypatch.setattr(repo, "_verified_download_spool", factory)

        def reader(_index):
            stream = repo.open_verified_sqlite_original(aid, chunk_bytes=17)
            try:
                barrier.wait()
                return stream.read()
            finally:
                stream.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(reader, range(4)))
        assert results == [original] * 4
        assert len(owned) == 4 and len(set(map(id, owned))) == 4
        assert all(source.closed for source in owned)
        response = client.get(f"{API}/assets/{aid}/file", headers=AUTH)
        assert response.status_code == 200 and response.content == original
        assert len(owned) == 5 and all(source.closed for source in owned)


def test_optional_mime_filter_absent_succeeds_but_explicit_empty_is_422(tmp_path):
    """The Qt 'all formats' query must OMIT MIME, not serialize mime_type=''."""
    from urllib.parse import urlencode

    with make_client(tmp_path) as client:
        project = new_project(client, "optional-mime-filter")
        original = make_image()
        result = upload(client, project, original)
        assert result.status_code == 201
        for endpoint in (
            f"{API}/assets",
            f"{API}/projects/{project}/assets",
        ):
            unfiltered = client.get(endpoint + "?limit=20", headers=AUTH)
            assert unfiltered.status_code == 200, unfiltered.text
            assert unfiltered.json()["total"] == 1

            selected = client.get(
                endpoint + "?" + urlencode({"mime_type": "image/png"}),
                headers=AUTH,
            )
            assert selected.status_code == 200, selected.text
            assert selected.json()["total"] == 1

            assert_error(
                client.get(endpoint + "?mime_type=", headers=AUTH),
                422, "INVALID_MIME_FILTER",
            )
