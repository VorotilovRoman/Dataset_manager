"""Stage 3-D S3/SILO acceptance against a disposable localhost MinIO.

Only scripts/run_stage3_minio_acceptance.py opts this module in. The runner
creates an isolated bucket inside its own --rm Docker container. NEVER point
these tests at a permanent MinIO/S3 endpoint.
"""
from __future__ import annotations

import hashlib
import os
import re
from io import BytesIO
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.main import create_app
from tests.integration.test_asset_api import API, AUTH, assert_error, make_image, new_project, upload

ENABLED = os.getenv("IDM_STAGE3_MINIO_ACCEPTANCE") == "1"
pytestmark = pytest.mark.skipif(
    not ENABLED, reason="Real S3 Asset acceptance requires disposable localhost MinIO runner",
)


@pytest.fixture
def settings():
    endpoint = os.getenv("IDM_STAGE3_MINIO_ENDPOINT", "")
    bucket = os.getenv("IDM_STAGE3_MINIO_BUCKET", "")
    access = os.getenv("IDM_STAGE3_MINIO_ACCESS", "")
    secret = os.getenv("IDM_STAGE3_MINIO_SECRET", "")
    target = urlsplit(endpoint)
    if not (
        target.scheme == "http"
        and target.hostname == "127.0.0.1"
        and target.port is not None
        and target.path == ""
        and target.query == ""
        and target.fragment == ""
        and target.username is None
        and re.fullmatch(r"idm-stage3-minio-[0-9a-f]{12}", bucket)
        and access.startswith("idm3_")
        and len(secret) >= 20
    ):
        pytest.fail("Refusing non-disposable or non-loopback real S3 acceptance target")
    return Settings(
        _env_file=None, storage_mode="s3",
        database_url="postgresql+psycopg://should-not-connect:invalid@127.0.0.1:1/forbidden",
        local_docker_autostart=False, local_docker_autocreate=False,
        s3_endpoint_url=endpoint, s3_bucket=bucket,
        s3_access_key=access, s3_secret_key=secret,
        s3_prefix="idm/stage3/" + uuid4().hex,
        api_token="test-token-change-me-123",
    )


def _png():
    return make_image()


def _tiff():
    with Image.new("I;16", (10, 7), 2048) as image, BytesIO() as target:
        image.save(target, format="TIFF")
        return target.getvalue()


