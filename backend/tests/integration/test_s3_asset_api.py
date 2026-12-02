"""Stage 3-D: real S3 Asset REST on an isolated in-memory object store.

This verifies no SQL fallback, wire parity, restart and ambiguous S3 writes.
Real MinIO and operational fault recovery remain separate acceptance gates.
"""
from __future__ import annotations

from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.integration.test_asset_api import API, AUTH, assert_error, make_image, new_project, upload


def s3_client(monkeypatch, fake, *, settings=None):
    from app import main as main_module
    settings = settings or s3_settings()
    monkeypatch.setattr(
        main_module, "make_storage_backend",
        lambda _: S3Backend(settings, client=fake),
    )
    return TestClient(create_app(settings))


def test_s3_rest_original_batch_search_attach_unlink_and_restart(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    from app.storage.sql import backend as sql_module
    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 accessed SQL")))
    fake = MemoryS3Client()
    original = make_image()
    with Image.new("I;16", (9, 6), 3000) as source, BytesIO() as buffer:
        source.save(buffer, format="TIFF")
        tiff = buffer.getvalue()

    with s3_client(monkeypatch, fake) as client:
        p1 = new_project(client, "s3-rest-owner")
        p2 = new_project(client, "s3-rest-second")
        first = upload(client, p1, original, filename="ПЛАТА.png")
        assert first.status_code == 201, first.text
        aid = first.json()["asset"]["id"]
        assert first.json()["asset"]["sha256"] == first.headers["X-Content-SHA256"]
        assert upload(client, p1, original).status_code == 200

        batch = client.post(
            f"{API}/projects/{p1}/assets/batch", headers=AUTH,
            files=[
                ("files", ("dup.png", original, "image/png")),
                ("files", ("bad.png", b"invalid", "image/png")),
                ("files", ("16bit.tif", tiff, "image/tiff")),
            ],
        )
        assert batch.status_code == 200, batch.text
        payload = batch.json()
        assert (payload["total"], payload["success"], payload["failed"]) == (3, 2, 1)
        assert [i["status"] for i in payload["items"]] == [
            "already_linked", "error", "created",
        ]
        assert payload["items"][1]["error"]["code"] == "INVALID_IMAGE"
        deep_id = payload["items"][2]["asset"]["id"]
        assert client.get(f"{API}/assets/{deep_id}/file", headers=AUTH).content == tiff
        assert payload["items"][2]["asset"]["bit_depth"] == 16
        assert client.get(f"{API}/assets", headers=AUTH).json()["total"] == 2
        assert client.get(f"{API}/assets", headers=AUTH, params={"q": "плата"}).json()["total"] == 1

        linked = client.post(
            f"{API}/projects/{p2}/assets/{aid}", headers=AUTH,
            json={"display_name": "СХЕМА.png"},
        )
        assert linked.status_code == 201, linked.text
        assert client.post(
            f"{API}/projects/{p2}/assets/{aid}", headers=AUTH,
            json={"display_name": "ignored.png"},
        ).status_code == 200
        project_list = client.get(
            f"{API}/projects/{p2}/assets", headers=AUTH, params={"q": "схема"},
        )
        assert project_list.status_code == 200 and project_list.json()["total"] == 1
        assert project_list.json()["items"][0]["display_name"] == "СХЕМА.png"

        thumb = client.get(f"{API}/assets/{aid}/thumbnail", headers=AUTH)
        assert thumb.status_code == 200
        with Image.open(BytesIO(thumb.content)) as preview:
            assert preview.format == "WEBP"

    with s3_client(monkeypatch, fake) as restarted:
        assert restarted.get(f"{API}/assets/{aid}/file", headers=AUTH).content == original
        assert restarted.get(f"{API}/assets/{deep_id}/file", headers=AUTH).content == tiff
        assert restarted.get(f"{API}/assets", headers=AUTH).json()["total"] == 2
        assert restarted.get(f"{API}/projects/{p2}/assets", headers=AUTH).json()["total"] == 1
        assert restarted.delete(
            f"{API}/projects/{p1}/assets/{aid}", headers=AUTH,
        ).status_code == 204
        assert restarted.get(f"{API}/projects/{p1}/assets", headers=AUTH).json()["total"] == 1
        assert restarted.get(f"{API}/assets/{aid}/file", headers=AUTH).content == original
        assert_error(
            restarted.get(f"{API}/assets/{uuid4()}", headers=AUTH),
            404, "ASSET_NOT_FOUND",
        )
        assert_error(
            restarted.post(f"{API}/projects/{p2}/assets/{uuid4()}", headers=AUTH, json={}),
            404, "ASSET_NOT_FOUND",
        )
    assert not list(tmp_path.iterdir())
    assert any("/records/assets/" in key for key in fake.objects)
    assert any("/blobs/assets/" in key for key in fake.objects)
    assert not any("/system/assets/transactions/" in key for key in fake.objects)


def test_s3_rest_uncertain_write_is_503_until_recovery(monkeypatch):
    fake = MemoryS3Client()
    original = make_image()
    with s3_client(monkeypatch, fake) as client:
        project = new_project(client, "s3-rest-fault")
        original_put = fake.put_object
        once = {"failed": False}
        def error_once(*, Bucket, Key, Body, **kwargs):
            if "/records/asset_links/" in Key and not once["failed"]:
                once["failed"] = True
                raise OSError("test simulated S3 connection failure")
            return original_put(Bucket=Bucket, Key=Key, Body=Body, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(fake, "put_object", error_once)
            first = upload(client, project, original)
        assert once["failed"]
        assert_error(first, 503, "ASSET_WRITE_UNCERTAIN")
        assert_error(
            client.get(f"{API}/assets", headers=AUTH),
            503, "ASSET_RECOVERY_REQUIRED",
        )
        assert client.get(f"{API}/projects", headers=AUTH).status_code == 503
        assert client.get(f"{API}/health/ready").status_code == 503
        assert client.get(f"{API}/storage/status", headers=AUTH).status_code == 503

    with s3_client(monkeypatch, fake) as recovered:
        assert recovered.get(f"{API}/health/ready").status_code == 200
        page = recovered.get(f"{API}/assets", headers=AUTH)
        assert page.status_code == 200 and page.json()["total"] == 1
        aid = page.json()["items"][0]["asset"]["id"]
        assert recovered.get(f"{API}/assets/{aid}/file", headers=AUTH).content == original
    assert not any("/system/assets/transactions/" in key for key in fake.objects)


def test_s3_rest_authentication_and_multipart_body_limits(monkeypatch):
    fake = MemoryS3Client()
    settings = s3_settings().model_copy(update={
        "max_upload_bytes": 128,
        "max_batch_bytes": 256,
        "max_http_multipart_overhead_bytes": 1024,
    })
    with s3_client(monkeypatch, fake, settings=settings) as client:
        project = new_project(client, "s3-rest-guard")
        assert_error(
            client.get(f"{API}/assets"),
            401, "HTTP_401",
        )
        assert_error(
            client.post(
                f"{API}/projects/{project}/assets",
                files={"file": ("data.png", make_image(), "image/png")},
            ),
            401, "HTTP_401",
        )
        assert client.get(f"{API}/projects/{project}/assets", headers=AUTH).json()["total"] == 0
        too_big = b"0" * 2048
        assert_error(client.post(
            f"{API}/projects/{project}/assets", headers=AUTH,
            files={"file": ("large.png", too_big, "image/png")},
        ), 413, "REQUEST_TOO_LARGE")
        assert_error(client.post(
            f"{API}/projects/{project}/assets/batch", headers=AUTH,
            files=[("files", ("large.png", too_big, "image/png"))],
        ), 413, "REQUEST_TOO_LARGE")
        assert not any("/blobs/assets/" in key for key in fake.objects)




def test_s3_metadata_journal_recovery_and_readiness(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        project = new_project(client, "closeout-metadata")
        aid = upload(client, project, make_image()).json()["asset"]["id"]
        original_put = fake.put_object

        def fail_audit(*, Bucket, Key, Body, **kwargs):
            if "/records/audit/" in Key:
                raise OSError("simulated metadata audit write failure")
            return original_put(Bucket=Bucket, Key=Key, Body=Body, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(fake, "put_object", fail_audit)
            result = client.patch(f"{API}/assets/{aid}",
                                  headers={**AUTH, "If-Match": '"rev-1"'},
                                  json={"description": "Recovered"})
        assert_error(result, 503, "ASSET_WRITE_UNCERTAIN")
        assert client.get(f"{API}/health/ready").status_code == 503
    with s3_client(monkeypatch, fake) as client:
        assert client.get(f"{API}/health/ready").status_code == 200
        assert client.get(f"{API}/assets/{aid}/metadata", headers=AUTH).json() == {
            "asset_id": aid, "description": "Recovered", "revision": 2,
        }
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()
    assert not any("/system/assets/transactions/" in key for key in fake.objects)
    import json
    metadata_audits = [
        json.loads(value) for key, value in fake.objects.items()
        if "/records/audit/" in key and json.loads(value).get("action") == "metadata_update"
    ]
    assert len(metadata_audits) == 1
