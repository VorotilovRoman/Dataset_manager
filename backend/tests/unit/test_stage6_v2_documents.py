"""Private document primitive, no active repository wiring."""
from types import SimpleNamespace

import pytest

from app.storage.s3.dataset_v2_documents import (
    DatasetV2Documents, MAX_INTENT, MAX_PAYLOAD, canonical, decode,
)
from tests.contract.test_s3_storage import MemoryS3Client
from tests.support.stage6_v2_documents import setup, edit, exercise_faults, exercise_bounded, validate


def backend():
    return SimpleNamespace(client=MemoryS3Client(), bucket="test", prefix="isolated/v2")


def test_v2_bounded_and_immutable():
    exercise_bounded(backend())


def test_v2_all_sdk_faults(monkeypatch):
    exercise_faults(backend(), monkeypatch)


def test_v2_invalid_json_and_bounds():
    for raw in (b'{"a":1,"a":2}', b'{"a": 1}', b'{"a":NaN}', b'[]'):
        with pytest.raises(ValueError):
            decode(raw, MAX_INTENT)
    with pytest.raises(ValueError):
        canonical({"x": "a" * MAX_INTENT}, MAX_INTENT)
    with pytest.raises(ValueError):
        decode(b"a" * (MAX_INTENT + 1), MAX_INTENT)


def test_v2_recovery_corruption_and_order():
    b = backend()
    store, head, old, payload = setup(b)
    tx, changed = edit(store, head, old, payload)
    new = tx["locator_after"]
    journal = store.intent_key(tx["id"])
    payload_key = store.payload_key(new)
    b.client.objects[journal] = canonical(tx, MAX_INTENT)
    b.client.objects[payload_key] = b"{}"
    snapshot = dict(b.client.objects)
    fresh = DatasetV2Documents(b, store.generation, validate=validate)
    with pytest.raises(ValueError, match="length/hash"):
        fresh.recover()
    assert fresh.dirty and b.client.objects == snapshot
    b.client.objects[payload_key] = canonical(changed, MAX_PAYLOAD)
    # Head cannot be committed before locator.
    b.client.objects[store.head_key(head["id"])] = canonical(tx["head_after"], 16384)
    snapshot = dict(b.client.objects)
    with pytest.raises(ValueError, match="partial write order"):
        fresh.recover()
    assert fresh.dirty and b.client.objects == snapshot
    b.client.objects[store.head_key(head["id"])] = canonical(head, 16384)
    fresh.recover()
    assert not fresh.dirty and not fresh.pending()
    assert fresh.read_payload(new) == changed


def test_v2_validation_hook_refusal():
    b = backend()
    store, head, old, payload = setup(b)
    tx, changed = edit(store, head, old, payload)
    snapshot = dict(b.client.objects)
    def reject(*args):
        raise ValueError("semantic validation rejected")
    store.validate = reject
    with pytest.raises(ValueError, match="semantic validation"):
        store.commit(tx, changed)
    assert store.dirty and b.client.objects == snapshot