def test_real_minio_original_preview_cross_project_and_restart(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    # Prove that S3-only setup/read/write never touches SQL.
    with monkeypatch.context() as patched:
        patched.setattr(sql_module, "SQLBackend", lambda *_: (
            _ for _ in ()).throw(AssertionError("MinIO Asset accessed SQL")))
        source = _png()
        deep = _tiff()
        with TestClient(create_app(settings)) as client:
            p1 = new_project(client, "live-minio-one")
            p2 = new_project(client, "live-minio-two")
            original = upload(client, p1, source, filename="МОДУЛЬ.png")
            assert original.status_code == 201, original.text
            aid = original.json()["asset"]["id"]
            assert original.json()["asset"]["sha256"] == hashlib.sha256(source).hexdigest()
            assert upload(client, p1, source, filename="duplicate.png").status_code == 200
            linked = client.post(
                f"{API}/projects/{p2}/assets/{aid}", headers=AUTH,
                json={"display_name": "ПЛАТА.png"},
            )
            assert linked.status_code == 201, linked.text
            assert client.post(
                f"{API}/projects/{p2}/assets/{aid}", headers=AUTH, json={},
            ).status_code == 200

            batch = client.post(
                f"{API}/projects/{p1}/assets/batch", headers=AUTH,
                files=[
                    ("files", ("duplicate.png", source, "image/png")),
                    ("files", ("broken.png", b"invalid", "image/png")),
                    ("files", ("16-bit.tif", deep, "image/tiff")),
                ],
            )
            assert batch.status_code == 200, batch.text
            body = batch.json()
            assert (body["total"], body["success"], body["failed"]) == (3, 2, 1)
            assert [entry["status"] for entry in body["items"]] == [
                "already_linked", "error", "created",
            ]
            tid = body["items"][2]["asset"]["id"]
            assert body["items"][2]["asset"]["bit_depth"] == 16
            assert client.get(f"{API}/assets/{tid}/file", headers=AUTH).content == deep
            assert client.get(f"{API}/assets", headers=AUTH).json()["total"] == 2
            assert client.get(f"{API}/assets", headers=AUTH, params={"q": "модуль"}).json()["total"] == 1
            project = client.get(
                f"{API}/projects/{p2}/assets", headers=AUTH,
                params={"q": "плата", "limit": 1},
            )
            assert project.status_code == 200 and project.json()["total"] == 1
            assert project.json()["items"][0]["display_name"] == "ПЛАТА.png"
            preview = client.get(f"{API}/assets/{aid}/thumbnail", headers=AUTH)
            assert preview.status_code == 200
            with Image.open(BytesIO(preview.content)) as img:
                assert img.format == "WEBP"
            prefix = settings.s3_prefix
            response = client.app.state.storage.client.list_objects_v2(
                Bucket=settings.s3_bucket, Prefix=prefix + "/blobs/assets/",
            )
            assert len(response.get("Contents", [])) == 2  # unique PNG + TIFF

        # New FastAPI application plus a new actual boto3 client: reloads
        # metadata, links and original blobs from the same S3 bucket.
        with TestClient(create_app(settings)) as restarted:
            assert restarted.get(f"{API}/assets/{aid}/file", headers=AUTH).content == source
            assert restarted.get(f"{API}/assets/{tid}/file", headers=AUTH).content == deep
            assert restarted.get(f"{API}/projects/{p2}/assets", headers=AUTH).json()["total"] == 1
            assert restarted.delete(
                f"{API}/projects/{p1}/assets/{aid}", headers=AUTH,
            ).status_code == 204
            assert restarted.get(f"{API}/projects/{p1}/assets", headers=AUTH).json()["total"] == 1
            assert restarted.get(f"{API}/assets/{aid}/file", headers=AUTH).content == source
            assert_error(restarted.get(f"{API}/assets/{uuid4()}", headers=AUTH),
                         404, "ASSET_NOT_FOUND")


def test_real_minio_link_failure_fails_closed_and_replays(settings, monkeypatch):
    with TestClient(create_app(settings)) as client:
        p = new_project(client, "real-minio-crash")
        client_s3 = client.app.state.storage.client
        original_put = client_s3.put_object
        fired = {"failed": False}

        def fail_once(**kwargs):
            if "/records/asset_links/" in kwargs["Key"] and not fired["failed"]:
                fired["failed"] = True
                raise OSError("injected after real MinIO staged source and journal")
            return original_put(**kwargs)

        with monkeypatch.context() as patched:
            patched.setattr(client_s3, "put_object", fail_once)
            failed = upload(client, p, _png())
        assert fired["failed"]
        assert_error(failed, 503, "ASSET_WRITE_UNCERTAIN")
        assert_error(client.get(f"{API}/assets", headers=AUTH),
                     503, "ASSET_RECOVERY_REQUIRED")
        assert client.get(f"{API}/projects", headers=AUTH).status_code == 503

    with TestClient(create_app(settings)) as recovered:
        listing = recovered.get(f"{API}/assets", headers=AUTH)
        assert listing.status_code == 200 and listing.json()["total"] == 1
        asset_id = listing.json()["items"][0]["asset"]["id"]
        assert recovered.get(f"{API}/assets/{asset_id}/file", headers=AUTH).content == _png()
        pending = recovered.app.state.storage.client.list_objects_v2(
            Bucket=settings.s3_bucket,
            Prefix=settings.s3_prefix + "/system/assets/transactions/",
        )
        assert pending.get("Contents", []) == []


def test_real_minio_integrity_detection_on_missing_original(settings):
    original = _png()
    with TestClient(create_app(settings)) as client:
        project = new_project(client, "real-minio-integrity")
        uploaded = upload(client, project, original)
        assert uploaded.status_code == 201, uploaded.text
        aid = uploaded.json()["asset"]["id"]
        source_key = settings.s3_prefix + "/blobs/assets/" + hashlib.sha256(original).hexdigest()
        s3 = client.app.state.storage.client
        s3.delete_object(Bucket=settings.s3_bucket, Key=source_key)
        assert_error(
            client.get(f"{API}/assets/{aid}/file", headers=AUTH),
            503, "ASSET_INTEGRITY_ERROR",
        )
        assert_error(
            upload(client, project, original),
            503, "ASSET_INTEGRITY_ERROR",
        )


def test_real_minio_stage3_asset_rest_parity(settings, monkeypatch):
    """Exact same REST contract as migrated SQLite, real PostgreSQL and fake S3."""
    from app.storage.sql import backend as sql_module
    from tests.support.asset_rest_parity import exercise_asset_rest_parity

    with monkeypatch.context() as isolated:
        isolated.setattr(
            sql_module, "SQLBackend",
            lambda *_: (_ for _ in ()).throw(AssertionError("MinIO accessed SQL")),
        )
        with TestClient(create_app(settings)) as client:
            exercise_asset_rest_parity(client)



def test_real_minio_injected_s3_transport_error_on_get_recovers(settings, monkeypatch):
    """Network-class S3 GET failure returns 503; restored real GET verifies SHA."""
    from botocore.exceptions import EndpointConnectionError

    original = _png()
    with TestClient(create_app(settings)) as client:
        project_id = new_project(client, "stage3-silo-get-fault")
        response = upload(client, project_id, original)
        assert response.status_code == 201
        asset_id = response.json()["asset"]["id"]
        s3 = client.app.state.storage.client
        original_get = s3.get_object
        fired = {"value": False}

        def disconnect_on_original(**kwargs):
            if "/blobs/assets/" in kwargs.get("Key", ""):
                fired["value"] = True
                raise EndpointConnectionError(endpoint_url=settings.s3_endpoint_url)
            return original_get(**kwargs)

        with monkeypatch.context() as patched:
            patched.setattr(s3, "get_object", disconnect_on_original)
            assert_error(
                client.get(f"{API}/assets/{asset_id}/file", headers=AUTH),
                503, "ASSET_INTEGRITY_ERROR",
            )
        assert fired["value"]
        ok = client.get(f"{API}/assets/{asset_id}/file", headers=AUTH)
        assert ok.status_code == 200
        assert ok.content == original
        assert ok.headers["X-Content-SHA256"] == hashlib.sha256(original).hexdigest()


def test_real_minio_injected_s3_transport_error_on_put_requires_restart(settings, monkeypatch):
    """An uncertain S3 PUT fails closed, then startup permits safe retry."""
    from botocore.exceptions import EndpointConnectionError

    original = _png()
    with TestClient(create_app(settings)) as client:
        project_id = new_project(client, "stage3-silo-put-fault")
        s3 = client.app.state.storage.client
        original_put = s3.put_object
        fired = {"value": False}

        def disconnect_original_put(**kwargs):
            if "/blobs/assets/" in kwargs.get("Key", ""):
                fired["value"] = True
                raise EndpointConnectionError(endpoint_url=settings.s3_endpoint_url)
            return original_put(**kwargs)

        with monkeypatch.context() as patched:
            patched.setattr(s3, "put_object", disconnect_original_put)
            assert_error(
                upload(client, project_id, original), 503,
                "ASSET_WRITE_UNCERTAIN",
            )
        assert fired["value"]
        assert_error(
            client.get(f"{API}/assets", headers=AUTH),
            503, "ASSET_RECOVERY_REQUIRED",
        )

    # Fresh app, same temporary real SILO objects: uncertain first PUT
    # never published an Asset/link, then a normal retry works.
    with TestClient(create_app(settings)) as restarted:
        page = restarted.get(f"{API}/assets", headers=AUTH)
        assert page.status_code == 200
        assert page.json()["total"] == 0
        retry = upload(restarted, project_id, original)
        assert retry.status_code == 201
        asset_id = retry.json()["asset"]["id"]
        downloaded = restarted.get(f"{API}/assets/{asset_id}/file", headers=AUTH)
        assert downloaded.status_code == 200 and downloaded.content == original
        assert downloaded.headers["X-Content-SHA256"] == hashlib.sha256(original).hexdigest()


def test_real_minio_stage4_annotations(settings, monkeypatch):
    from tests.support.annotation_parity import exercise_annotation_filters, exercise_annotation_parity, exercise_annotation_race

    exercise_annotation_free_s3_layout(settings)
    with TestClient(create_app(settings)) as client:
        sid, rid, aid = exercise_annotation_parity(client)
        exercise_annotation_race(client)
        exercise_annotation_filters(client)
        from tests.support.annotation_parity import exercise_annotation_cross_operations
        exercise_annotation_cross_operations(client)
        from tests.support.annotation_parity import exercise_annotation_security, exercise_annotation_display
        exercise_annotation_security(client)
        exercise_annotation_display(client)
        revision = client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json()
    with TestClient(create_app(settings)) as client:
        assert client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json() == revision
        assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()["latest_revision_id"] == rid
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()

    exercise_real_annotation_corruption(settings, sid, rid, aid, revision)
    exercise_reverse_annotation_gate(settings, monkeypatch, sid, rid, revision)


def _prefix_snapshot(backend):
    result = {}
    paginator = backend.client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=backend.bucket, Prefix=backend.prefix + "/"):
        for item in page.get("Contents", []):
            key = item["Key"]
            body = backend.client.get_object(Bucket=backend.bucket, Key=key)["Body"]
            try:
                result[key] = body.read()
            finally:
                body.close()
    return result


