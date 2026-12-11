"""Storage primitive tests shared by fake and actual isolated SILO.

These payloads are synthetic documents, not real Asset/Annotation references.
Domain semantics, HTTP integration and physical TCP gates belong to later B/C.
"""
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.storage.s3.dataset_v2_documents import (
    DatasetV2Documents, MAX_INTENT, MAX_PAYLOAD, canonical, decode, make_locator,
)


def now():
    return datetime.now(timezone.utc).isoformat()


def validate(intent, old, new):
    # Test hook, not the real domain validator. Ensure it is invoked on
    # normal write and recovery and receives the actual verified documents.
    assert (old is None) == (intent["locator_before"] is None)
    assert (new is None) == (intent["locator_after"] is None)
    if new is not None:
        assert make_locator(new) == intent["locator_after"]
    if old is not None:
        assert make_locator(old) == intent["locator_before"]
    if intent["action"] == "publish":
        assert old["items"] == new["items"]


def intent(store, action, before, after, old=None, new=None):
    return {"schema_version": 2, "generation": store.generation, "id": str(uuid4()),
            "action": action, "head_before": before, "head_after": after,
            "locator_before": old, "locator_after": new,
            "audit": {"schema_version": 1, "id": str(uuid4()),
                      "entity_type": "dataset_version" if new else "dataset",
                      "entity_id": new["id"] if new else after["id"],
                      "action": "create" if action == "draft" else action,
                      "created_at": now()}}


def setup(backend, *, validate_hook=validate):
    store = DatasetV2Documents(backend, str(uuid4()), validate=validate_hook)
    store.recover()
    t = now()
    head = {"schema_version": 2, "id": str(uuid4()), "project_id": str(uuid4()),
            "name": "v2 test", "description": None, "revision": 1, "created_at": t,
            "updated_at": t, "deleted_at": None, "version_count": 0,
            "latest_version_id": None, "draft_version_id": None}
    store.commit(intent(store, "create", None, head))
    payload = {"id": str(uuid4()), "dataset_id": head["id"], "version_no": 1,
               "revision": 1, "state": "draft", "created_at": now(), "published_at": None,
               "items": [], "split_provenance": None}
    locator = make_locator(payload)
    draft_head = {**head, "revision": 2, "updated_at": now(), "version_count": 1,
                  "latest_version_id": payload["id"], "draft_version_id": payload["id"]}
    store.commit(intent(store, "draft", head, draft_head, new=locator), payload)
    return store, draft_head, locator, payload


def edit(store, head, locator, payload, count=1):
    changed = {**payload, "revision": payload["revision"] + 1,
               "items": [{"asset_id": str(uuid4()), "annotation_revision_id": None,
                          "split": "train"} for _ in range(count)]}
    after = {**head, "revision": head["revision"] + 1, "updated_at": now()}
    new = make_locator(changed)
    return intent(store, "items", head, after, locator, new), changed


def exercise_faults(backend, monkeypatch):
    for phase in ("payload", "intent", "locator", "head", "audit", "delete"):
        for after_write in (False, True):
            store, head, locator, payload = setup(backend)
            tx, changed = edit(store, head, locator, payload)
            new = tx["locator_after"]
            keys = {"payload": store.payload_key(new), "intent": store.intent_key(tx["id"]),
                    "locator": store.locator_key(head["id"], 1), "head": store.head_key(head["id"]),
                    "audit": store.audit_key(tx["audit"]), "delete": store.intent_key(tx["id"])}
            target = keys[phase]
            put, delete = store.client.put_object, store.client.delete_object
            fired = []
            def fail_put(**kwargs):
                if phase != "delete" and kwargs["Key"] == target:
                    fired.append(target)
                    if after_write:
                        put(**kwargs)
                    raise OSError("injected write failure")
                return put(**kwargs)
            def fail_delete(**kwargs):
                if phase == "delete" and kwargs["Key"] == target:
                    fired.append(target)
                    if after_write:
                        delete(**kwargs)
                    raise OSError("injected delete failure")
                return delete(**kwargs)
            with monkeypatch.context() as patch:
                patch.setattr(store.client, "put_object", fail_put)
                patch.setattr(store.client, "delete_object", fail_delete)
                with pytest.raises(OSError):
                    store.commit(tx, changed)
            assert len(fired) == 1 and store.dirty
            with pytest.raises(RuntimeError, match="require recovery"):
                store.commit(tx, changed)
            reopened = DatasetV2Documents(backend, store.generation, validate=validate)
            reopened.recover()
            committed = phase not in ("payload", "intent") or (phase == "intent" and after_write)
            assert not reopened.pending()
            assert reopened._read(keys["head"], 16384) == (tx["head_after"] if committed else head)
            assert reopened._read(keys["locator"], 16384) == (new if committed else locator)
            assert reopened._read(keys["audit"], 16384, optional=True) == (tx["audit"] if committed else None)
            assert reopened.read_payload(locator) == payload
            if committed:
                assert reopened.read_payload(new) == changed
            print(f"STAGE6 B1 SDK FAULT PASS {phase} after={after_write} committed={committed}", flush=True)


def exercise_bounded(backend):
    store, head, locator, payload = setup(backend)
    tx, changed = edit(store, head, locator, payload, 10000)
    assert len(canonical(tx, MAX_INTENT)) < 4096
    assert len(canonical(changed, MAX_PAYLOAD)) > MAX_INTENT
    store.commit(tx, changed)
    head, locator = tx["head_after"], tx["locator_after"]
    published = {**changed, "revision": changed["revision"] + 1, "state": "published",
                 "published_at": now()}
    published_locator = make_locator(published)
    frozen_head = {**head, "revision": head["revision"] + 1, "updated_at": now(), "draft_version_id": None}
    store.commit(intent(store, "publish", head, frozen_head, locator, published_locator), published)
    frozen_key = store.payload_key(published_locator)
    frozen_raw = store._raw(frozen_key, MAX_PAYLOAD)
    next_payload = {**changed, "id": str(uuid4()), "version_no": 2, "revision": 1}
    next_locator = make_locator(next_payload)
    next_head = {**frozen_head, "revision": frozen_head["revision"] + 1, "updated_at": now(),
                 "version_count": 2, "latest_version_id": next_payload["id"], "draft_version_id": next_payload["id"]}
    next_tx = intent(store, "draft", frozen_head, next_head, new=next_locator)
    assert len(canonical(next_tx, MAX_INTENT)) < 4096
    store.commit(next_tx, next_payload)
    assert store._raw(frozen_key, MAX_PAYLOAD) == frozen_raw
    assert store.read_payload(published_locator) == published
    assert store.read_payload(next_locator) == next_payload
    assert not store.pending()
    print("STAGE6 B1 BOUNDED DOCUMENTS PASS - 10000 synthetic items, immutable previous publication", flush=True)
