"""Stage 3-C SQL original/preview/link contracts on real Alembic SQLite."""
from __future__ import annotations

import hashlib
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from sqlalchemy import delete, func, select, update

from app.core.config import Settings
from app.domain.assets import AssetError
from app.imaging.inspection import prepare_image
from app.imaging.thumbnail import make_thumbnail
from app.storage.sql.asset_repository import SQLAssetRepository
from app.storage.sql.backend import SQLBackend
from app.storage.sql.catalog_repository import SQLCatalogRepository
from app.storage.sql.models import (
    asset_blobs, asset_previews, assets, audit_events, project_assets,
)


@pytest.fixture
def sql_assets(tmp_path):
    backend = SQLBackend(Settings(
        _env_file=None, storage_mode="sql",
        database_url=f"sqlite:///{tmp_path / 'assets.sqlite3'}",
        api_token="test-only-asset-repository-token",
    ))
    backend.initialize()  # Real Alembic upgrade, not create_all.
    catalog = SQLCatalogRepository(backend.engine)
    projects = [
        catalog.create_project({
            "name": f"Project {index}", "slug": f"asset-project-{index}",
            "description": None, "domain_id": None,
        })
        for index in (1, 2)
    ]
    try:
        yield backend, SQLAssetRepository(backend.engine), projects
    finally:
        backend.close()


def image_bytes(*, sixteen_bit: bool = False) -> bytes:
    if sixteen_bit:
        image = Image.new("I;16", (8, 5), 1024)
        ext = "TIFF"
    else:
        image = Image.new("RGB", (8, 5), (10, 20, 30))
        ext = "PNG"
    with image, BytesIO() as buffer:
        image.save(buffer, format=ext)
        return buffer.getvalue()


def put(repo, project_id, data=None, *, sixteen_bit=False, name=None):
    original = data if data is not None else image_bytes(sixteen_bit=sixteen_bit)
    filename = "original.tif" if sixteen_bit else "original.png"
    with prepare_image(BytesIO(original), filename) as prepared:
        preview = make_thumbnail(prepared)
        outcome = repo.create_linked_asset(
            project_id, prepared.facts, prepared.stream, preview,
            display_name=name,
        )
        return outcome, prepared.facts


def count(engine, table):
    with engine.connect() as conn:
        return conn.scalar(select(func.count()).select_from(table))


def test_asset_original_thumbnail_and_restart(sql_assets):
    backend, repo, projects = sql_assets
    original = image_bytes()
    result, facts = put(repo, projects[0].id, original)
    assert result.asset_created is True and result.link_created is True
    assert result.sha256 == hashlib.sha256(original).hexdigest()
    assert repo.read_original(result.asset_id) == original
    stored = repo.get_asset(result.asset_id)
    assert stored is not None and stored.facts == facts
    with Image.open(BytesIO(repo.read_thumbnail(result.asset_id).data)) as preview:
        assert preview.format == "WEBP"
    # Reading from a new repository uses persisted SQL, not a process cache.
    reopened = SQLAssetRepository(backend.engine)
    assert reopened.read_original(result.asset_id) == original
    assert count(backend.engine, assets) == 1
    assert count(backend.engine, asset_blobs) == 1
    assert count(backend.engine, asset_previews) == 1


def test_global_dedup_across_projects_and_unlink_preserves_blob(sql_assets):
    backend, repo, projects = sql_assets
    original = image_bytes()
    first, _ = put(repo, projects[0].id, original)
    again, _ = put(repo, projects[0].id, original)
    second, _ = put(repo, projects[1].id, original, name="another-name.png")
    assert first.asset_id == again.asset_id == second.asset_id
    assert (first.asset_created, first.link_created) == (True, True)
    assert (again.asset_created, again.link_created) == (False, False)
    assert (second.asset_created, second.link_created) == (False, True)
    assert count(backend.engine, assets) == 1
    assert count(backend.engine, asset_blobs) == 1
    assert count(backend.engine, asset_previews) == 1
    assert count(backend.engine, project_assets) == 2

    repo.unlink_asset(projects[0].id, first.asset_id)
    assert count(backend.engine, project_assets) == 1
    assert repo.read_original(first.asset_id) == original
    with pytest.raises(AssetError) as exc:
        repo.unlink_asset(projects[0].id, first.asset_id)
    assert (exc.value.status, exc.value.code) == (404, "ASSET_LINK_NOT_FOUND")


