"""Closeout: full-pixel TIFF and SQLite incremental writes, no full source read."""
from io import BytesIO
import hashlib
from uuid import UUID

from PIL import Image

from tests.integration.test_asset_api import API, AUTH, make_client, new_project, upload


def test_full_display_larger_than_thumbnail(tmp_path):
    with Image.new("I;16", (640, 480), 3000) as image, BytesIO() as buf:
        image.save(buf, format="TIFF")
        data = buf.getvalue()
    with make_client(tmp_path) as client:
        project = new_project(client, "closeout-tiff")
        resp = upload(client, project, data, filename="large.tif", mime="image/tiff")
        assert resp.status_code == 201, resp.text
        aid = resp.json()["asset"]["id"]
        for kind, size in (("thumbnail", (320, 240)), ("display", (640, 480))):
            response = client.get(f"{API}/assets/{aid}/{kind}", headers=AUTH)
            assert response.status_code == 200, response.text
            with Image.open(BytesIO(response.content)) as pic:
                assert pic.size == size
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == data


def test_sqlite_repository_never_reads_unbounded(tmp_path):
    from app.imaging.inspection import prepare_image
    from app.imaging.thumbnail import make_thumbnail

    class Bounded(BytesIO):
        def read(self, size=-1):
            assert 0 < size <= 1024 * 1024
            return super().read(size)

    with Image.new("RGB", (640, 640), (1, 2, 3)) as image, BytesIO() as buf:
        image.save(buf, format="TIFF")
        data = buf.getvalue()
    with make_client(tmp_path) as client:
        pid = UUID(new_project(client, "closeout-stream"))
        with prepare_image(BytesIO(data), "large.tif") as prepared:
            thumb = make_thumbnail(prepared)
            repo = client.app.state.assets._repository
            result = repo.create_linked_asset(pid, prepared.facts, Bounded(data), thumb)
            with repo.open_verified_original(result.asset_id) as stream:
                assert hashlib.sha256(stream.read()).hexdigest() == prepared.facts.sha256



def test_integrity_page_reports_corrupt_preview_without_mutating(tmp_path):
    from sqlalchemy import update
    from app.storage.sql import models
    with make_client(tmp_path) as client:
        project = new_project(client, "closeout-corruption")
        with Image.new("RGB", (8, 6)) as image, BytesIO() as buf:
            image.save(buf, format="PNG")
            original = buf.getvalue()
        aid = upload(client, project, original).json()["asset"]["id"]
        with client.app.state.storage.engine.begin() as conn:
            conn.execute(update(models.asset_previews).where(
                models.asset_previews.c.asset_id == aid).values(data=b"corrupt"))
        report = client.get(f"{API}/admin/assets/integrity", headers=AUTH).json()
        assert not report["ok"]
        assert report["items"] == [{"asset_id": aid, "ok": False, "code": "PREVIEW_UNAVAILABLE"}]
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == original
        assert client.get(f"{API}/admin/assets/integrity", headers=AUTH).json() == report



def test_sqlite_metadata_compare_and_set_is_atomic(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from app.domain.catalog import CatalogError
    with make_client(tmp_path) as client:
        pid = new_project(client, "closeout-metadata-race")
        with Image.new("RGB", (8, 6)) as pic, BytesIO() as buf:
            pic.save(buf, format="PNG")
            original = buf.getvalue()
        aid = UUID(upload(client, pid, original).json()["asset"]["id"])
        repo = client.app.state.assets._repository

        def update(description):
            try:
                return repo.patch_user_metadata(aid, description, 1).revision
            except CatalogError as exc:
                assert exc.status == 412
                return 412

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(update, ["A", "B"]))
        assert sorted(results) == [2, 412]
        assert repo.get_user_metadata(aid).description in ("A", "B")
        with repo.open_verified_original(aid) as stream:
            assert stream.read() == original
