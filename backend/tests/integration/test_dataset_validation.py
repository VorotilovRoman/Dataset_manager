"""Stage 5-F validation: same historical policy in SQL and autonomous S3."""
from uuid import uuid4

import pytest

from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import API, AUTH, assert_error, make_client, new_project
from tests.integration.test_dataset_items import _asset, _create, _put
from tests.support.annotation_parity import create_set, new_class, payload, save


def _codes(report, severity):
    return {issue["code"] for issue in report["issues"] if issue["severity"] == severity}


def exercise_validation(client):
    pid = new_project(client, "validate-" + uuid4().hex)
    aid, aid2 = _asset(client, pid), _asset(client, pid, "TIFF")
    cid = new_class(client, pid)
    sid = create_set(client, pid, aid)["id"]
    sid2 = create_set(client, pid, aid2)["id"]
    first = save(client, sid, payload(cid))
    assert first.status_code == 201, first.text
    old = first.json()
    negative = save(client, sid2, {"base_revision_id": None, "operation_id": str(uuid4()),
                                    "image_labels": [], "objects": []})
    assert negative.status_code == 201, negative.text
    negative = negative.json()
    rename = client.patch(f"{API}/classes/{cid}", headers={**AUTH, "If-Match": '"rev-1"'},
                          json={"name": "Renamed", "color_hex": "#112233"})
    assert rename.status_code == 200, rename.text
    changed = save(client, sid2, payload(cid, negative["id"]))
    assert changed.status_code == 201, changed.text
    changed = changed.json()
    did, items_url = _create(client, pid)
    url = items_url.removesuffix("/items")
    durl = f"{API}/datasets/{did}"

    def check(revision, **policy):
        response = client.post(url + "/validate", headers=AUTH,
                               json={"expected_revision": revision, **policy})
        assert response.status_code == 200, response.text
        assert response.headers["ETag"] == f'"rev-{revision}"'
        report = response.json()
        assert report["revision"] == revision
        assert report["version_id"] == url.rsplit("/", 1)[-1]
        return report

    assert client.post(url + "/validate", json={"expected_revision": 1}).status_code == 401
    assert client.post(url + "/validate", headers=AUTH,
                       json={"expected_revision": 1, "allow_unannotated": "true"}).status_code == 422
    empty = check(1)
    assert not empty["valid"] and _codes(empty, "error") == {"EMPTY_DATASET"}
    assert _codes(empty, "warning") == {"EMPTY_SPLIT", "NO_CLASSES", "NO_OBJECTS"}
    assert empty["classes_snapshot"] == []
    assert _put(client, items_url, 1, [{"asset_id": aid, "split": "unassigned"},
                                      {"asset_id": aid2, "split": "val"}]).status_code == 200
    report = check(2)
    assert not report["valid"]
    assert _codes(report, "error") == {"UNASSIGNED_SPLIT", "UNANNOTATED_IMAGE"}
    assert report["annotation_counts"]["unstarted"] == 2
    assert not check(2, allow_unannotated=True)["valid"]
    manual = [{"asset_id": aid, "split": "train", "annotation_revision_id": old["id"]},
              {"asset_id": aid2, "split": "val"}]
    assert _put(client, items_url, 2, manual).status_code == 200
    assert not check(3)["valid"]
    allowed = check(3, allow_unannotated=True)
    assert allowed["valid"] and allowed["classes_snapshot"] == old["classes_snapshot"]
    assert "UNANNOTATED_IMAGE" in _codes(allowed, "warning")
    # The same UUID at incompatible historical class revisions is a blocker.
    conflicting = [manual[0], {**manual[1], "annotation_revision_id": changed["id"]}]
    assert _put(client, items_url, 3, conflicting).status_code == 200
    conflict = check(4)
    assert not conflict["valid"] and conflict["classes_snapshot"] == []
    assert _codes(conflict, "error") == {"CLASS_SNAPSHOT_CONFLICT"}
    assert any(i["class_id"] == cid for i in conflict["issues"] if i["severity"] == "error")
    # A saved empty revision is not an unannotated image. Current class archive
    # must not change the historical snapshot or block valid historical pins.
    fixed = [manual[0], {**manual[1], "annotation_revision_id": negative["id"]}]
    assert _put(client, items_url, 4, fixed).status_code == 200
    assert client.delete(f"{API}/classes/{cid}", headers={**AUTH, "If-Match": '"rev-2"'}).status_code == 204
    before = [client.get(p, headers=AUTH).json() for p in (durl, url, items_url)]
    valid = check(5)
    assert valid["valid"] and valid["classes_snapshot"] == old["classes_snapshot"]
    assert valid["annotation_counts"] == {"unstarted": 0, "empty": 1, "annotated": 1, "invalid": 0}
    assert valid["split_counts"] == {"train": 1, "val": 1, "test": 0, "unassigned": 0}
    assert valid == check(5)
    assert [client.get(p, headers=AUTH).json() for p in (durl, url, items_url)] == before
    assert_error(client.post(url + "/validate", headers=AUTH,
                             json={"expected_revision": 4}), 409, "DATASET_CONFLICT")
    assert client.delete(f"{API}/projects/{pid}/assets/{aid2}", headers=AUTH).status_code == 204
    detached = check(5)
    assert not detached["valid"] and "INVALID_DATASET_REFERENCE" in _codes(detached, "error")
    assert detached["annotation_counts"]["invalid"] == 1
    assert client.post(f"{API}/projects/{pid}/assets/{aid2}", headers=AUTH, json={}).status_code == 201
    assert check(5) == valid
    return url, valid


