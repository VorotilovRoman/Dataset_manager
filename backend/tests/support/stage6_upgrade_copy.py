"""Real/fake shared exact backup and resumable staging assertions."""
from hashlib import sha256
import json

import pytest

from app.storage.s3.dataset_layout import key, marker, UPGRADE, UPGRADE_READY
from app.storage.s3.dataset_upgrade import _entries, plan_legacy_upgrade, split_legacy_row
from app.storage.s3.dataset_upgrade_copy import (
    create_legacy_backup, verify_legacy_backup, stage_legacy_upgrade,
)
from tests.support.stage6_corpus import exercise as golden


def snapshot(backend):
    result = {}
    for name in _entries(backend):
        response = backend.client.get_object(Bucket=backend.bucket, Key=name)
        try:
            result[name] = response["Body"].read()
        finally:
            response["Body"].close()
    return result


def exercise_copy(backend, factory, tmp_path, monkeypatch):
    golden(factory)
    plan = plan_legacy_upgrade(backend)
    before = snapshot(backend)
    root = tmp_path / "backup"
    digest = create_legacy_backup(backend, root)
    manifest, checked = verify_legacy_backup(root, backend)
    assert checked == digest and manifest["plan"] == plan
    assert {key(backend, entry["key"]): (root / "objects" / entry["sha256"]).read_bytes()
            for entry in manifest["entries"]} == before
    assert snapshot(backend) == before
    with pytest.raises(FileExistsError):
        create_legacy_backup(backend, root)
    blob = root / "objects" / manifest["entries"][0]["sha256"]
    original = blob.read_bytes()
    blob.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="length/hash mismatch"):
        stage_legacy_upgrade(backend, root)
    assert snapshot(backend) == before
    blob.write_bytes(original)

    client = backend.client
    put = client.put_object
    intent_key, ready_key = key(backend, UPGRADE), key(backend, UPGRADE_READY)
    def reject_intent(**kwargs):
        assert kwargs["Key"] == intent_key
        raise OSError("intent not written")
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", reject_intent)
        with pytest.raises(OSError, match="intent not written"):
            stage_legacy_upgrade(backend, root)
    assert snapshot(backend) == before
    # Intent persisted but acknowledgement lost: normal startup must refuse,
    # including before there are any staged v2 documents.
    def lose_intent(**kwargs):
        result = put(**kwargs)
        if kwargs["Key"] == intent_key:
            raise OSError("lost intent response")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", lose_intent)
        with pytest.raises(OSError, match="lost intent"):
            stage_legacy_upgrade(backend, root)
    staged = snapshot(backend)
    assert set(staged) - set(before) == {intent_key}
    assert marker(backend) is None
    with pytest.raises(ValueError, match="upgrade in progress"):
        with factory():
            pytest.fail("incomplete upgrade opened")
    assert snapshot(backend) == staged
    dataset_key = next(k for k in before if k.startswith(key(backend, "records/datasets/")))
    put(Bucket=backend.bucket, Key=dataset_key, Body=before[dataset_key] + b" ")
    altered = snapshot(backend)
    with pytest.raises(ValueError, match="Source differs"):
        stage_legacy_upgrade(backend, root)
    assert snapshot(backend) == altered
    put(Bucket=backend.bucket, Key=dataset_key, Body=before[dataset_key])

    # Refuse a failed document write before the provider commits it.
    def reject_document(**kwargs):
        assert "/datasets-v2/" in kwargs["Key"]
        raise OSError("document not written")
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", reject_document)
        with pytest.raises(OSError, match="document not written"):
            stage_legacy_upgrade(backend, root)
    assert snapshot(backend) == staged

    # Partial document copy, after an actual durable write.
    hit = []
    def lose_document(**kwargs):
        result = put(**kwargs)
        if "/datasets-v2/" in kwargs["Key"]:
            hit.append(kwargs["Key"])
            raise OSError("lost staged document response")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", lose_document)
        with pytest.raises(OSError, match="lost staged"):
            stage_legacy_upgrade(backend, root)
    assert len(hit) == 1
    first = hit[0]
    partial = snapshot(backend)
    assert set(partial) - set(before) == {intent_key, first}
    put(Bucket=backend.bucket, Key=first, Body=b"corrupt")
    damaged = snapshot(backend)
    with pytest.raises(ValueError, match="corrupt staged"):
        stage_legacy_upgrade(backend, root)
    assert snapshot(backend) == damaged
    put(Bucket=backend.bucket, Key=first, Body=partial[first])

    def reject_ready(**kwargs):
        assert kwargs["Key"] != first, "resume rewrote verified staged bytes"
        if kwargs["Key"] == ready_key:
            raise OSError("ready not written")
        return put(**kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", reject_ready)
        with pytest.raises(OSError, match="ready not written"):
            stage_legacy_upgrade(backend, root)
    assert ready_key not in snapshot(backend)

    # Completion marker durable, but caller did not receive acknowledgement.
    def lose_ready(**kwargs):
        assert kwargs["Key"] != first, "resume rewrote verified staged bytes"
        result = put(**kwargs)
        if kwargs["Key"] == ready_key:
            raise OSError("lost ready response")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", lose_ready)
        with pytest.raises(OSError, match="lost ready"):
            stage_legacy_upgrade(backend, root)
    complete = snapshot(backend)
    assert ready_key in complete
    def no_write(**kwargs):
        pytest.fail("exact repeated staging must be read-only")
    with monkeypatch.context() as patch:
        patch.setattr(client, "put_object", no_write)
        result = stage_legacy_upgrade(backend, root)
    assert result["staged"] and not result["activated"]
    assert result["candidate_objects"] == plan["candidate_objects"]
    assert result["candidate_sha256"] == plan["candidate_sha256"]
    assert result["backup_sha256"] == digest
    assert snapshot(backend) == complete
    assert {k: complete[k] for k in before} == before
    expected = {key(backend, f"datasets-v2/{result['generation']}/{suffix}"): raw
                for suffix, raw in split_legacy_row(json.loads(before[dataset_key]))}
    assert {k: v for k, v in complete.items() if "/datasets-v2/" in k} == expected
    assert marker(backend) is None
    with pytest.raises(ValueError, match="upgrade in progress"):
        with factory():
            pytest.fail("staged generation activated implicitly")
    assert snapshot(backend) == complete
    print("STAGE6 C2 COPY PASS - exact backup, six before/after intent/document/ready SDK failures, conflict refusal, exact resume, no activation", flush=True)
