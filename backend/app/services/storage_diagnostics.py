"""Storage-neutral read/write smoke test. No user data is modified."""
import hashlib
import uuid

from app.storage.contracts.base import StorageBackend


def run_storage_self_test(storage: StorageBackend) -> dict[str, object]:
    probe_id = str(uuid.uuid4())
    content = ("Image Dataset Manager: " + probe_id).encode("utf-8")
    metadata = {"id": probe_id, "schema_version": 1, "kind": "stage1_probe"}
    try:
        storage.write_probe(probe_id, metadata, content)
        actual = storage.read_probe(probe_id)
        if actual.metadata != metadata or actual.data != content:
            raise RuntimeError("Storage returned data different from what was written")
        return {
            "ok": True,
            "checks": ["metadata_write_read", "binary_write_read", "sha256_equality", "cleanup"],
            "sha256": hashlib.sha256(actual.data).hexdigest(),
            "metadata_valid": True,
            "binary_valid": True,
        }
    finally:
        storage.delete_probe(probe_id)