def test_sqlite_validation_and_restart(tmp_path):
    with make_client(tmp_path) as client:
        url, expected = exercise_validation(client)
    with make_client(tmp_path) as client:
        response = client.post(url + "/validate", headers=AUTH,
                               json={"expected_revision": expected["revision"]})
        assert response.status_code == 200 and response.json() == expected


def test_fake_s3_validation_and_restart(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        url, expected = exercise_validation(client)
        before = dict(fake.objects)
        assert client.post(url + "/validate", headers=AUTH,
                           json={"expected_revision": expected["revision"]}).json() == expected
        assert fake.objects == before
    with s3_client(monkeypatch, fake) as client:
        response = client.post(url + "/validate", headers=AUTH,
                               json={"expected_revision": expected["revision"]})
        assert response.status_code == 200 and response.json() == expected


def test_sqlite_validation_rejects_corrupt_snapshot(tmp_path):
    from sqlalchemy import update
    from app.storage.sql import models

    with make_client(tmp_path) as client:
        pid = new_project(client, "validate-corrupt")
        aid = _asset(client, pid)
        cid = new_class(client, pid)
        sid = create_set(client, pid, aid)["id"]
        saved = save(client, sid, payload(cid))
        assert saved.status_code == 201, saved.text
        rid = saved.json()["id"]
        _, items_url = _create(client, pid)
        assert _put(client, items_url, 1, [{"asset_id": aid, "annotation_revision_id": rid,
                                          "split": "train"}]).status_code == 200
        with client.app.state.datasets.engine.begin() as conn:
            conn.execute(update(models.annotation_revisions).where(
                models.annotation_revisions.c.id == rid).values(classes_snapshot=[]))
        response = client.post(items_url.removesuffix("/items") + "/validate", headers=AUTH,
                               json={"expected_revision": 2})
        assert response.status_code == 200, response.text
        assert not response.json()["valid"]
        assert _codes(response.json(), "error") == {"INVALID_CLASS_SNAPSHOT"}


def test_fake_s3_validation_detects_live_revision_tamper(monkeypatch):
    import json
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        pid = new_project(client, "validate-corrupt")
        aid = _asset(client, pid)
        cid = new_class(client, pid)
        sid = create_set(client, pid, aid)["id"]
        saved = save(client, sid, payload(cid))
        assert saved.status_code == 201, saved.text
        rid = saved.json()["id"]
        _, items_url = _create(client, pid)
        assert _put(client, items_url, 1, [{"asset_id": aid, "annotation_revision_id": rid,
                                          "split": "train"}]).status_code == 200
        key = client.app.state.datasets.annotations._revision_key(rid)
        row = json.loads(fake.objects[key])
        row["classes_snapshot"] = []
        fake.objects[key] = json.dumps(row).encode()
        response = client.post(items_url.removesuffix("/items") + "/validate", headers=AUTH,
                               json={"expected_revision": 2})
        assert response.status_code == 503, response.text
