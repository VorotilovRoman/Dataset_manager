"""Autonomous S3 Asset contracts: byte fidelity, isolation and crash recovery.

MemoryS3Client is intentionally NOT an end-to-end MinIO acceptance substitute.
No SQL database, filesystem or real network endpoint is touched here.
"""
from __future__ import annotations

import hashlib
import json
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

from app.domain.assets import AssetError, AssetListQuery
from app.imaging.inspection import prepare_image
from app.imaging.thumbnail import make_thumbnail
from app.storage.s3.asset_repository import S3AssetRepository
from app.storage.s3.backend import S3Backend
from app.storage.s3.catalog_repository import S3CatalogRepository
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings


def repo_pair(fake=None):
    fake = fake or MemoryS3Client()
    storage = S3Backend(s3_settings(), client=fake)
    storage.initialize()
    catalog = S3CatalogRepository(storage)
    catalog.initialize()
    repo = S3AssetRepository(storage, catalog)
    repo.initialize()
    return repo, catalog, fake


def new_project(catalog, slug):
    return catalog.create_project({
        "name": "Test project", "slug": slug, "description": None, "domain_id": None,
    })


def image_bytes(*, sixteen_bit=False, value=5):
    if sixteen_bit:
        image = Image.new("I;16", (12, 7), 1000 + value)
        format_name = "TIFF"
    else:
        image = Image.new("RGB", (12, 7), (value % 256, 60, 90))
        format_name = "PNG"
    with image, BytesIO() as stream:
        image.save(stream, format=format_name)
        return stream.getvalue()


def upload(repo, project_id, data, *, filename="original.png", display_name=None):
    with prepare_image(BytesIO(data), filename) as inspected:
        thumbnail = make_thumbnail(inspected)
        return repo.create_linked_asset(
            project_id, inspected.facts, inspected.stream, thumbnail,
            display_name=display_name,
        )


def assert_asset_error(code, fn):
    with pytest.raises(AssetError) as captured:
        fn()
    assert captured.value.code == code
    return captured.value


def test_s3_asset_original_preview_dedup_and_restart_without_sql(monkeypatch):
    from app.storage.sql import backend as sql_module
    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()).throw(AssertionError("S3 opened SQL")))
    repo, catalog, fake = repo_pair()
    a = new_project(catalog, "s3-asset-a")
    b = new_project(catalog, "s3-asset-b")
    original = image_bytes()
    first = upload(repo, a.id, original, filename="МОДУЛЬ.png")
    repeated = upload(repo, a.id, original, filename="duplicate.png")
    other = repo.link_existing_asset(b.id, first.asset_id, display_name="ПЛАТА.png")
    assert first.asset_created and first.link_created
    assert not repeated.asset_created and not repeated.link_created
    assert not other.asset_created and other.link_created
    assert first.asset_id == repeated.asset_id == other.asset_id
    assert repo.read_original(first.asset_id) == original
    assert repo.get_asset(first.asset_id).facts.sha256 == hashlib.sha256(original).hexdigest()
    assert repo.list_assets(AssetListQuery(q="модуль")).total == 1
    assert repo.list_assets(AssetListQuery(q="плата")).total == 0
    page = repo.list_assets(AssetListQuery(project_id=b.id, q="плата"))
    assert page.total == 1 and page.items[0].display_name == "ПЛАТА.png"
    thumb = repo.read_thumbnail(first.asset_id)
    with Image.open(BytesIO(thumb.data)) as image:
        assert image.format == "WEBP"
    assert len([k for k in fake.objects if "/blobs/assets/" in k]) == 1
    assert len([k for k in fake.objects if "/blobs/previews/" in k]) == 1
    actions = [
        json.loads(value)["action"]
        for key, value in fake.objects.items()
        if "/records/audit/" in key
        and json.loads(value).get("entity_type") == "asset"
    ]
    assert sorted(actions) == ["create", "link", "link"]

    restarted, restarted_catalog, _ = repo_pair(fake)
    assert restarted_catalog.get_project(a.id) is not None
    assert restarted.read_original(first.asset_id) == original
    assert restarted.list_assets(AssetListQuery(project_id=b.id)).total == 1
    restarted.unlink_asset(a.id, first.asset_id)
    assert restarted.list_assets(AssetListQuery(project_id=a.id)).total == 0
    assert restarted.read_original(first.asset_id) == original
    assert_asset_error(
        "ASSET_LINK_NOT_FOUND", lambda: restarted.unlink_asset(a.id, first.asset_id),
    )
    reread, _, _ = repo_pair(fake)
    assert reread.list_assets(AssetListQuery(project_id=b.id)).total == 1
    assert reread.read_original(first.asset_id) == original
    assert json.loads(fake.objects["idm/v1/system/schema.json"])["schema_version"] == 1


def test_s3_asset_16_bit_original_integrity_and_thumbnail():
    repo, catalog, fake = repo_pair()
    project = new_project(catalog, "s3-asset-tiff")
    original = image_bytes(sixteen_bit=True)
    result = upload(repo, project.id, original, filename="глубина.tif")
    assert repo.read_original(result.asset_id) == original
    assert repo.get_asset(result.asset_id).facts.bit_depth == 16
    with Image.open(BytesIO(repo.read_thumbnail(result.asset_id).data)) as preview:
        assert preview.format == "WEBP"
    key = next(k for k in fake.objects if "/blobs/assets/" in k)
    fake.objects[key] = b"corrupt"
    assert_asset_error(
        "ASSET_INTEGRITY_ERROR", lambda: repo.read_original(result.asset_id),
    )
    second = new_project(catalog, "s3-asset-tiff-other")
    assert_asset_error(
        "ASSET_INTEGRITY_ERROR",
        lambda: repo.link_existing_asset(second.id, result.asset_id),
    )
    assert repo.list_assets(AssetListQuery(project_id=second.id)).total == 0


