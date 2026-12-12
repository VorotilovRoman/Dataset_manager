"""Stage 3-E: real migrated SQLite Asset pages, Unicode search and linking.

No SQL BLOB is fetched when listing metadata; repeated pagination is stable.
"""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from threading import get_ident
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import event, func, select, update

from app.domain.assets import AssetListQuery
from app.storage.sql.asset_repository import SQLAssetRepository
from app.storage.sql.models import assets, asset_blobs, project_assets
from tests.integration.test_asset_api import (
    API, AUTH, assert_error, make_client, make_image, new_project, upload,
)


def distinct_png(index: int) -> bytes:
    with Image.new(
        "RGB", (6, 4),
        (index & 255, (index >> 8) & 255, (index * 17) & 255),
    ) as image, BytesIO() as buffer:
        image.save(buffer, format="PNG")
        return buffer.getvalue()


def test_global_and_project_pages_count_distinct_assets(tmp_path):
    with make_client(tmp_path) as client:
        p1 = new_project(client, "list-project-one")
        p2 = new_project(client, "list-project-two")
        ids = []
        for i in range(23):
            created = upload(client, p1, distinct_png(i), filename=f"frame-{i:03}.png")
            assert created.status_code == 201, created.text
            ids.append(created.json()["asset"]["id"])
        linked = client.post(
            f"{API}/projects/{p2}/assets/{ids[0]}",
            headers=AUTH, json={"display_name": "second-project.png"},
        )
        assert linked.status_code == 201, linked.text
        assert linked.json()["link_created"] is True
        repeated = client.post(
            f"{API}/projects/{p2}/assets/{ids[0]}",
            headers=AUTH, json={"display_name": "ignored.png"},
        )
        assert repeated.status_code == 200
        assert not repeated.json()["link_created"]

        first = client.get(f"{API}/assets", headers=AUTH, params={
            "limit": 20, "offset": 0, "sort": "original_filename",
        })
        second = client.get(f"{API}/assets", headers=AUTH, params={
            "limit": 20, "offset": 20, "sort": "original_filename",
        })
        assert (first.status_code, second.status_code) == (200, 200)
        assert (first.json()["total"], second.json()["total"]) == (23, 23)
        seen = [i["asset"]["id"] for x in (first, second) for i in x.json()["items"]]
        assert len(seen) == 23 and len(set(seen)) == 23
        assert all(entry["display_name"] is None for entry in first.json()["items"])

        project_page = client.get(f"{API}/projects/{p2}/assets", headers=AUTH)
        assert project_page.status_code == 200
        assert project_page.json()["total"] == 1
        item = project_page.json()["items"][0]
        assert item["asset"]["id"] == ids[0]
        assert item["display_name"] == "second-project.png"
        assert item["project_id"] == p2
        assert item["added_at"] is not None

        assert client.delete(
            f"{API}/projects/{p2}/assets/{ids[0]}", headers=AUTH,
        ).status_code == 204
        assert client.get(f"{API}/projects/{p2}/assets", headers=AUTH).json()["total"] == 0
        assert client.get(f"{API}/assets", headers=AUTH).json()["total"] == 23
        with client.app.state.storage.engine.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(asset_blobs)) == 23


def test_unicode_casefold_search_by_original_and_project_display(tmp_path):
    with make_client(tmp_path) as client:
        p = new_project(client, "unicode-catalog")
        other = new_project(client, "unicode-second")
        original = upload(client, p, make_image(), filename="ЙОГА.png")
        assert original.status_code == 201, original.text
        aid = original.json()["asset"]["id"]
        attached = client.post(
            f"{API}/projects/{other}/assets/{aid}",
            headers=AUTH, json={"display_name": "СЛАЙД.png"},
        )
        assert attached.status_code == 201
        assert client.get(f"{API}/assets", headers=AUTH, params={"q": "йога"}).json()["total"] == 1
        assert client.get(f"{API}/assets", headers=AUTH, params={"q": "слайд"}).json()["total"] == 0
        by_display = client.get(f"{API}/projects/{other}/assets", headers=AUTH, params={"q": "слайд"})
        assert by_display.status_code == 200
        assert by_display.json()["total"] == 1
        assert by_display.json()["items"][0]["asset"]["id"] == aid
        assert client.get(f"{API}/projects/{p}/assets", headers=AUTH, params={"q": "слайд"}).json()["total"] == 0


