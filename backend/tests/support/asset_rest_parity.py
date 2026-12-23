"""Provider-neutral Stage 3 Asset REST acceptance.

Exactly the same assertions must pass for migrated SQLite, real PostgreSQL 17,
in-memory S3 and disposable real S3/SILO. No provider branches are permitted.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
from uuid import UUID, uuid4

from PIL import Image

from tests.integration.test_asset_api import API, AUTH, assert_error, make_image, new_project, upload


def _another_png() -> bytes:
    with Image.new("RGB", (14, 10), (201, 37, 14)) as picture, BytesIO() as output:
        picture.save(output, format="PNG")
        return output.getvalue()


def _tiff() -> bytes:
    return make_image("TIFF", mode="I;16")


def exercise_asset_rest_parity(client) -> None:
    """Run the identical HTTP contract on one disposable, empty provider."""
    p1 = new_project(client, "parity-images-one")
    p2 = new_project(client, "parity-images-two")
    source = make_image()
    extra = _another_png()
    deep = _tiff()
    digest = hashlib.sha256(source).hexdigest()

    created = upload(client, p1, source, filename="МОДУЛЬ.png")
    assert created.status_code == 201, created.text
    asset = created.json()["asset"]
    aid = asset["id"]
    UUID(aid)
    assert asset["sha256"] == digest
    assert (asset["width"], asset["height"], asset["bit_depth"]) == (12, 9, 8)
    assert (created.json()["asset_created"], created.json()["link_created"]) == (True, True)
    assert created.headers["Location"] == f"{API}/assets/{aid}"
    assert created.headers["X-Content-SHA256"] == digest
    assert upload(client, p1, source, filename="duplicate.png").status_code == 200

    batch = client.post(
        f"{API}/projects/{p1}/assets/batch",
        headers=AUTH,
        files=[
            ("files", ("repeat.png", source, "image/png")),
            ("files", ("corrupt.png", b"not an image", "image/png")),
            ("files", ("depth.tif", deep, "image/tiff")),
            ("files", ("unique.png", extra, "image/png")),
        ],
    )
    assert batch.status_code == 200, batch.text
    result = batch.json()
    assert (result["total"], result["success"], result["failed"]) == (4, 3, 1)
    assert [item["status"] for item in result["items"]] == [
        "already_linked", "error", "created", "created",
    ]
    assert result["items"][1]["error"]["code"] == "INVALID_IMAGE"
    assert result["items"][0]["asset"]["id"] == aid
    tiff_id = result["items"][2]["asset"]["id"]
    other_id = result["items"][3]["asset"]["id"]
    assert len({aid, tiff_id, other_id}) == 3
    assert result["items"][2]["asset"]["bit_depth"] == 16

    for asset_id, original, mime in [
        (aid, source, "image/png"),
        (tiff_id, deep, "image/tiff"),
        (other_id, extra, "image/png"),
    ]:
        metadata = client.get(f"{API}/assets/{asset_id}", headers=AUTH)
        assert metadata.status_code == 200, metadata.text
        assert metadata.json()["sha256"] == hashlib.sha256(original).hexdigest()
        raw = client.get(f"{API}/assets/{asset_id}/file", headers=AUTH)
        assert raw.status_code == 200, raw.text
        assert raw.content == original
        assert raw.headers["Content-Type"] == mime
        assert raw.headers["X-Content-SHA256"] == hashlib.sha256(original).hexdigest()
        preview = client.get(f"{API}/assets/{asset_id}/thumbnail", headers=AUTH)
        assert preview.status_code == 200, preview.text
        assert preview.headers["Content-Type"] == "image/webp"
        with Image.open(BytesIO(preview.content)) as image:
            assert image.format == "WEBP"

    linked = client.post(
        f"{API}/projects/{p2}/assets/{aid}", headers=AUTH,
        json={"display_name": "ПЛАТА.png"},
    )
    assert linked.status_code == 201, linked.text
    assert linked.json()["asset"]["id"] == aid
    assert linked.json()["link_created"] is True
    membership_response = client.get(f"{API}/assets/{aid}/memberships", headers=AUTH)
    assert membership_response.status_code == 200
    assert {item["project_id"] for item in membership_response.json()["items"]} == {p1, p2}
    for offset in range(3):
        page = client.get(f"{API}/assets/{aid}/memberships?limit=1&offset={offset}", headers=AUTH).json()
        assert (page["total"], page["limit"], page["offset"]) == (2, 1, offset)
        assert page["items"] == membership_response.json()["items"][offset:offset + 1]
    assert client.get(f"{API}/assets/{aid}/memberships").status_code == 401
    integrity = client.get(f"{API}/assets/{aid}/integrity", headers=AUTH)
    assert integrity.status_code == 200 and integrity.json()["ok"]
    assert integrity.json()["memberships"] == 2
    display = client.get(f"{API}/assets/{tiff_id}/display", headers=AUTH)
    assert display.status_code == 200 and display.headers["Content-Type"] == "image/png"
    with Image.open(BytesIO(display.content)) as view:
        assert view.size == (12, 9) and view.format == "PNG"
    assert client.get(f"{API}/assets/{tiff_id}/file", headers=AUTH).content == deep
    metadata = client.get(f"{API}/assets/{aid}/metadata", headers=AUTH)
    assert metadata.status_code == 200 and metadata.json()["revision"] == 1
    assert metadata.headers["ETag"] == '"rev-1"'
    assert_error(client.patch(f"{API}/assets/{aid}", headers=AUTH,
                             json={"description": "Описание"}), 428, "PRECONDITION_REQUIRED")
    updated = client.patch(f"{API}/assets/{aid}",
                           headers={**AUTH, "If-Match": '"rev-1"'},
                           json={"description": "Описание"})
    assert updated.status_code == 200 and updated.json()["revision"] == 2
    assert updated.headers["ETag"] == '"rev-2"'
    assert_error(client.patch(f"{API}/assets/{aid}",
                             headers={**AUTH, "If-Match": '"rev-1"'},
                             json={"description": "old"}), 412, "REVISION_MISMATCH")
    assert client.patch(f"{API}/assets/{aid}", headers={**AUTH, "If-Match": '"rev-2"'},
                        json={"sha256": "x"}).status_code == 422
    assert client.get(f"{API}/assets/{aid}/metadata", headers=AUTH).json()["description"] == "Описание"
    assert client.get(f"{API}/assets/{aid}", headers=AUTH).json() == asset
    assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == source
    report = client.get(f"{API}/admin/assets/integrity", headers=AUTH, params={"limit": 2})
    assert report.status_code == 200 and report.json()["ok"]
    assert report.json()["total"] == 3 and len(report.json()["items"]) == 2
    duplicate_link = client.post(
        f"{API}/projects/{p2}/assets/{aid}", headers=AUTH,
        json={"display_name": "ignored.png"},
    )
    assert duplicate_link.status_code == 200 and not duplicate_link.json()["link_created"]

    page = client.get(f"{API}/assets", headers=AUTH, params={
        "sort": "original_filename", "limit": 2, "offset": 0,
    })
    second = client.get(f"{API}/assets", headers=AUTH, params={
        "sort": "original_filename", "limit": 2, "offset": 2,
    })
    assert page.status_code == 200 and second.status_code == 200
    assert (page.json()["total"], second.json()["total"]) == (3, 3)
    filenames = [
        item["asset"]["original_filename"]
        for reply in (page, second) for item in reply.json()["items"]
    ]
    assert filenames == ["depth.tif", "unique.png", "МОДУЛЬ.png"]
    assert len({i["asset"]["id"] for r in (page, second) for i in r.json()["items"]}) == 3

    assert client.get(f"{API}/assets", headers=AUTH, params={
        "q": "модуль",
    }).json()["total"] == 1
    assert client.get(f"{API}/assets", headers=AUTH, params={
        "q": "плата",
    }).json()["total"] == 0
    assert client.get(f"{API}/assets", headers=AUTH, params={
        "mime_type": "image/png",
    }).json()["total"] == 2
    assert client.get(f"{API}/assets", headers=AUTH, params={
        "mime_type": "image/tiff",
    }).json()["total"] == 1

    project_list = client.get(f"{API}/projects/{p2}/assets", headers=AUTH, params={
        "q": "плата",
    })
    assert project_list.status_code == 200, project_list.text
    assert project_list.json()["total"] == 1
    assert project_list.json()["items"][0]["display_name"] == "ПЛАТА.png"
    assert project_list.json()["items"][0]["asset"]["original_filename"] == "МОДУЛЬ.png"
    assert client.get(f"{API}/projects/{p1}/assets", headers=AUTH).json()["total"] == 3

    assert_error(client.get(f"{API}/assets"), 401, "HTTP_401")
    assert_error(
        client.get(f"{API}/assets", headers=AUTH, params={"sort": "not_a_field"}),
        422, "INVALID_SORT",
    )
    assert_error(
        upload(client, p1, source, filename="wrong.jpg", mime="image/jpeg"),
        415, "FILE_EXTENSION_MISMATCH",
    )
    assert_error(
        client.post(f"{API}/projects/{p2}/assets/{uuid4()}", headers=AUTH, json={}),
        404, "ASSET_NOT_FOUND",
    )

    removed = client.delete(f"{API}/projects/{p1}/assets/{aid}", headers=AUTH)
    assert removed.status_code == 204 and removed.content == b""
    assert {item["project_id"] for item in client.get(f"{API}/assets/{aid}/memberships", headers=AUTH).json()["items"]} == {p2}
    assert client.get(f"{API}/projects/{p1}/assets", headers=AUTH).json()["total"] == 2
    assert client.get(f"{API}/projects/{p2}/assets", headers=AUTH).json()["total"] == 1
    assert client.get(f"{API}/assets", headers=AUTH).json()["total"] == 3
    assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == source
    assert_error(
        client.delete(f"{API}/projects/{p1}/assets/{aid}", headers=AUTH),
        404, "ASSET_LINK_NOT_FOUND",
    )