def exercise_annotation_free_s3_layout(settings):
    """Existing Stage3-compatible data layout, not execution of a historical binary."""
    from app.storage.s3.backend import S3Backend
    from tests.support.annotation_parity import new_class, create_set, payload, save

    observer = S3Backend(settings)
    try:
        with TestClient(create_app(settings)) as client:
            pid = new_project(client, "existing-layout")
            cid = new_class(client, pid)
            aid = upload(client, pid, make_image()).json()["asset"]["id"]
        before = _prefix_snapshot(observer)
        assert before and not any("/annotation_sets/" in k or "/annotation_revisions/" in k
                                  or "/system/annotations/" in k for k in before)
        with TestClient(create_app(settings)) as client:
            assert _prefix_snapshot(observer) == before
            assert client.get(f"{API}/projects/{pid}/assets/{aid}/annotation-sets", headers=AUTH).json()["total"] == 0
            assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()
            sid = create_set(client, pid, aid)["id"]
            saved = save(client, sid, payload(cid))
            assert saved.status_code == 201
        after = _prefix_snapshot(observer)
        assert all(after[k] == value for k, value in before.items())
        print("STAGE4 REAL S3 EXISTING ANNOTATION-FREE LAYOUT PASS", flush=True)
    finally:
        observer.close()