def test_literal_wildcard_search_and_mime_filters(tmp_path):
    with make_client(tmp_path) as client:
        p = new_project(client, "wildcards")
        assert upload(client, p, make_image(), filename="100%_checked.png").status_code == 201
        assert upload(client, p, distinct_png(25), filename="100-more.png").status_code == 201
        response = client.get(f"{API}/assets", headers=AUTH, params={"q": "%_", "mime_type": "image/png"})
        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert response.json()["items"][0]["asset"]["original_filename"] == "100%_checked.png"
        assert_error(
            client.get(f"{API}/assets", headers=AUTH, params={"mime_type": "text/plain"}),
            422, "INVALID_MIME_FILTER",
        )
        assert_error(
            client.get(f"{API}/assets", headers=AUTH, params={"sort": "nonsense"}),
            422, "INVALID_SORT",
        )


def test_stable_tie_break_when_dates_equal(tmp_path):
    with make_client(tmp_path) as client:
        p = new_project(client, "tie-assets")
        for index in range(12):
            assert upload(client, p, distinct_png(index), filename=f"tie-{index}.png").status_code == 201
        stable = datetime(2026, 1, 1, tzinfo=timezone.utc)
        with client.app.state.storage.engine.begin() as conn:
            conn.execute(update(assets).values(created_at=stable))
        a = client.get(f"{API}/assets", headers=AUTH, params={"limit": 5, "offset": 0})
        b = client.get(f"{API}/assets", headers=AUTH, params={"limit": 5, "offset": 5})
        c = client.get(f"{API}/assets", headers=AUTH, params={"limit": 5, "offset": 10})
        ids = [i["asset"]["id"] for page in (a, b, c) for i in page.json()["items"]]
        assert ids == sorted(ids)
        assert len(ids) == len(set(ids)) == 12


def test_list_is_metadata_only_with_bounded_statement_count(tmp_path):
    with make_client(tmp_path) as client:
        p = new_project(client, "bounded-assets")
        for index in range(20):
            assert upload(client, p, distinct_png(index), filename=f"item-{index:03}.png").status_code == 201
        repo = SQLAssetRepository(client.app.state.storage.engine)
        statements = []
        # list_assets runs synchronously here. The job worker uses the same engine.
        caller = get_ident()

        def count_sql(_conn, _cursor, statement, _params, _context, _executemany):
            if get_ident() == caller and statement.lstrip().upper().startswith("SELECT"):
                statements.append(statement)

        event.listen(repo.engine, "before_cursor_execute", count_sql)
        try:
            page = repo.list_assets(AssetListQuery(limit=10))
            assert page.total == 20 and len(page.items) == 10
            assert len(statements) == 2
            assert not any("asset_blobs" in s or "asset_previews" in s for s in statements)
            statements.clear()
            page = repo.list_assets(AssetListQuery(project_id=UUID(p), limit=10))
            assert page.total == 20
            assert len(statements) == 3  # active project + COUNT + page SELECT
            assert not any("asset_blobs" in s or "asset_previews" in s for s in statements)
        finally:
            event.remove(repo.engine, "before_cursor_execute", count_sql)


