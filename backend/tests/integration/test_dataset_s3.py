"""Dataset catalog parity and journal replay on fake and real S3."""
import json
from uuid import uuid4

import pytest

from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import API, AUTH, assert_error, new_project, make_image, upload
from tests.integration.test_dataset_api import exercise_catalog, exercise_races


def exercise_write_failure(client_factory, monkeypatch, phase, after):
    with client_factory() as client:
        pid = new_project(client, "dataset-fault-" + uuid4().hex)
        aid = upload(client, pid, make_image()).json()["asset"]["id"]
        path = f"{API}/projects/{pid}/datasets"
        result = client.post(path, headers=AUTH, json={"name": "Fault"})
        assert result.status_code == 201, result.text
        url = f"{API}/datasets/{result.json()['id']}"
        s3 = client.app.state.storage.client
        original_put, original_delete = s3.put_object, s3.delete_object
        paths = {"intent": "/system/datasets/transactions/", "record": "/records/datasets/",
                 "audit": "/records/audit/"}
        fired = []
        def fail_put(**kwargs):
            if phase != "delete" and paths[phase] in kwargs["Key"]:
                fired.append(kwargs["Key"])
                if after:
                    original_put(**kwargs)
                raise OSError("synthetic dataset write failure")
            return original_put(**kwargs)
        def fail_delete(**kwargs):
            if phase == "delete" and "/system/datasets/transactions/" in kwargs["Key"]:
                fired.append(kwargs["Key"])
                if after:
                    original_delete(**kwargs)
                raise OSError("synthetic dataset delete failure")
            return original_delete(**kwargs)
        with monkeypatch.context() as local:
            local.setattr(s3, "put_object", fail_put)
            local.setattr(s3, "delete_object", fail_delete)
            assert_error(client.post(url + "/versions", headers=AUTH, json={"expected_revision": 1}),
                         503, "DATASET_WRITE_UNCERTAIN")
        assert fired
        assert client.get(f"{API}/health/ready").status_code == 503
        assert client.get(url, headers=AUTH).status_code == 503
        assert client.get(f"{API}/projects", headers=AUTH).status_code == 503
        assert client.get(f"{API}/assets/{aid}", headers=AUTH).status_code == 503
    with client_factory() as client:
        assert client.get(f"{API}/health/ready").status_code == 200
        retry = client.post(url + "/versions", headers=AUTH, json={"expected_revision": 1})
        assert retry.status_code == (201 if phase == "intent" and not after else 409), retry.text
        assert client.get(url, headers=AUTH).json()["revision"] == 2
        versions = client.get(url + "/versions", headers=AUTH).json()
        assert versions["total"] == 1
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()
        repo = client.app.state.datasets
        assert not repo._keys("system/datasets/transactions/")
        events = [repo._read(key) for key in repo._keys("records/audit/")]
        assert sum(event.get("entity_type") == "dataset_version"
                   and event.get("entity_id") == versions["items"][0]["id"] for event in events) == 1


def test_s3_dataset_catalog_parity_restart_and_races(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        url, version = exercise_catalog(client)
        exercise_races(client, sql_rollback=False)
    with s3_client(monkeypatch, fake) as client:
        assert client.get(url, headers=AUTH).json()["deleted_at"] is not None
        assert client.get(url + "/versions", headers=AUTH).json()["items"] == [version]


@pytest.mark.parametrize("phase", ["intent", "record", "audit", "delete"])
@pytest.mark.parametrize("after", [False, True])
def test_s3_dataset_write_failure(monkeypatch, phase, after):
    fake = MemoryS3Client()
    exercise_write_failure(lambda: s3_client(monkeypatch, fake), monkeypatch, phase, after)


@pytest.mark.parametrize("damage", ["project", "version", "intent", "two_intents"])
def test_s3_dataset_corruption_refuses_startup(monkeypatch, damage):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        pid = new_project(client, "dataset-corruption")
        result = client.post(f"{API}/projects/{pid}/datasets", headers=AUTH, json={"name": "Corruption"})
        assert result.status_code == 201, result.text
        did = result.json()["id"]
        assert client.post(f"{API}/datasets/{did}/versions", headers=AUTH,
                           json={"expected_revision": 1}).status_code == 201
        repo = client.app.state.datasets
        key = repo._record_key(did)
        if damage in {"intent", "two_intents"}:
            fake.objects[repo._key(f"system/datasets/transactions/{uuid4()}.json")] = b'{}'
            if damage == "two_intents":
                fake.objects[repo._key(f"system/catalog/transactions/{uuid4()}.json")] = b'{}'
        else:
            row = json.loads(fake.objects[key])
            if damage == "project":
                row["project_id"] = str(uuid4())
            else:
                row["versions"][0]["version_no"] = 5
            fake.objects[key] = json.dumps(row).encode()
    before = dict(fake.objects)
    with pytest.raises((ValueError, RuntimeError)):
        with s3_client(monkeypatch, fake):
            pytest.fail("Corrupt dataset accepted")
    assert fake.objects == before