def exercise_real_annotation_corruption(settings, sid, rid, aid, revision):
    import json
    from app.domain.annotations import AnnotationError
    from app.storage.s3.backend import S3Backend

    observer = S3Backend(settings)
    try:
        before = _prefix_snapshot(observer)
        revkey = observer._key(f"records/annotation_revisions/{rid}.json")
        setkey = observer._key(f"records/annotation_sets/{sid}.json")
        for damage, key in (("missing", revkey), ("wrong_parent", revkey),
                            ("wrong_pointer", setkey), ("malformed_json", revkey)):
            original = before[key]
            try:
                if damage == "missing":
                    observer.client.delete_object(Bucket=observer.bucket, Key=key)
                else:
                    row = json.loads(original)
                    if damage == "wrong_parent":
                        row["parent_revision_id"] = rid
                    elif damage == "wrong_pointer":
                        row["latest_revision_id"] = None
                    raw = b"{" if damage == "malformed_json" else json.dumps(row).encode()
                    observer.client.put_object(Bucket=observer.bucket, Key=key,
                                               Body=raw, ContentType="application/json")
                damaged = _prefix_snapshot(observer)
                app = create_app(settings)
                try:
                    with pytest.raises((ValueError, AnnotationError)):
                        with TestClient(app):
                            pytest.fail("Corrupt real S3 history accepted")
                finally:
                    # Startup can fail before entering the application's yield/finally.
                    if hasattr(app.state, "storage"):
                        app.state.storage.close()
                assert _prefix_snapshot(observer) == damaged
            finally:
                observer.client.put_object(Bucket=observer.bucket, Key=key,
                                           Body=original, ContentType="application/json")
            assert _prefix_snapshot(observer) == before
            with TestClient(create_app(settings)) as client:
                assert client.get(f"{API}/health/ready").status_code == 200
                assert client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json() == revision
                assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()
            print(f"STAGE4 REAL S3 CORRUPTION {damage} PASS", flush=True)
        intent_key = observer._key(f"system/annotations/transactions/{uuid4()}.json")
        try:
            observer.client.put_object(Bucket=observer.bucket, Key=intent_key,
                                       Body=b'{"schema_version":1}', ContentType="application/json")
            damaged = _prefix_snapshot(observer)
            app = create_app(settings)
            try:
                with pytest.raises(ValueError, match="Invalid annotation intent"):
                    with TestClient(app):
                        pytest.fail("Malformed annotation intent accepted")
            finally:
                if hasattr(app.state, "storage"):
                    app.state.storage.close()
            assert _prefix_snapshot(observer) == damaged
        finally:
            observer.client.delete_object(Bucket=observer.bucket, Key=intent_key)
        assert _prefix_snapshot(observer) == before
        with TestClient(create_app(settings)) as client:
            assert client.get(f"{API}/health/ready").status_code == 200
            assert client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json() == revision
        print("STAGE4 REAL S3 CORRUPTION malformed_intent PASS", flush=True)
    finally:
        observer.close()


