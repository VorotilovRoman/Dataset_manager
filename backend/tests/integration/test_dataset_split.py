"""Stage 5-E provider-neutral split semantics, persistence and concurrency."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest

from app.domain.datasets import DraftItem, SplitSpec, assign_split, split_provenance
from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import API, AUTH, assert_error, make_client, new_project
from tests.integration.test_dataset_items import _asset, _create, _put
from tests.support.annotation_parity import create_set, new_class, payload, save


def exercise_split(client):
    pid = new_project(client, "split-" + uuid4().hex)
    aid, aid2 = _asset(client, pid), _asset(client, pid, "TIFF")
    cid = new_class(client, pid)
    sid = create_set(client, pid, aid)["id"]
    saved = save(client, sid, payload(cid))
    assert saved.status_code == 201, saved.text
    rid = saved.json()["id"]
    _, items_url = _create(client, pid)
    url = items_url.removesuffix("/items")
    def split(rev, **changes):
        return client.post(url + "/split", headers=AUTH,
                           json={"expected_revision": rev, "train": 50, "val": 50,
                                 "test": 0, "seed": str(2**63-1), **changes})
    assert client.post(url + "/split", json={}).status_code == 401
    empty = split(1)
    assert empty.status_code == 200, empty.text
    assert empty.json()["split_provenance"]["seed"] == str(2**63-1)
    assert client.get(items_url, headers=AUTH).json()["total"] == 0
    items = [{"asset_id": aid, "annotation_revision_id": rid, "split": "test"},
             {"asset_id": aid2, "annotation_revision_id": None, "split": "unassigned"}]
    manual = _put(client, items_url, 2, items)
    assert manual.status_code == 200, manual.text
    assert manual.json()["split_provenance"] is None
    for bad in ({"train": 51}, {"seed": True}, {"seed": "01"}, {"seed": str(2**63)},
                {"train": 50.0}):
        assert split(3, **bad).status_code == 422
    assert client.get(url, headers=AUTH).json()["revision"] == 3
    result = split(3)
    assert result.status_code == 200, result.text
    spec = SplitSpec(50, 50, 0, 2**63-1)
    assert result.json()["split_provenance"] == split_provenance(spec)
    assert result.headers["ETag"] == '"rev-4"'
    expected = assign_split((DraftItem(UUID(aid), UUID(rid)), DraftItem(UUID(aid2))), spec)
    expected_json = [{"asset_id": str(i.asset_id), "annotation_revision_id":
                      str(i.annotation_revision_id) if i.annotation_revision_id else None,
                      "split": i.split} for i in expected]
    assert client.get(items_url, headers=AUTH).json()["items"] == expected_json
    assert_error(split(3), 409, "DATASET_CONFLICT")
    repeated = split(4, seed=2**63-1)
    assert repeated.status_code == 200, repeated.text
    assert client.get(items_url, headers=AUTH).json()["items"] == expected_json
    assert _put(client, items_url, 5, list(reversed(expected_json))).json()["split_provenance"] is None
    barrier = Barrier(2)
    def race(seed):
        barrier.wait(timeout=5)
        return split(6, seed=seed).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(race, (42, 43))) == [200, 409]
    version = client.get(url, headers=AUTH).json()
    assert version["revision"] == 7
    assert version["split_provenance"]["seed"] in {"42", "43"}
    assert client.delete(f"{API}/projects/{pid}/assets/{aid2}", headers=AUTH).status_code == 204
    assert_error(split(7), 422, "INVALID_DATASET_REFERENCE")
    assert client.get(url, headers=AUTH).json() == version
    return url, version


def test_sqlite_split_restart(tmp_path):
    with make_client(tmp_path) as client:
        url, version = exercise_split(client)
    with make_client(tmp_path) as client:
        assert client.get(url, headers=AUTH).json() == version


def test_fake_s3_split_restart(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        url, version = exercise_split(client)
    with s3_client(monkeypatch, fake) as client:
        assert client.get(url, headers=AUTH).json() == version


def test_fake_s3_split_corruption(monkeypatch):
    import json
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        pid = new_project(client, "split-corruption")
        aid = _asset(client, pid)
        did, items_url = _create(client, pid)
        assert _put(client, items_url, 1, [{"asset_id": aid}]).status_code == 200
        response = client.post(items_url.removesuffix("/items") + "/split", headers=AUTH,
                               json={"expected_revision": 2, "train": 100, "val": 0, "test": 0, "seed": 42})
        assert response.status_code == 200, response.text
        key = client.app.state.datasets._record_key(did)
    row = json.loads(fake.objects[key])
    row["versions"][0]["items"][0]["split"] = "test"
    fake.objects[key] = json.dumps(row).encode()
    before = dict(fake.objects)
    with pytest.raises(ValueError, match="Split provenance"):
        with s3_client(monkeypatch, fake):
            pytest.fail("Corrupt split accepted")
    assert fake.objects == before