def test_attach_unknown_asset_or_deleted_project(tmp_path):
    with make_client(tmp_path) as client:
        p = new_project(client, "unknown-asset")
        img = upload(client, p, make_image())
        assert img.status_code == 201
        aid = img.json()["asset"]["id"]
        assert_error(client.post(
            f"{API}/projects/{p}/assets/{uuid4()}", headers=AUTH, json={},
        ), 404, "ASSET_NOT_FOUND")
        assert_error(client.post(
            f"{API}/projects/{uuid4()}/assets/{aid}", headers=AUTH, json={},
        ), 404, "PROJECT_NOT_FOUND")
        assert_error(client.get(f"{API}/projects/{uuid4()}/assets", headers=AUTH),
                     404, "PROJECT_NOT_FOUND")
        assert_error(client.post(
            f"{API}/projects/{p}/assets/{aid}", headers=AUTH,
            json={"display_name": "../evil.png"},
        ), 422, "INVALID_FILENAME")


def test_attachment_rolls_back_on_audit_failure(tmp_path, monkeypatch):
    with make_client(tmp_path) as client:
        p = new_project(client, "attach-owner")
        p2 = new_project(client, "attach-target")
        uploaded = upload(client, p, make_image())
        assert uploaded.status_code == 201
        aid = uploaded.json()["asset"]["id"]
        repo = client.app.state.assets._repository
        def break_audit(*args):
            raise RuntimeError("test-only audit error")
        monkeypatch.setattr(repo, "_audit", break_audit)
        # Exercise the exact SQL transaction; TestClient re-raises
        # unexpected server errors by default even with a 500 handler.
        import pytest
        with pytest.raises(RuntimeError, match="test-only audit error"):
            repo.link_existing_asset(UUID(p2), UUID(aid))
        with client.app.state.storage.engine.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(project_assets)) == 1
        assert client.get(f"{API}/assets", headers=AUTH).json()["total"] == 1


def test_list_parameters_return_validation_error(tmp_path):
    with make_client(tmp_path) as client:
        assert_error(client.get(f"{API}/assets", headers=AUTH, params={"limit": 101}),
                     422, "VALIDATION_ERROR")
        assert_error(client.get(f"{API}/assets", headers=AUTH, params={"offset": -1}),
                     422, "VALIDATION_ERROR")
        assert_error(client.get(f"{API}/assets", headers=AUTH, params={"q": "x" * 201}),
                     422, "VALIDATION_ERROR")


def test_date_range_filters_and_soft_deleted_asset(tmp_path):
    with make_client(tmp_path) as client:
        p = new_project(client, "filtered-assets")
        response = upload(client, p, make_image())
        assert response.status_code == 201
        asset_id = response.json()["asset"]["id"]
        after = client.get(f"{API}/assets", headers=AUTH, params={
            "created_from": "2035-01-01T00:00:00+00:00",
        })
        assert after.status_code == 200 and after.json()["total"] == 0
        before = client.get(f"{API}/assets", headers=AUTH, params={
            "created_to": "2035-01-01T00:00:00+00:00",
        })
        assert before.status_code == 200 and before.json()["total"] == 1
        assert_error(client.get(f"{API}/assets", headers=AUTH, params={
            "created_from": "2035-01-01T00:00:00+00:00",
            "created_to": "2020-01-01T00:00:00+00:00",
        }), 422, "INVALID_DATE_RANGE")

        with client.app.state.storage.engine.begin() as conn:
            conn.execute(update(assets).where(
                assets.c.id == asset_id,
            ).values(deleted_at=datetime.now(timezone.utc)))
        assert client.get(f"{API}/assets", headers=AUTH).json()["total"] == 0
        assert_error(client.post(
            f"{API}/projects/{p}/assets/{asset_id}", headers=AUTH, json={},
        ), 404, "ASSET_NOT_FOUND")
        assert_error(client.get(f"{API}/assets/{asset_id}", headers=AUTH),
                     404, "ASSET_NOT_FOUND")
        # Logical deletion never mutates the global source blob itself.
        with client.app.state.storage.engine.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(asset_blobs)) == 1