def exercise_reverse_annotation_gate(settings, monkeypatch, sid, rid, revision):
    """Real provider with injected client-side write failure, not a physical TCP cut."""
    from botocore.exceptions import EndpointConnectionError
    from tests.support.annotation_parity import save

    for component, target in (("catalog", "/system/catalog/transactions/"),
                              ("asset", "/blobs/assets/")):
        with TestClient(create_app(settings)) as client:
            project = new_project(client, "reverse-gate-" + component)
            s3 = client.app.state.storage.client
            actual_put = s3.put_object
            fired = []
            def fail(**kwargs):
                if target in kwargs["Key"]:
                    fired.append(kwargs["Key"])
                    raise EndpointConnectionError(endpoint_url=settings.s3_endpoint_url)
                return actual_put(**kwargs)
            with monkeypatch.context() as local:
                local.setattr(s3, "put_object", fail)
                if component == "catalog":
                    response = client.post(f"{API}/projects", headers=AUTH,
                                           json={"name":"Failed catalog", "slug":"failed-catalog"})
                else:
                    with Image.new("RGB", (17, 13), (12, 34, 56)) as image, BytesIO() as stream:
                        image.save(stream, format="PNG")
                        response = upload(client, project, stream.getvalue())
                assert response.status_code == 503 and fired
            assert client.get(f"{API}/health/ready").status_code == 503
            assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).status_code == 503
            assert client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).status_code == 503
            assert save(client, sid, {"base_revision_id":rid,"operation_id":str(uuid4()),
                                      "image_labels":[],"objects":[]}).status_code == 503
        with TestClient(create_app(settings)) as client:
            assert client.get(f"{API}/health/ready").status_code == 200
            assert client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json() == revision
            assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()["latest_revision_id"] == rid
        print(f"STAGE4 REAL S3 REVERSE GATE {component} PASS", flush=True)


