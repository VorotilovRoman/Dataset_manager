"""Shared read-only legacy preflight on fake and actual disposable SILO."""
from hashlib import sha256
import json

import pytest

from app.storage.s3.dataset_layout import key, marker
from app.storage.s3.dataset_upgrade import plan_legacy_upgrade
from tests.support.stage6_corpus import exercise as golden


def exercise_preflight(backend, factory):
    golden(factory)
    client, bucket = backend.client, backend.bucket

    def snapshot():
        result, token = {}, None
        while True:
            args = {"Bucket": bucket, "Prefix": backend.prefix + "/"}
            if token:
                args["ContinuationToken"] = token
            page = client.list_objects_v2(**args)
            for item in page.get("Contents", []):
                response = client.get_object(Bucket=bucket, Key=item["Key"])
                try:
                    result[item["Key"]] = response["Body"].read()
                finally:
                    response["Body"].close()
            if not page.get("IsTruncated"):
                return result
            token = page["NextContinuationToken"]

    def put(name, raw):
        client.put_object(Bucket=bucket, Key=name, Body=raw)

    before = snapshot()
    assert marker(backend) is None
    plan = plan_legacy_upgrade(backend)
    assert plan == plan_legacy_upgrade(backend)
    assert plan["counts"] == {"datasets": 1, "versions": 2, "published": 1,
                              "drafts": 1, "items": 6, "archived_datasets": 1, "assets": 6}
    assert plan["source_objects"] == len(before)
    assert plan["source_raw_bytes"] == sum(map(len, before.values()))
    assert plan["candidate_objects"] == 5 and plan["candidate_raw_bytes"] > 0
    assert len(plan["source_sha256"]) == len(plan["candidate_sha256"]) == 64
    assert not plan["backup_created"] and not plan["activated"]
    assert snapshot() == before

    def refused(match):
        damaged = snapshot()
        with pytest.raises(ValueError, match=match):
            plan_legacy_upgrade(backend)
        assert snapshot() == damaged

    for prefix in ("catalog", "assets", "annotations", "datasets"):
        pending = key(backend, f"system/{prefix}/transactions/stray.json")
        put(pending, b"{}")
        refused("Pending S3 intent")
        client.delete_object(Bucket=bucket, Key=pending)

    asset_key = next(k for k in before if k.startswith(key(backend, "records/assets/")))
    asset = json.loads(before[asset_key])
    original = next(k for k, raw in before.items() if sha256(raw).hexdigest() == asset["facts"]["sha256"])
    put(original, b"corrupt")
    refused("length/hash mismatch")
    put(original, before[original])
    dataset_key = next(k for k in before if k.startswith(key(backend, "records/datasets/")))
    put(dataset_key, b'{"id":"a","id":"b"}')
    refused("Duplicate legacy JSON field")
    put(dataset_key, before[dataset_key])
    # Change exact source bytes without changing normalized dataset graph.
    put(dataset_key, before[dataset_key] + b" ")
    changed = plan_legacy_upgrade(backend)
    assert changed["source_sha256"] != plan["source_sha256"]
    assert changed["candidate_sha256"] == plan["candidate_sha256"]
    put(dataset_key, before[dataset_key])
    assert plan_legacy_upgrade(backend) == plan
    assert snapshot() == before
    print("STAGE6 C1 PREFLIGHT PASS - legacy golden, exact hashes, pending/corruption refusal, no writes", flush=True)
