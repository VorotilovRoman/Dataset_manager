"""Shared REST parity plus exact journal failure/restart on a fake S3 store."""
import json

import pytest

from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import API, AUTH, assert_error, make_image, new_project, upload
from tests.support.annotation_parity import create_set, exercise_annotation_parity, exercise_annotation_race, new_class, payload, save


def test_s3_annotation_parity_restart_and_race(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        sid, rid, aid = exercise_annotation_parity(client)
        exercise_annotation_race(client)
        revision = client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json()
    with s3_client(monkeypatch, fake) as client:
        assert client.get(f"{API}/annotation-revisions/{rid}", headers=AUTH).json() == revision
        assert client.get(f"{API}/annotation-sets/{sid}", headers=AUTH).json()["latest_revision_id"] == rid
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()


@pytest.mark.parametrize("phase", ["intent", "revision", "set", "audit", "delete"])
@pytest.mark.parametrize("after", [False, True])
def test_annotation_uncertain_commit_recovery(monkeypatch, phase, after):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        pid = new_project(client, "annotation-fault")
        aid = upload(client, pid, make_image()).json()["asset"]["id"]
        cid = new_class(client, pid)
        sid = create_set(client, pid, aid)["id"]
        command = payload(cid)
        original_put, original_delete = fake.put_object, fake.delete_object
        paths = {"intent": "/system/annotations/transactions/", "revision": "/records/annotation_revisions/",
                 "set": "/records/annotation_sets/", "audit": "/records/audit/"}
        def fail_put(*, Bucket, Key, Body, **kwargs):
            if phase != "delete" and paths[phase] in Key:
                if after:
                    original_put(Bucket=Bucket, Key=Key, Body=Body, **kwargs)
                raise OSError("synthetic annotation write failure")
            return original_put(Bucket=Bucket, Key=Key, Body=Body, **kwargs)

        def fail_delete(*, Bucket, Key, **kwargs):
            if phase == "delete" and "/system/annotations/transactions/" in Key:
                if after:
                    original_delete(Bucket=Bucket, Key=Key, **kwargs)
                raise OSError("synthetic annotation delete failure")
            return original_delete(Bucket=Bucket, Key=Key, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(fake, "put_object", fail_put)
            patch.setattr(fake, "delete_object", fail_delete)
            assert_error(save(client, sid, command), 503, "ANNOTATION_WRITE_UNCERTAIN")
        assert client.get(f"{API}/health/ready").status_code == 503
        assert client.get(f"{API}/assets/{aid}", headers=AUTH).status_code == 503
        assert client.get(f"{API}/projects", headers=AUTH).status_code == 503
    with s3_client(monkeypatch, fake) as client:
        assert client.get(f"{API}/health/ready").status_code == 200
        result = save(client, sid, command)
        assert result.status_code == (201 if phase == "intent" and not after else 200), result.text
        assert client.get(f"{API}/annotation-sets/{sid}/revisions", headers=AUTH).json()["total"] == 1
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == make_image()
    assert not any("/system/annotations/transactions/" in key for key in fake.objects)
    audits = [json.loads(value) for key, value in fake.objects.items() if "/records/audit/" in key]
    assert sum(a.get("entity_type") == "annotation_revision" for a in audits) == 1


def test_s3_annotation_filters_ram_only(monkeypatch):
    from tests.support.annotation_parity import exercise_annotation_filters

    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        exercise_annotation_filters(client)
        def forbidden(*args, **kwargs):
            raise AssertionError("Gallery annotation filters must use RAM indexes")
        with monkeypatch.context() as patch:
            patch.setattr(fake, "get_object", forbidden)
            patch.setattr(fake, "list_objects_v2", forbidden)
            projects = client.get(f"{API}/projects", headers=AUTH).json()["items"]
            for project in projects:
                response = client.get(f"{API}/projects/{project['id']}/assets", headers=AUTH,
                                      params={"include_annotation_summary": True})
                assert response.status_code == 200, response.text


def test_annotation_cross_operation_races_s3(monkeypatch):
    from tests.support.annotation_parity import exercise_annotation_cross_operations
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        exercise_annotation_cross_operations(client)
    with s3_client(monkeypatch, fake) as restarted:
        assert restarted.get(f"{API}/health/ready").status_code == 200


@pytest.mark.parametrize("damage", ["missing", "bad_geometry", "wrong_parent", "wrong_pointer"])
def test_annotation_corruption_refuses_startup(monkeypatch, damage):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        pid = new_project(client, "corruption")
        aid = upload(client, pid, make_image()).json()["asset"]["id"]
        cid = new_class(client, pid)
        sid = create_set(client, pid, aid)["id"]
        rev = save(client, sid, payload(cid)).json()
    key = next(k for k in fake.objects if k.endswith("/annotation_revisions/" + rev["id"] + ".json"))
    if damage == "missing":
        fake.objects.pop(key)
    else:
        if damage == "wrong_pointer":
            key = next(k for k in fake.objects if k.endswith("/annotation_sets/" + sid + ".json"))
        row = json.loads(fake.objects[key])
        if damage == "bad_geometry":
            row["objects"][0]["geometry"]["x"] = -1
        elif damage == "wrong_parent":
            row["parent_revision_id"] = rev["id"]
        else:
            row["latest_revision_id"] = None
        fake.objects[key] = json.dumps(row).encode()
    before = dict(fake.objects)
    from app.domain.annotations import AnnotationError
    with pytest.raises((ValueError, AnnotationError)):
        with s3_client(monkeypatch, fake):
            pytest.fail("Corrupt annotation history was accepted")
    assert fake.objects == before