def test_s3_assets_do_not_fetch_binary_during_listing(monkeypatch):
    repo, catalog, fake = repo_pair()
    p = new_project(catalog, "s3-gallery")
    for i in range(25):
        upload(repo, p.id, image_bytes(value=i), filename=f"part-{i:03d}.png")
    calls = []
    original_get = fake.get_object

    def watched_get(*, Bucket, Key):
        calls.append(Key)
        return original_get(Bucket=Bucket, Key=Key)

    with monkeypatch.context() as patch:
        patch.setattr(fake, "get_object", watched_get)
        for limit in (1, 20, 100):
            page = repo.list_assets(AssetListQuery(project_id=p.id, limit=limit))
            assert page.total == 25 and len(page.items) == min(limit, 25)
    assert calls == []


@pytest.mark.parametrize("failure", [
    "source", "preview", "journal", "journal-after-write",
    "asset-doc", "link-doc", "audit", "delete-intent",
])
def test_s3_asset_uncertain_write_fails_closed_and_recovers(monkeypatch, failure):
    repo, catalog, fake = repo_pair()
    p = new_project(catalog, "s3-fault")
    bytes_ = image_bytes()
    original_put, original_delete = fake.put_object, fake.delete_object
    once = {"failed": False}

    def put(*, Bucket, Key, Body, **kwargs):
        category = {
            "source": "/blobs/assets/",
            "preview": "/blobs/previews/",
            "journal": "/system/assets/transactions/",
            "journal-after-write": "/system/assets/transactions/",
            "asset-doc": "/records/assets/",
            "link-doc": "/records/asset_links/",
            "audit": "/records/audit/",
        }.get(failure, "<no-match>")
        if category in Key and not once["failed"]:
            once["failed"] = True
            if failure == "journal-after-write":
                original_put(Bucket=Bucket, Key=Key, Body=Body, **kwargs)
            raise OSError("injected S3 put failure")
        return original_put(Bucket=Bucket, Key=Key, Body=Body, **kwargs)

    def delete(*, Bucket, Key):
        if (failure == "delete-intent" and "/system/assets/transactions/" in Key
                and not once["failed"]):
            once["failed"] = True
            raise OSError("injected S3 delete failure")
        return original_delete(Bucket=Bucket, Key=Key)

    with monkeypatch.context() as patch:
        patch.setattr(fake, "put_object", put)
        patch.setattr(fake, "delete_object", delete)
        error = assert_asset_error(
            "ASSET_WRITE_UNCERTAIN", lambda: upload(repo, p.id, bytes_),
        )
    assert error.status == 503 and once["failed"]
    assert_asset_error(
        "ASSET_RECOVERY_REQUIRED", lambda: repo.list_assets(AssetListQuery()),
    )

    # Recovery replays committed intent; failures before intent leave orphaned
    # binary, but no published metadata/link and no fake success response.
    restored, restored_catalog, _ = repo_pair(fake)
    count = restored.list_assets(AssetListQuery()).total
    assert count == (0 if failure in {"source", "preview", "journal"} else 1)
    assert restored_catalog.get_project(p.id) is not None
    if count:
        aid = restored.list_assets(AssetListQuery()).items[0].asset.id
        assert restored.read_original(aid) == bytes_
    assert not any("/system/assets/transactions/" in k for k in fake.objects)


def test_s3_asset_link_fault_recovered_without_duplicate_binary(monkeypatch):
    repo, catalog, fake = repo_pair()
    p1 = new_project(catalog, "s3-link-before")
    p2 = new_project(catalog, "s3-link-after")
    original = image_bytes()
    saved = upload(repo, p1.id, original)
    original_put = fake.put_object
    seen = {"failed": False}

    def corrupt_link(*, Bucket, Key, Body, **kwargs):
        if "/records/asset_links/" in Key and not seen["failed"]:
            seen["failed"] = True
            raise OSError("injected link failure")
        return original_put(Bucket=Bucket, Key=Key, Body=Body, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(fake, "put_object", corrupt_link)
        assert_asset_error(
            "ASSET_WRITE_UNCERTAIN",
            lambda: repo.link_existing_asset(p2.id, saved.asset_id),
        )
    restarted, _, _ = repo_pair(fake)
    assert restarted.list_assets(AssetListQuery(project_id=p2.id)).total == 1
    assert restarted.read_original(saved.asset_id) == original
    assert len([k for k in fake.objects if "/blobs/assets/" in k]) == 1


def test_s3_asset_bad_metadata_fails_startup_without_mutating_data():
    repo, catalog, fake = repo_pair()
    p = new_project(catalog, "s3-corrupt")
    saved = upload(repo, p.id, image_bytes())
    key = f"idm/v1/records/assets/{saved.asset_id}.json"
    fake.objects[key] = b'{"broken":true}'
    with pytest.raises((ValueError, KeyError)):
        repo_pair(fake)
    assert fake.objects[key] == b'{"broken":true}'


def test_s3_asset_project_validation_and_safe_display_name():
    repo, catalog, _ = repo_pair()
    p = new_project(catalog, "s3-safe-name")
    saved = upload(repo, p.id, image_bytes())
    assert_asset_error(
        "PROJECT_NOT_FOUND",
        lambda: repo.link_existing_asset(uuid4(), saved.asset_id),
    )
    assert_asset_error(
        "ASSET_NOT_FOUND",
        lambda: repo.link_existing_asset(p.id, uuid4()),
    )
    assert_asset_error(
        "INVALID_FILENAME",
        lambda: repo.link_existing_asset(p.id, saved.asset_id,
                                         display_name="../unsafe.png"),
    )
