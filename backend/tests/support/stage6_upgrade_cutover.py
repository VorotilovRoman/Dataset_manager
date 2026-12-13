"""Exercise real legacy journal recovery, cutover, rollback and post-write guard."""
from hashlib import sha256

import pytest

from app.storage.s3.dataset_layout import MARKER, UPGRADE_READY, key, marker, select_layout
from app.storage.s3.dataset_upgrade import plan_legacy_upgrade
from app.storage.s3.dataset_upgrade_copy import create_legacy_backup, stage_legacy_upgrade
from app.storage.s3.dataset_upgrade_cutover import activate_legacy_upgrade, rollback_legacy_upgrade
from app.storage.s3.dataset_v2_repository import S3DatasetV2Repository
from app.storage.s3.dataset_repository import S3DatasetRepository
from tests.integration.test_asset_api import API, AUTH, new_project, assert_error
from tests.integration.test_dataset_publication import _publish
from tests.support.stage6_corpus import exercise as golden, read
from tests.support.stage6_upgrade_copy import snapshot


def legacy_pending(backend, factory, monkeypatch):
    # A genuine legacy transaction intent persists before record write fails.
    with factory() as client:
        pid = new_project(client, "cutover-pending")
        created = client.post(f"{API}/projects/{pid}/datasets", headers=AUTH,
                              json={"name": "Pending migration"})
        assert created.status_code == 201
        url = f"{API}/datasets/{created.json()['id']}"
        s3 = client.app.state.storage.client
        put = s3.put_object
        hits = []
        def fail(**kwargs):
            if "/records/datasets/" in kwargs["Key"]:
                hits.append(kwargs["Key"])
                raise OSError("legacy record write interrupted")
            return put(**kwargs)
        with monkeypatch.context() as patch:
            patch.setattr(s3, "put_object", fail)
            assert_error(client.post(url + "/versions", headers=AUTH, json={"expected_revision": 1}),
                         503, "DATASET_WRITE_UNCERTAIN")
        assert len(hits) == 1
    before = snapshot(backend)
    assert any("/system/datasets/transactions/" in k for k in before)
    with pytest.raises(ValueError, match="Pending S3 intent"):
        plan_legacy_upgrade(backend)
    assert snapshot(backend) == before
    with factory() as client:
        assert client.get(f"{API}/health/ready").status_code == 200
        parent = read(client, url)
        versions = read(client, url + "/versions")
        assert parent["revision"] == 2 and versions["total"] == 1
        assert versions["items"][0]["state"] == "draft"
    assert not any("/system/datasets/transactions/" in k for k in snapshot(backend))
    print("STAGE6 C3 LEGACY INTENT RECOVERY PASS", flush=True)
    return url, parent, versions