def test_injected_audit_failure_rolls_back_all_asset_rows(sql_assets, monkeypatch):
    backend, repo, projects = sql_assets
    old_audit_count = count(backend.engine, audit_events)
    def fail_audit(*args):
        raise RuntimeError("test-only audit failure")
    monkeypatch.setattr(repo, "_audit", fail_audit)
    with pytest.raises(RuntimeError, match="audit failure"):
        put(repo, projects[0].id)
    assert count(backend.engine, assets) == 0
    assert count(backend.engine, asset_blobs) == 0
    assert count(backend.engine, asset_previews) == 0
    assert count(backend.engine, project_assets) == 0
    assert count(backend.engine, audit_events) == old_audit_count


def test_changed_original_is_rejected_before_transaction(sql_assets):
    backend, repo, projects = sql_assets
    data = image_bytes()
    with prepare_image(BytesIO(data), "original.png") as prepared:
        thumb = make_thumbnail(prepared)
        prepared.stream.seek(0)
        prepared.stream.write(b"tampered")
        with pytest.raises(AssetError) as exc:
            repo.create_linked_asset(projects[0].id, prepared.facts,
                                     prepared.stream, thumb)
        assert (exc.value.status, exc.value.code) == (422, "SOURCE_CHANGED")
    assert count(backend.engine, assets) == 0


def test_missing_and_deleted_projects_rejected(sql_assets):
    backend, repo, projects = sql_assets
    with pytest.raises(AssetError) as exc:
        put(repo, uuid4())
    assert exc.value.code == "PROJECT_NOT_FOUND"
    SQLCatalogRepository(backend.engine).delete_project(projects[0].id, 1)
    with pytest.raises(AssetError) as exc:
        put(repo, projects[0].id)
    assert exc.value.code == "PROJECT_NOT_FOUND"
    assert count(backend.engine, assets) == 0


def test_corrupted_or_missing_original_detected_on_read(sql_assets):
    backend, repo, projects = sql_assets
    outcome, _ = put(repo, projects[0].id)
    with backend.engine.begin() as conn:
        conn.execute(update(asset_blobs).where(
            asset_blobs.c.asset_id == str(outcome.asset_id)
        ).values(data=b"invalid"))
    with pytest.raises(AssetError) as exc:
        repo.read_original(outcome.asset_id)
    assert (exc.value.status, exc.value.code) == (503, "ASSET_INTEGRITY_ERROR")


def test_missing_preview_reports_integrity_error(sql_assets):
    backend, repo, projects = sql_assets
    outcome, _ = put(repo, projects[0].id)
    with backend.engine.begin() as conn:
        conn.execute(delete(asset_previews).where(
            asset_previews.c.asset_id == str(outcome.asset_id)
        ))
    with pytest.raises(AssetError) as exc:
        repo.read_thumbnail(outcome.asset_id)
    assert (exc.value.status, exc.value.code) == (503, "PREVIEW_UNAVAILABLE")
    # A duplicate upload must not publish another link for an incomplete asset.
    with pytest.raises(AssetError) as exc:
        put(repo, projects[1].id)
    assert (exc.value.status, exc.value.code) == (503, "PREVIEW_UNAVAILABLE")
    assert count(backend.engine, project_assets) == 1


def test_16_bit_tiff_bytes_and_metadata_remain_unchanged(sql_assets):
    _, repo, projects = sql_assets
    data = image_bytes(sixteen_bit=True)
    outcome, facts = put(repo, projects[0].id, data, sixteen_bit=True)
    assert facts.bit_depth == 16
    assert repo.read_original(outcome.asset_id) == data
    assert repo.get_asset(outcome.asset_id).facts.bit_depth == 16
    assert repo.read_thumbnail(outcome.asset_id).mime_type == "image/webp"
