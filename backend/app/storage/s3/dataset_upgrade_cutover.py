"""Explicit offline cutover and conservative rollback, no deletes.

The sole active layout pointer is layout.json. Upgrade intent/ready and
legacy aggregates are retained. Rollback is permitted only for an unchanged
source and unchanged complete staged generation, including audit and binaries.
After rollback the v1 store may evolve, but this stale migration is terminal.
A new upgrade after rollback needs a separately designed re-staging workflow.
"""
from uuid import uuid4

from app.storage.s3.dataset_layout import (
    MARKER, key, marker, receipt, receipt_hash, legacy_hash, staged_hash, select_layout,
)
from app.storage.s3.dataset_upgrade import _plan_legacy_upgrade
from app.storage.s3.dataset_upgrade_copy import verify_legacy_backup, _candidate_inventory
from app.storage.s3.dataset_v2_documents import canonical, MAX_METADATA, DatasetV2Documents


def _verify(backend, directory, active):
    backend.check_ready()
    manifest, backup_hash = verify_legacy_backup(directory, backend)
    plan = manifest["plan"]
    ready = receipt(backend)
    if (ready["backup_sha256"] != backup_hash
            or ready["source_sha256"] != plan["source_sha256"]
            or ready["candidate_sha256"] != plan["candidate_sha256"]
            or ready["candidate_objects"] != plan["candidate_objects"]):
        raise ValueError("Upgrade receipt differs from backup")
    generation = ready["generation"]
    if active is not None and (active.get("generation") != generation
                               or active.get("receipt_sha256") != receipt_hash(ready)):
        raise ValueError("Active layout differs from upgrade receipt")
    if _plan_legacy_upgrade(backend, generation, active=active) != plan:
        raise ValueError("Source changed since backup; cutover/rollback refused")
    expected, digest = _candidate_inventory(backend)
    if (len(expected), digest) != (ready["candidate_objects"], ready["candidate_sha256"]):
        raise ValueError("Candidate inventory differs from receipt")
    if staged_hash(backend, generation) != (len(expected), digest):
        raise ValueError("Staged generation changed; cutover/rollback refused")
    # Semantic validation of actual candidate bytes, without any recovery/write.
    if _plan_legacy_upgrade(backend, generation, active=active, verify_candidate=True) != plan:
        raise ValueError("Source changed during verification")
    doc = {"schema_version": 2, "generation": generation, "receipt_sha256": receipt_hash(ready),
           "legacy_sha256": legacy_hash(backend)}
    if active is not None and active != {**doc, "schema_version": active["schema_version"]}:
        raise ValueError("Layout fingerprint mismatch")
    return doc


def activate_legacy_upgrade(backend, directory):
    current = marker(backend)
    if current is not None and (current["schema_version"] != 2 or "receipt_sha256" not in current):
        raise ValueError("Incompatible active layout; repeated migration after rollback refused")
    doc = _verify(backend, directory, current)
    if current is None:
        backend.client.put_object(Bucket=backend.bucket, Key=key(backend, MARKER),
                                  Body=canonical(doc, MAX_METADATA), ContentType="application/json",
                                  IfNoneMatch="*")
    if marker(backend) != doc or select_layout(backend) != doc["generation"]:
        raise ValueError("Cutover readback mismatch")
    return {"activated": True, **doc}


def rollback_legacy_upgrade(backend, directory):
    current = marker(backend)
    if current is None or "receipt_sha256" not in current:
        raise ValueError("No migrated layout to roll back")
    if current["schema_version"] == 1:
        # A previous rollback already committed. Source v1 may have evolved;
        # never try to reactivate the now stale staged generation.
        manifest, backup_hash = verify_legacy_backup(directory, backend)
        if receipt(backend)["backup_sha256"] != backup_hash or select_layout(backend) is not None:
            raise ValueError("Rollback receipt mismatch")
        return {"activated": False, "rolled_back": True, **current}
    doc = _verify(backend, directory, current)
    rolled = {**doc, "schema_version": 1}
    # Single atomic object replacement. All writers excluded by offline
    # maintenance. No distributed CAS or concurrent CLI guarantee claimed.
    if marker(backend) != current:
        raise ValueError("Layout changed before rollback")
    backend.client.put_object(Bucket=backend.bucket, Key=key(backend, MARKER),
                              Body=canonical(rolled, MAX_METADATA), ContentType="application/json")
    if marker(backend) != rolled or select_layout(backend) is not None:
        raise ValueError("Rollback readback mismatch")
    return {"activated": False, "rolled_back": True, **rolled}