def exercise_cutover(backend, factory, tmp_path, monkeypatch, *, rollback):
    expected, originals, published_url, command = golden(factory)
    parent_url, parent, versions = legacy_pending(backend, factory, monkeypatch)
    expected[parent_url] = parent
    expected[parent_url + "/versions"] = versions
    root = tmp_path / "backup"
    before = snapshot(backend)
    create_legacy_backup(backend, root)
    stage = stage_legacy_upgrade(backend, root)
    staged = snapshot(backend)
    assert marker(backend) is None

    client, bucket = backend.client, backend.bucket
    put, delete = client.put_object, client.delete_object
    marker_key = key(backend, MARKER)
    legacy_key = next(k for k in before if k.startswith(key(backend, "records/datasets/")))
    payload_key = next(k for k in staged if "/datasets-v2/" in k and "/versions/" in k)
    receipt_key = key(backend, UPGRADE_READY)

    def fail_closed(operation, pattern):
        frozen = snapshot(backend)
        with pytest.raises(ValueError, match=pattern):
            operation()
        assert snapshot(backend) == frozen

    def activate():
        return activate_legacy_upgrade(backend, root)
    def revert():
        return rollback_legacy_upgrade(backend, root)
    # Candidate corruption and missing receipt must block activation without writes.
    put(Bucket=bucket, Key=payload_key, Body=b"corrupt")
    fail_closed(activate, "Staged generation changed")
    put(Bucket=bucket, Key=payload_key, Body=staged[payload_key])
    delete(Bucket=bucket, Key=receipt_key)
    fail_closed(activate, "Invalid or incomplete upgrade receipt")
    put(Bucket=bucket, Key=receipt_key, Body=staged[receipt_key])

    def fail_marker(after):
        def fail(**kwargs):
            assert kwargs["Key"] == marker_key
            if after:
                put(**kwargs)
            raise OSError("marker write interrupted")
        return fail

    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", fail_marker(False))
        with pytest.raises(OSError, match="marker write interrupted"):
            activate()
    assert snapshot(backend) == staged
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", fail_marker(True))
        with pytest.raises(OSError, match="marker write interrupted"):
            activate()
    active = snapshot(backend)
    assert set(active) - set(staged) == {marker_key}
    assert {k: active[k] for k in staged} == staged
    assert select_layout(backend) == stage["generation"]
    def no_write(**kwargs):
        pytest.fail("exact repeat must not rewrite marker")
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", no_write)
        assert activate()["activated"]
    assert snapshot(backend) == active

    def check_api(cls):
        with factory() as api:
            assert type(api.app.state.datasets) is cls
            for path, data in expected.items():
                assert read(api, path) == data, path
            for aid, raw in originals.items():
                resp = api.get(f"{API}/assets/{aid}/file", headers=AUTH)
                assert resp.status_code == 200 and resp.content == raw
                assert resp.headers["X-Content-SHA256"] == sha256(raw).hexdigest()
            assert _publish(api, published_url, command).json() == expected[published_url]

    # Both retained v1 corruption and active v2 corruption fail startup.
    def start():
        with factory():
            pytest.fail("invalid migration opened")
    put(Bucket=bucket, Key=legacy_key, Body=b"corrupt")
    fail_closed(start, "Preserved legacy dataset bytes changed")
    put(Bucket=bucket, Key=legacy_key, Body=before[legacy_key])
    put(Bucket=bucket, Key=payload_key, Body=b"corrupt")
    fail_closed(start, "length/hash mismatch")
    put(Bucket=bucket, Key=payload_key, Body=staged[payload_key])
    delete(Bucket=bucket, Key=receipt_key)
    fail_closed(start, "Invalid or incomplete upgrade receipt")
    put(Bucket=bucket, Key=receipt_key, Body=staged[receipt_key])
    delete(Bucket=bucket, Key=marker_key)
    fail_closed(start, "upgrade in progress")
    put(Bucket=bucket, Key=marker_key, Body=b'{"schema_version":9}')
    fail_closed(start, "Unsupported dataset layout marker")
    put(Bucket=bucket, Key=marker_key, Body=active[marker_key])
    check_api(S3DatasetV2Repository)
    check_api(S3DatasetV2Repository)
    assert snapshot(backend) == active

    if rollback:
        with monkeypatch.context() as patch:
            patch.setattr(client, "put_object", fail_marker(False))
            with pytest.raises(OSError, match="marker write interrupted"):
                revert()
        assert snapshot(backend) == active
        with monkeypatch.context() as patch:
            patch.setattr(client, "put_object", fail_marker(True))
            with pytest.raises(OSError, match="marker write interrupted"):
                revert()
        rolled = snapshot(backend)
        assert set(rolled) == set(active)
        assert all(rolled[k] == active[k] for k in rolled if k != marker_key)
        assert select_layout(backend) is None
        with monkeypatch.context() as patch:
            patch.setattr(client, "put_object", no_write)
            assert revert()["rolled_back"]
        check_api(S3DatasetRepository)
        with factory() as api:
            resp = api.patch(parent_url, headers=AUTH, json={"expected_revision": parent["revision"],
                                                           "name": "Legacy after rollback"})
            assert resp.status_code == 200, resp.text
            changed = resp.json()
        with factory() as api:
            assert read(api, parent_url) == changed
        fail_closed(activate, "repeated migration after rollback refused")
        assert revert()["rolled_back"]
        print("STAGE6 C3 ROLLBACK PASS - both marker failures, v1 reopen, stale activation refused", flush=True)
    else:
        with factory() as api:
            resp = api.patch(parent_url, headers=AUTH, json={"expected_revision": parent["revision"],
                                                           "name": "Active v2 after migration"})
            assert resp.status_code == 200, resp.text
            changed = resp.json()
        with factory() as api:
            assert read(api, parent_url) == changed
            assert read(api, published_url) == expected[published_url]
        now = snapshot(backend)
        assert all(now[k] == before[k] for k in before)
        fail_closed(revert, "Source changed|Staged generation changed")
        assert select_layout(backend) == stage["generation"]
        print("STAGE6 C3 POST-WRITE GUARD PASS - v2 mutation durable, v1 bytes preserved, rollback refused", flush=True)
    print("STAGE6 C3 CUTOVER PASS - complete legacy graph, originals, exact retries, startup guards", flush=True)
