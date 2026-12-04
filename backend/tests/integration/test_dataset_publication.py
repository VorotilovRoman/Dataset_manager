"""Stage 5-G shared publication contract and injected transaction faults."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.domain.datasets import DraftItem, publication_metadata
from app.storage.sql import models
from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import API, AUTH, assert_error, make_client, make_image, new_project
from tests.integration.test_dataset_items import _asset, _create, _put
from tests.integration.test_dataset_validation import exercise_validation


def _command(rev, allow=False):
    return {"expected_revision": rev, "allow_unannotated": allow, "operation_id": str(uuid4())}


def _publish(client, url, command):
    return client.post(url + "/publish", headers=AUTH, json=command)


def _unannotated(client):
    pid = new_project(client, "publish-" + uuid4().hex)
    aid = _asset(client, pid)
    did, items_url = _create(client, pid)
    assert _put(client, items_url, 1, [{"asset_id": aid, "split": "train"}]).status_code == 200
    return pid, aid, did, items_url.removesuffix("/items")


def exercise_publication(client):
    url, report = exercise_validation(client)
    before = client.get(url, headers=AUTH).json()
    did = before["dataset_id"]
    durl = f"{API}/datasets/{did}"
    command = _command(report["revision"])
    assert client.post(url + "/publish", json=command).status_code == 401
    assert _publish(client, url, {**command, "operation_id": str(UUID(int=0))}).status_code == 422
    assert_error(_publish(client, url, {**command, "expected_revision": 1}), 409, "DATASET_CONFLICT")
    # Exercise concurrent exact retry: both responses equal, one mutation.
    barrier = Barrier(2)
    def run(_):
        barrier.wait(timeout=5)
        return _publish(client, url, command)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, range(2)))
    assert all(r.status_code == 200 for r in results), [r.text for r in results]
    published = results[0].json()
    assert results[1].json() == published
    assert published["state"] == "published" and published["revision"] == before["revision"] + 1
    assert published["published_at"] is not None
    assert published["classes_snapshot"] == report["classes_snapshot"]
    assert results[0].headers["ETag"] == f'"rev-{published["revision"]}"'
    items = client.get(url + "/items", headers=AUTH).json()
    pins = tuple(DraftItem(UUID(i["asset_id"]), UUID(i["annotation_revision_id"])
                           if i["annotation_revision_id"] else None, i["split"]) for i in items["items"])
    assert published["publication"] == publication_metadata(pins, published["split_provenance"],
        report["classes_snapshot"], False, UUID(command["operation_id"]))
    assert_error(_publish(client, url, _command(report["revision"])), 409, "DATASET_CONFLICT")
    assert_error(_publish(client, url, {**command, "allow_unannotated": True}), 409, "DATASET_CONFLICT")
    assert_error(_put(client, url + "/items", published["revision"], []), 409, "DATASET_CONFLICT")
    assert_error(client.post(url + "/split", headers=AUTH,
        json={"expected_revision": published["revision"], "train": 100, "val": 0, "test": 0, "seed": 42}),
        409, "DATASET_CONFLICT")
    assert_error(client.post(url + "/validate", headers=AUTH,
        json={"expected_revision": published["revision"]}), 409, "DATASET_CONFLICT")
    d = client.get(durl, headers=AUTH).json()
    cloned = client.post(durl + "/versions", headers=AUTH, json={"expected_revision": d["revision"]})
    assert cloned.status_code == 201, cloned.text
    draft = cloned.json()
    assert draft["version_no"] == 2 and draft["id"] != published["id"]
    assert draft["revision"] == 1 and draft["state"] == "draft"
    assert draft["publication"] is None and draft["classes_snapshot"] == []
    next_url = f"{API}/dataset-versions/{draft['id']}"
    assert client.get(next_url + "/items", headers=AUTH).json()["items"] == items["items"]
    assert _put(client, next_url + "/items", 1, []).status_code == 200
    assert client.get(url + "/items", headers=AUTH).json() == items
    # A later unlink or archive does not erase pinned history or block exact retry.
    aid = items["items"][0]["asset_id"]
    assert client.delete(f"{API}/projects/{d['project_id']}/assets/{aid}", headers=AUTH).status_code == 204
    current = client.get(durl, headers=AUTH).json()["revision"]
    assert client.delete(durl + f"?expected_revision={current}", headers=AUTH).status_code == 204
    assert client.get(url, headers=AUTH).json() == published
    assert _publish(client, url, command).json() == published
    assert client.get(url + "/items", headers=AUTH).json() == items
    assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).status_code == 200
    # Explicit policy is necessary for missing annotations.
    _, _, _, missing = _unannotated(client)
    assert_error(_publish(client, missing, _command(2)), 422, "DATASET_VALIDATION_FAILED")
    assert client.get(missing, headers=AUTH).json()["state"] == "draft"
    allowed = _publish(client, missing, _command(2, True))
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["publication"]["allow_unannotated"] is True
    return url, published, items


def exercise_sql_publish_rollback(client):
    _, aid, did, url = _unannotated(client)
    repo = client.app.state.datasets
    before = client.get(url, headers=AUTH).json()
    durl = f"{API}/datasets/{did}"
    parent = client.get(durl, headers=AUTH).json()
    with repo.engine.connect() as conn:
        audit_before = conn.scalar(select(func.count()).select_from(models.audit_events))
    command = _command(2, True)
    original = repo._audit
    def fail(conn, action, kind, entity_id):
        original(conn, action, kind, entity_id)
        raise RuntimeError("injected publish audit failure")
    repo._audit = fail
    try:
        with pytest.raises(RuntimeError, match="injected publish"):
            repo.publish(UUID(url.rsplit("/", 1)[-1]), 2, True, UUID(command["operation_id"]))
    finally:
        repo._audit = original
    assert client.get(url, headers=AUTH).json() == before
    assert client.get(durl, headers=AUTH).json() == parent
    with repo.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(models.audit_events)) == audit_before
    assert _publish(client, url, command).status_code == 200
    assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()


def exercise_s3_publish_fault(factory, monkeypatch, phase, after):
    with factory() as client:
        _, aid, did, url = _unannotated(client)
        command = _command(2, True)
        repo = client.app.state.datasets
        s3 = client.app.state.storage.client
        put, delete = s3.put_object, s3.delete_object
        paths = {"intent": "/system/datasets/transactions/", "record": "/records/datasets/",
                 "audit": "/records/audit/"}
        fired = []
        def fail_put(**kwargs):
            if phase != "delete" and paths[phase] in kwargs["Key"]:
                fired.append(kwargs["Key"])
                if after:
                    put(**kwargs)
                raise OSError("injected publication failure")
            return put(**kwargs)
        def fail_delete(**kwargs):
            if phase == "delete" and "/system/datasets/transactions/" in kwargs["Key"]:
                fired.append(kwargs["Key"])
                if after:
                    delete(**kwargs)
                raise OSError("injected publication failure")
            return delete(**kwargs)
        with monkeypatch.context() as local:
            local.setattr(s3, "put_object", fail_put)
            local.setattr(s3, "delete_object", fail_delete)
            assert_error(_publish(client, url, command), 503, "DATASET_WRITE_UNCERTAIN")
        assert fired
        assert client.get(f"{API}/health/ready").status_code == 503
    with factory() as client:
        retry = _publish(client, url, command)
        assert retry.status_code == 200, retry.text
        assert retry.json()["state"] == "published" and retry.json()["revision"] == 3
        assert _publish(client, url, command).json() == retry.json()
        repo = client.app.state.datasets
        assert not repo._keys("system/datasets/transactions/")
        events = [repo._read(key) for key in repo._keys("records/audit/")]
        assert sum(e.get("action") == "publish" and e.get("entity_id") == retry.json()["id"]
                   for e in events) == 1
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()


def test_sqlite_publish_restart(tmp_path):
    with make_client(tmp_path) as client:
        url, published, items = exercise_publication(client)
        exercise_sql_publish_rollback(client)
    with make_client(tmp_path) as client:
        assert client.get(url, headers=AUTH).json() == published
        assert client.get(url + "/items", headers=AUTH).json() == items


def test_fake_s3_publish_restart(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        url, published, items = exercise_publication(client)
    with s3_client(monkeypatch, fake) as client:
        assert client.get(url, headers=AUTH).json() == published
        assert client.get(url + "/items", headers=AUTH).json() == items


@pytest.mark.parametrize("phase", ["intent", "record", "audit", "delete"])
@pytest.mark.parametrize("after", [False, True])
def test_fake_s3_publication_fault(monkeypatch, phase, after):
    fake = MemoryS3Client()
    exercise_s3_publish_fault(lambda: s3_client(monkeypatch, fake), monkeypatch, phase, after)


def test_fake_s3_published_digest_corruption(monkeypatch):
    import json
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        _, _, did, url = _unannotated(client)
        assert _publish(client, url, _command(2, True)).status_code == 200
        key = client.app.state.datasets._record_key(did)
    row = json.loads(fake.objects[key])
    row["versions"][0]["items"][0]["split"] = "test"
    fake.objects[key] = json.dumps(row).encode()
    before = dict(fake.objects)
    with pytest.raises(ValueError, match="digest mismatch"):
        with s3_client(monkeypatch, fake):
            pytest.fail("Corrupt published version accepted")
    assert fake.objects == before