def test_real_minio_stage5_datasets(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    from tests.integration.test_dataset_api import exercise_catalog, exercise_races
    from tests.integration.test_dataset_s3 import exercise_write_failure

    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 datasets accessed SQL")))
    def client_factory():
        return TestClient(create_app(settings))
    with client_factory() as client:
        from tests.integration.test_dataset_closeout import exercise_body_boundary, exercise_cross_races
        exercise_body_boundary(client)
        exercise_cross_races(client)
        url, version = exercise_catalog(client)
        exercise_races(client, sql_rollback=False)
    with client_factory() as client:
        assert client.get(url, headers=AUTH).json()["deleted_at"] is not None
        assert client.get(url + "/versions", headers=AUTH).json()["items"] == [version]
    for phase, after in (("intent", False), ("record", False), ("audit", True), ("delete", True)):
        exercise_write_failure(client_factory, monkeypatch, phase, after)
    from tests.integration.test_dataset_items import exercise_items, exercise_s3_item_failure
    with client_factory() as client:
        url, expected = exercise_items(client)
    with client_factory() as client:
        assert client.get(url, headers=AUTH).json() == expected
    exercise_s3_item_failure(client_factory, monkeypatch)
    from tests.integration.test_dataset_split import exercise_split
    with client_factory() as client:
        url, version = exercise_split(client)
    with client_factory() as client:
        assert client.get(url, headers=AUTH).json() == version
    from tests.integration.test_dataset_validation import exercise_validation
    with client_factory() as client:
        url, expected = exercise_validation(client)
    with client_factory() as client:
        response = client.post(url + "/validate", headers=AUTH,
                               json={"expected_revision": expected["revision"]})
        assert response.status_code == 200, response.text
        assert response.json() == expected
    from tests.integration.test_dataset_publication import exercise_publication, exercise_s3_publish_fault
    with client_factory() as client:
        url, published, items = exercise_publication(client)
    with client_factory() as client:
        assert client.get(url, headers=AUTH).json() == published
        assert client.get(url + "/items", headers=AUTH).json() == items
    for phase, after in (("intent", False), ("record", True), ("audit", False), ("delete", True)):
        exercise_s3_publish_fault(client_factory, monkeypatch, phase, after)
    from tests.integration.test_dataset_statistics import exercise_statistics, assert_s3_budget
    with client_factory() as client:
        url, expected = exercise_statistics(client)
        assert_s3_budget(client, url, expected, monkeypatch)
    with client_factory() as client:
        assert_s3_budget(client, url, expected, monkeypatch)
    from tests.integration.test_dataset_final_security import exercise_security, exercise_real_s3_corruption
    with client_factory() as client:
        exercise_security(client)
    import boto3
    from botocore.config import Config
    direct=boto3.client("s3",endpoint_url=os.environ["IDM_STAGE3_MINIO_ENDPOINT"],
                       aws_access_key_id=os.environ["IDM_STAGE3_MINIO_ACCESS"],
                       aws_secret_access_key=os.environ["IDM_STAGE3_MINIO_SECRET"],
                       config=Config(signature_version="s3v4",s3={"addressing_style":"path"}))
    try:
        isolated=settings.model_copy(update={"s3_prefix":"idm/stage3/"+uuid4().hex})
        exercise_real_s3_corruption(lambda:TestClient(create_app(isolated)),direct,
                                   isolated.s3_bucket,isolated.s3_prefix,monkeypatch)
    finally:
        direct.close()
    print("STAGE5 REAL S3 DATASET STATISTICS PASS", flush=True)


def test_real_minio_stage6_golden(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    from tests.support.stage6_corpus import exercise

    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 golden graph accessed SQL")))
    exercise(lambda: TestClient(create_app(settings)))


def test_real_minio_stage6_v2_documents(settings, monkeypatch):
    from app.storage.s3.backend import S3Backend
    from tests.support.stage6_v2_documents import exercise_bounded, exercise_faults

    backend = S3Backend(settings)
    try:
        backend.initialize()
        exercise_bounded(backend)
        exercise_faults(backend, monkeypatch)
    finally:
        backend.close()


def test_real_minio_stage6_v2_repository(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    from tests.support.stage6_v2_repository import (
        select_candidate, exercise_parity, exercise_history_io, exercise_recovery,
    )

    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 v2 accessed SQL")))
    select_candidate(monkeypatch)
    def factory():
        return TestClient(create_app(settings))
    exercise_parity(factory)
    exercise_history_io(factory, monkeypatch)
    exercise_recovery(factory, monkeypatch)


def test_real_minio_stage6_v2_layout(settings, monkeypatch):
    from app.storage.s3.backend import S3Backend
    from app.storage.sql import backend as sql_module
    from tests.support.stage6_layout import exercise_layout

    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 v2 layout accessed SQL")))
    backend = S3Backend(settings)
    try:
        exercise_layout(backend, lambda: TestClient(create_app(settings)))
    finally:
        backend.close()


def test_real_minio_stage6_legacy_preflight(settings, monkeypatch):
    from app.storage.s3.backend import S3Backend
    from app.storage.sql import backend as sql_module
    from tests.support.stage6_upgrade import exercise_preflight

    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 legacy preflight accessed SQL")))
    backend = S3Backend(settings)
    try:
        exercise_preflight(backend, lambda: TestClient(create_app(settings)))
    finally:
        backend.close()


def test_real_minio_stage6_legacy_copy(settings, monkeypatch, tmp_path):
    from app.storage.s3.backend import S3Backend
    from app.storage.sql import backend as sql_module
    from tests.support.stage6_upgrade_copy import exercise_copy

    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 legacy copy accessed SQL")))
    backend = S3Backend(settings)
    try:
        exercise_copy(backend, lambda: TestClient(create_app(settings)), tmp_path, monkeypatch)
    finally:
        backend.close()


def test_real_minio_stage6_legacy_cutover(settings, monkeypatch, tmp_path):
    from app.storage.s3.backend import S3Backend
    from app.storage.sql import backend as sql_module
    from tests.support.stage6_upgrade_cutover import exercise_cutover

    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 legacy cutover accessed SQL")))
    for rollback in (True, False):
        isolated = settings.model_copy(update={"s3_prefix": settings.s3_prefix + "/" + uuid4().hex})
        directory = tmp_path / ("rollback" if rollback else "postwrite")
        directory.mkdir()
        backend = S3Backend(isolated)
        try:
            exercise_cutover(backend, lambda: TestClient(create_app(isolated)), directory,
                             monkeypatch, rollback=rollback)
        finally:
            backend.close()


def test_real_minio_stage6_jobs(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    from app.storage.s3.backend import S3Backend
    from tests.support.stage6_jobs import exercise_s3
    monkeypatch.setattr(sql_module,"SQLBackend",lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 jobs accessed SQL")))
    storage=S3Backend(settings)
    try:
        exercise_s3(storage,monkeypatch)
    finally:
        storage.close()


def test_real_minio_stage6_job_blobs(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    from app.storage.s3.backend import S3Backend
    from tests.support.stage6_job_blobs import exercise_s3
    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 job blobs accessed SQL")))
    storage = S3Backend(settings)
    try:
        exercise_s3(storage, monkeypatch, large=True)
    finally:
        storage.close()


def test_real_minio_stage6_executor(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    from app.storage.s3.backend import S3Backend
    from tests.support.stage6_executor import exercise_s3
    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 executor accessed SQL")))
    storage = S3Backend(settings)
    try:
        exercise_s3(storage, monkeypatch)
    finally:
        storage.close()


def test_real_minio_stage6_jobs_api(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    from tests.support.stage6_jobs_api import exercise_api
    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 job API accessed SQL")))
    exercise_api(settings, monkeypatch)


def test_real_minio_stage6_d4_e(settings, monkeypatch):
    from app.storage.sql import backend as sql_module
    from app.storage.s3.backend import S3Backend
    from app.storage.s3.dataset_layout import activate_empty
    from tests.support.stage6_yolo_export import exercise_export
    from tests.support.stage6_jobs_tcp import exercise_tcp
    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 export accessed SQL")))
    # Both legacy and activated v2 layouts on independent disposable prefixes.
    exercise_export(settings)
    v2 = settings.model_copy(update={"s3_prefix": "idm/stage3/" + uuid4().hex})
    storage = S3Backend(v2)
    try:
        storage.initialize()
        assert activate_empty(storage)["schema_version"] == 2
    finally:
        storage.close()
    exercise_export(v2)
    physical = settings.model_copy(update={"s3_prefix": "idm/stage3/" + uuid4().hex})
    exercise_tcp(physical, monkeypatch)


def test_real_minio_stage6_fg(settings,tmp_path,monkeypatch):
    from app.storage.s3.backend import S3Backend
    from app.storage.s3.dataset_layout import activate_empty
    from app.storage.sql import backend as sql_module
    from tests.support.stage6_fg import exercise_fg
    monkeypatch.setattr(sql_module,"SQLBackend",lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 inventory accessed SQL")))
    v1=tmp_path/"v1"
    v1.mkdir()
    exercise_fg(settings,lambda:S3Backend(settings),v1,monkeypatch,large=False)
    v2=settings.model_copy(update={"s3_prefix":"idm/stage3/"+uuid4().hex})
    storage=S3Backend(v2)
    try:
        storage.initialize()
        assert activate_empty(storage)["schema_version"]==2
    finally:
        storage.close()
    dest=tmp_path/"v2"
    dest.mkdir()
    exercise_fg(v2,lambda:S3Backend(v2),dest,monkeypatch,large=True)

def test_real_minio_stage6_h(settings,tmp_path,monkeypatch):
    from app.storage.s3.backend import S3Backend
    from tests.support.stage6_h import transfer_dir,seed,export,restore,compare,s3_target,fresh_sqlite,s3_resume,source_corruption
    root=transfer_dir()
    seed(settings,tmp_path)
    source=S3Backend(settings)
    try:
        native=tmp_path/"native-silo-v1"
        export(source,native)
        source_corruption(source,native)
        with fresh_sqlite(tmp_path/"silo-to-sqlite.sqlite3") as (ts,target):
            restore(ts,target,native,"SILO->SQLite")
        for package,label in ((root/"sqlite-backup","SQLite->SILO"),
                              (root/"postgres-backup","PostgreSQL17->SILO"),
                              (native,"SILO->SILO")):
            ts=s3_target(settings)
            target=S3Backend(ts)
            try:
                restore(ts,target,package,label)
                if label=="SILO->SILO":
                    export(target,root/"silo-backup")
            finally:
                target.close()
        ts=s3_target(settings)
        target=S3Backend(ts)
        try:
            s3_resume(ts,target,native,monkeypatch)
        finally:
            target.close()
        compare(source,native)
    finally:
        source.close()


def _ensure_disposable_bucket(backend):
    """Provision a missing runner bucket; never recreate an existing bucket."""
    from botocore.exceptions import ClientError

    try:
        backend.client.head_bucket(Bucket=backend.bucket)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") not in {"404", "NoSuchBucket", "NotFound"}:
            raise
        backend.client.create_bucket(Bucket=backend.bucket)
        backend.client.head_bucket(Bucket=backend.bucket)


def test_real_minio_stage6_h2(settings,tmp_path,monkeypatch):
    from app.storage.s3.backend import S3Backend
    from tests.support.stage6_h import sqlite_settings,seed,s3_target
    from tests.support.stage6_h2 import exercise_cutover,kill_restore,tcp_restore
    # H.1 seeded the real provider via normal startup; H.2 starts from
    # SQLite, so explicitly provision only the disposable test bucket.
    # Do not initialize the target prefix (restore requires it empty).
    from urllib.parse import urlsplit
    endpoint=urlsplit(settings.s3_endpoint_url)
    assert endpoint.scheme=="http" and endpoint.hostname=="127.0.0.1" and endpoint.port
    assert settings.s3_bucket.startswith("idm-stage3-minio-")
    provision=S3Backend(settings)
    try:
        _ensure_disposable_bucket(provision)
    finally:
        provision.close()
    print("STAGE6 H2 DISPOSABLE BUCKET READY",flush=True)
    # SQLite fixture is deliberately local; the S3 target itself must use
    # no SQL fallback. Native SQLite is needed for cross-provider cutover.
    source=sqlite_settings(tmp_path/"source.sqlite3")
    seed(source,tmp_path)
    ts=s3_target(settings)
    target=S3Backend(ts)
    try:
        exercise_cutover(tmp_path,source,ts,target,monkeypatch)
    finally:
        target.close()
    ts=s3_target(settings)
    target=S3Backend(ts)
    try:
        kill_restore(tmp_path,ts,target,tmp_path/"package")
    finally:
        target.close()
    tcp_restore(settings,tmp_path/"package",monkeypatch)

def test_real_minio_stage6_h22(settings,tmp_path_factory,monkeypatch):
    # Keep UUID/SHA256 snapshot paths below MAX_PATH in nested Windows runs.
    tmp_path = tmp_path_factory.mktemp("h22")
    from urllib.parse import urlsplit
    from app.storage.s3.backend import S3Backend
    from app.storage.sql.backend import SQLBackend
    from tests.support.stage6_h import s3_target,compare
    from tests.support.stage6_h22 import sqlite_source,historical_roundtrip,repeated_cutover
    endpoint=urlsplit(settings.s3_endpoint_url)
    assert endpoint.scheme=="http" and endpoint.hostname=="127.0.0.1" and endpoint.port
    assert settings.s3_bucket.startswith("idm-stage3-minio-")
    source_settings,package=sqlite_source(tmp_path)
    source=SQLBackend(source_settings)
    ts=s3_target(settings)
    target=S3Backend(ts)
    try:
        _ensure_disposable_bucket(target)
        folder=tmp_path/"silo"
        folder.mkdir()
        historical_roundtrip(ts,target,package,folder,"SQLite->SILO->SQLite")
        repeated_cutover(tmp_path,source_settings,ts,package,monkeypatch)
        compare(source,package)
        compare(target,package)
    finally:
        target.close()
        source.close()

def test_real_minio_stage6_k(settings,tmp_path,monkeypatch):
    import os
    import pytest
    if os.environ.get("IDM_STAGE6_K_WORKLOAD")!="1":
        pytest.skip("K large workload requires explicit full gate; dedicated group verifies execution")
    from app.storage.s3.backend import S3Backend
    from app.storage.s3.dataset_layout import activate_empty
    from tests.support.stage6_k import exercise_large_export
    from app.storage.sql import backend as sql_module
    monkeypatch.setattr(sql_module,"SQLBackend",lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 K workload accessed SQL")))
    storage=S3Backend(settings)
    try:
        storage.initialize()
        assert activate_empty(storage)["schema_version"]==2
    finally:
        storage.close()
    exercise_large_export(settings,lambda:S3Backend(settings),tmp_path,monkeypatch)
