"""Small synthetic golden graph; no external files, real HTTP for every provider.

Role-normalized assertions are shared across providers. UUIDs and timestamps are
assigned by the actual API and compared exactly across reopen within a provider.
"""
from hashlib import sha256
from io import BytesIO
from uuid import uuid4

from PIL import Image

from tests.integration.test_asset_api import API, AUTH, new_project, upload, assert_error
from tests.integration.test_dataset_items import _create, _put
from tests.integration.test_dataset_publication import _command, _publish
from tests.support.annotation_parity import create_set, new_class, save, payload


def images():
    result = {}
    specs = [
        ("png", "PNG", "RGB", (30, 80, 110), "снимок.png", "image/png", 8, 1),
        ("png2", "PNG", "RGB", (31, 81, 111), "снимок.png", "image/png", 8, 1),
        ("jpeg", "JPEG", "RGB", (55, 81, 120), "oriented.jpg", "image/jpeg", 8, 1),
        ("webp", "WEBP", "RGB", (60, 90, 130), "web.webp", "image/webp", 8, 1),
        ("tiff16", "TIFF", "I;16", 2048, "deep.tiff", "image/tiff", 16, 1),
        ("tiffmulti", "TIFF", "RGB", (12, 34, 56), "multi.tiff", "image/tiff", 8, 2),
    ]
    for role, fmt, mode, color, filename, mime, depth, frames in specs:
        with Image.new(mode, (12, 9), color) as image, BytesIO() as out:
            options = {}
            if role == "jpeg":
                exif = Image.Exif()
                exif[274] = 6
                options["exif"] = exif
            if frames == 2:
                with Image.new("RGB", (12, 9), (90, 80, 70)) as second:
                    image.save(out, format=fmt, save_all=True, append_images=[second])
            else:
                image.save(out, format=fmt, **options)
            result[role] = (out.getvalue(), filename, mime, depth, frames)
    return result


def read(client, path):
    response = client.get(path, headers=AUTH)
    assert response.status_code == 200, (path, response.status_code)
    return response.json()


def exercise(factory):
    with factory() as client:
        p1 = new_project(client, "stage6-golden-" + uuid4().hex)
        p2 = new_project(client, "stage6-shared-" + uuid4().hex)
        raws, assets = {}, {}
        for role, (raw, name, mime, depth, frames) in images().items():
            response = upload(client, p1, raw, filename=name, mime=mime)
            assert response.status_code == 201, response.text
            asset = response.json()["asset"]
            assert (asset["width"], asset["height"], asset["bit_depth"], asset["frame_count"]) == (12, 9, depth, frames)
            assert asset["sha256"] == sha256(raw).hexdigest() and asset["byte_size"] == len(raw)
            assert asset["mime_type"] == mime
            assets[role] = asset["id"]
            raws[asset["id"]] = raw
        assert len(set(assets.values())) == 6
        aid = assets["png"]
        assert client.post(f"{API}/projects/{p2}/assets/{aid}", headers=AUTH, json={}).status_code == 201
        assert_error(upload(client, p1, b"invalid-image", filename="bad.png"), 422, "INVALID_IMAGE")
        c1, c2 = new_class(client, p1, "A"), new_class(client, p1, "B")
        sid = create_set(client, p1, aid)["id"]
        doc = payload(c1)
        doc["image_labels"].append({"class_id": c2})
        first = save(client, sid, doc)
        assert first.status_code == 201, first.text
        historical = first.json()
        def negative(set_id, base=None):
            response = save(client, set_id, {"base_revision_id": base, "operation_id": str(uuid4()),
                                             "image_labels": [], "objects": []})
            assert response.status_code == 201, response.text
            return response.json()
        latest = negative(sid, historical["id"])
        nsid = create_set(client, p1, assets["tiff16"])["id"]
        empty = negative(nsid)
        assert client.patch(f"{API}/classes/{c1}", headers={**AUTH, "If-Match": '"rev-1"'},
                            json={"name": "Renamed A"}).status_code == 200
        assert client.delete(f"{API}/classes/{c2}", headers={**AUTH, "If-Match": '"rev-1"'}).status_code == 204
        did, items_url = _create(client, p1)
        url = items_url.removesuffix("/items")
        parent = f"{API}/datasets/{did}"
        rows = [{"asset_id": a, "annotation_revision_id": historical["id"] if role == "png"
                 else empty["id"] if role == "tiff16" else None,
                 "split": "train" if role in ("png", "png2") else "val" if role in ("tiff16", "jpeg") else "test"}
                for role, a in assets.items()]
        assert _put(client, items_url, 1, rows).status_code == 200
        split = client.post(url + "/split", headers=AUTH,
                            json={"expected_revision": 2, "train": 50, "val": 25, "test": 25,
                                  "seed": "-9223372036854775808"})
        assert split.status_code == 200, split.text
        command = _command(split.json()["revision"], True)
        published = _publish(client, url, command)
        assert published.status_code == 200, published.text
        assert _publish(client, url, command).json() == published.json()
        assert published.json()["classes_snapshot"] == historical["classes_snapshot"]
        stats = read(client, url + "/stats")
        assert stats["totals"] == {"images": 6, "unstarted": 4, "empty": 1, "annotated": 1,
                                   "image_labels": 2, "bboxes": 1, "original_bytes": sum(map(len, raws.values()))}
        assert read(client, items_url)["total"] == 6
        draft = client.post(parent + "/versions", headers=AUTH,
                            json={"expected_revision": read(client, parent)["revision"]})
        assert draft.status_code == 201, draft.text
        draft_url = f"{API}/dataset-versions/{draft.json()['id']}"
        assert read(client, draft_url + "/items")["items"] == read(client, items_url)["items"]
        assert _put(client, draft_url + "/items", 1, []).status_code == 200
        assert client.delete(f"{API}/projects/{p1}/assets/{aid}", headers=AUTH).status_code == 204
        assert client.delete(parent + f'?expected_revision={read(client, parent)["revision"]}', headers=AUTH).status_code == 204
        paths = [parent, parent + "/versions", url, items_url, url + "/stats", draft_url,
                 draft_url + "/items", f"{API}/annotation-sets/{sid}",
                 f"{API}/annotation-revisions/{historical['id']}",
                 f"{API}/annotation-revisions/{latest['id']}", f"{API}/annotation-revisions/{empty['id']}"]
        snapshot = {path: read(client, path) for path in paths}
    with factory() as client:
        for path, expected in snapshot.items():
            assert read(client, path) == expected, path
        for asset, raw in raws.items():
            response = client.get(f"{API}/assets/{asset}/file", headers=AUTH)
            assert response.status_code == 200 and response.content == raw
            assert response.headers["X-Content-SHA256"] == sha256(raw).hexdigest()
        assert _publish(client, url, command).json() == published.json()
    print("STAGE6 GOLDEN GRAPH PASS - 6 originals, historical/empty/null pins, archived and draft versions, restart", flush=True)
    return snapshot, raws, url, command
