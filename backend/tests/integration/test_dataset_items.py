"""Stage 5-D shared HTTP parity, pinned references and atomic replacement."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest

from app.domain.datasets import MAX_DATASET_JSON_BYTES
from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import API, AUTH, assert_error, make_client, make_image, new_project, upload
from tests.support.annotation_parity import create_set, new_class, payload, save


def _create(client, project):
    result = client.post(f"{API}/projects/{project}/datasets", headers=AUTH, json={"name": "Items"})
    assert result.status_code == 201, result.text
    did = result.json()["id"]
    result = client.post(f"{API}/datasets/{did}/versions", headers=AUTH, json={"expected_revision": 1})
    assert result.status_code == 201, result.text
    return did, f"{API}/dataset-versions/{result.json()['id']}/items"


def _put(client, url, revision, items):
    return client.put(url, headers=AUTH, json={"expected_revision": revision, "items": items})


def _asset(client, pid, fmt="PNG"):
    result = upload(client, pid, make_image(fmt), filename=f"test.{fmt.lower()}",
                    mime="image/png" if fmt == "PNG" else "image/tiff")
    assert result.status_code in (200, 201), result.text
    return result.json()["asset"]["id"]


def exercise_items(client):
    pid = new_project(client, "items-" + uuid4().hex)
    other = new_project(client, "items-" + uuid4().hex)
    aid, aid2 = _asset(client, pid), _asset(client, pid, "TIFF")
    cid = new_class(client, pid)
    sid = create_set(client, pid, aid)["id"]
    one = save(client, sid, payload(cid))
    assert one.status_code == 201, one.text
    rid = one.json()["id"]
    two = save(client, sid, {"base_revision_id": rid, "operation_id": str(uuid4()),
                             "image_labels": [], "objects": []})
    assert two.status_code == 201, two.text
    empty_rid = two.json()["id"]
    assert client.post(f"{API}/projects/{other}/assets/{aid}", headers=AUTH, json={}).status_code == 201
    other_sid = create_set(client, other, aid)["id"]
    foreign = save(client, other_sid, {"base_revision_id": None, "operation_id": str(uuid4()),
                                      "image_labels": [], "objects": []})
    assert foreign.status_code == 201, foreign.text
    did, url = _create(client, pid)
    assert client.get(url).status_code == 401
    assert client.get(url, headers=AUTH).json()["total"] == 0
    assert client.options(url, headers={"Origin": "http://localhost:5173",
                          "Access-Control-Request-Method": "PUT",
                          "Access-Control-Request-Headers": "authorization,content-type"}).status_code == 200
    items = [{"asset_id": aid, "annotation_revision_id": rid, "split": "train"},
             {"asset_id": aid2, "annotation_revision_id": None, "split": "val"}]
    good = _put(client, url, 1, list(reversed(items)))
    assert good.status_code == 200, good.text
    assert good.json()["revision"] == 2 and good.headers["ETag"] == '"rev-2"'
    page = client.get(url, headers=AUTH).json()
    assert page["items"] == sorted(items, key=lambda item: item["asset_id"])
    assert page["revision"] == 2 and page["total"] == 2
    partial = client.get(url + "?limit=1&offset=1", headers=AUTH)
    assert partial.json()["items"] == page["items"][1:]
    assert partial.headers["ETag"] == '"rev-2"'
    assert_error(_put(client, url, 1, []), 409, "DATASET_CONFLICT")
    assert_error(_put(client, url, 2, [items[0], items[0]]), 422, "DUPLICATE_DATASET_ASSET")
    for invalid in ({"asset_id": aid2, "annotation_revision_id": rid},
                    {"asset_id": aid, "annotation_revision_id": foreign.json()["id"]},
                    {"asset_id": aid, "annotation_revision_id": str(uuid4())},
                    {"asset_id": str(uuid4())}):
        assert_error(_put(client, url, 2, [invalid]), 422, "INVALID_DATASET_REFERENCE")
    assert client.get(url, headers=AUTH).json() == page
    # Unlink preserves pinned history but a subsequent replacement cannot retain
    # the detached image. Explicit removal and empty saved revision are valid.
    assert client.delete(f"{API}/projects/{pid}/assets/{aid2}", headers=AUTH).status_code == 204
    assert client.get(url, headers=AUTH).json() == page
    assert_error(_put(client, url, 2, items), 422, "INVALID_DATASET_REFERENCE")
    assert _put(client, url, 2, [{"asset_id": aid, "annotation_revision_id": empty_rid,
                                "split": "test"}]).status_code == 200
    assert _put(client, url, 3, []).status_code == 200
    assert client.get(url, headers=AUTH).json()["total"] == 0
    barrier = Barrier(2)
    def write(split):
        barrier.wait(timeout=5)
        return _put(client, url, 4, [{"asset_id": aid, "annotation_revision_id": rid, "split": split}]).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(write, ("train", "test"))) == [200, 409]
    result = client.get(url, headers=AUTH).json()
    assert result["revision"] == 5 and result["total"] == 1
    assert result["items"][0]["annotation_revision_id"] == rid
    durl = f"{API}/datasets/{did}"
    current = client.get(durl, headers=AUTH).json()["revision"]
    assert client.delete(durl + f"?expected_revision={current}", headers=AUTH).status_code == 204
    assert_error(_put(client, url, 5, []), 409, "DATASET_CONFLICT")
    assert client.get(url, headers=AUTH).json() == result
    return url, result


def exercise_sql_rollback(client):
    pid = new_project(client, "items-rollback-" + uuid4().hex)
    aid = _asset(client, pid)
    _, url = _create(client, pid)
    assert _put(client, url, 1, [{"asset_id": aid, "split": "train"}]).status_code == 200
    old = client.get(url, headers=AUTH).json()
    repo = client.app.state.datasets
    original = repo._audit
    def fail(conn, action, kind, entity_id):
        original(conn, action, kind, entity_id)
        raise RuntimeError("injected item audit failure")
    repo._audit = fail
    try:
        with pytest.raises(RuntimeError, match="injected"):
            repo.replace_items(UUID(url.split("/")[-2]), 2, ())
    finally:
        repo._audit = original
    assert client.get(url, headers=AUTH).json() == old


def exercise_s3_item_failure(factory, monkeypatch):
    with factory() as client:
        pid = new_project(client, "items-s3-fault-" + uuid4().hex)
        aid = _asset(client, pid)
        _, url = _create(client, pid)
        s3 = client.app.state.storage.client
        actual = s3.put_object
        def fail(**kwargs):
            if "/records/datasets/" in kwargs["Key"]:
                actual(**kwargs)
                raise OSError("injected item response loss")
            return actual(**kwargs)
        with monkeypatch.context() as local:
            local.setattr(s3, "put_object", fail)
            assert_error(_put(client, url, 1, [{"asset_id": aid, "split": "train"}]),
                         503, "DATASET_WRITE_UNCERTAIN")
        assert client.get(f"{API}/health/ready").status_code == 503
    with factory() as client:
        page = client.get(url, headers=AUTH).json()
        assert page["revision"] == 2 and page["items"] == [
            {"asset_id": aid, "annotation_revision_id": None, "split": "train"}]
        assert_error(_put(client, url, 1, []), 409, "DATASET_CONFLICT")


def test_sqlite_items_and_restart(tmp_path):
    with make_client(tmp_path) as client:
        url, expected = exercise_items(client)
        exercise_sql_rollback(client)
    with make_client(tmp_path) as client:
        assert client.get(url, headers=AUTH).json() == expected


def test_fake_s3_items_and_restart(monkeypatch):
    fake = MemoryS3Client()
    def factory():
        return s3_client(monkeypatch, fake)
    with factory() as client:
        url, expected = exercise_items(client)
    with factory() as client:
        assert client.get(url, headers=AUTH).json() == expected
    exercise_s3_item_failure(factory, monkeypatch)


def test_items_encoded_body_limit(tmp_path):
    with make_client(tmp_path) as client:
        pid = new_project(client, "items-size")
        _, url = _create(client, pid)
        response = client.put(url, headers={**AUTH, "Content-Type": "application/json"},
                              content=b" " * (MAX_DATASET_JSON_BYTES + 1))
        assert_error(response, 413, "REQUEST_TOO_LARGE")
        assert client.get(url, headers=AUTH).json()["revision"] == 1
