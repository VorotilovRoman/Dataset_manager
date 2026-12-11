"""Stage6-C.2: exact byte backup and resumable offline staging.

All other writers MUST be stopped. No marker activation or deletion of
source/staged S3 objects. The immutable upgrade intent blocks normal startup.
Backup paths are content hashes, never source-provided filesystem paths.
"""
from hashlib import sha256
import os
from pathlib import Path
import shutil
from uuid import uuid4

from app.storage.s3.dataset_layout import UPGRADE, UPGRADE_READY, marker, key
from app.storage.s3.dataset_upgrade import (
    CHUNK, _entries, _feed, _hash_object, _plan_legacy_upgrade,
    _raw_legacy, plan_legacy_upgrade, split_legacy_row,
)
from app.storage.s3.dataset_repository import RECORDS
from app.storage.s3.dataset_v2_documents import (
    DatasetV2Documents, MAX_METADATA, MAX_PAYLOAD, canonical, decode, digest_text, uuid_text,
)

MAX_MANIFEST = 64 * 1024 * 1024
FORMAT = "idm-s3-legacy-byte-backup-1"


def _file_hash(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe backup file")
    digest, size = sha256(), 0
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            size += len(block)
            digest.update(block)
    return size, digest.hexdigest()


def _write_file(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def _backup_root(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir() or (root / "objects").is_symlink() or not (root / "objects").is_dir():
        raise ValueError("Missing or unsafe backup directory")
    return root


def _inventory_hash(entries):
    digest = sha256(b"idm-v1-source-inventory-v1")
    for entry in entries:
        _feed(digest, entry["key"], entry["bytes"], entry["sha256"])
    return digest.hexdigest()


def create_legacy_backup(backend, directory):
    """Create a new directory only. Incomplete directories never verify."""
    plan = plan_legacy_upgrade(backend)
    root = Path(directory)
    if shutil.disk_usage(root.parent).free < plan["source_raw_bytes"]:
        raise OSError("Insufficient space for source backup")
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    blobs = root / "objects"
    blobs.mkdir(mode=0o700)
    entries = []
    for source_key in _entries(backend):
        response = backend.client.get_object(Bucket=backend.bucket, Key=source_key)
        body = response["Body"]
        temp = blobs / ".partial"
        digest, size = sha256(), 0
        try:
            with temp.open("xb") as stream:
                while block := body.read(CHUNK):
                    stream.write(block)
                    digest.update(block)
                    size += len(block)
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            body.close()
        if "ContentLength" in response and response["ContentLength"] != size:
            raise ValueError("Backup source length changed")
        checksum = digest.hexdigest()
        dest = blobs / checksum
        if dest.exists():
            if _file_hash(dest) != (size, checksum):
                raise ValueError("Backup blob conflict")
            temp.unlink()
        else:
            os.replace(temp, dest)
        entries.append({"key": source_key[len(backend.prefix)+1:], "bytes": size, "sha256": checksum})
    if _inventory_hash(entries) != plan["source_sha256"] or plan_legacy_upgrade(backend) != plan:
        raise ValueError("Source changed during backup")
    manifest = {"format": FORMAT, "bucket": backend.bucket, "prefix": backend.prefix,
                "plan": plan, "entries": entries}
    raw = canonical(manifest, MAX_MANIFEST)
    _write_file(root / "manifest.partial", raw)
    os.replace(root / "manifest.partial", root / "manifest.json")
    # Completion is represented by a verified manifest, never a partial file.
    return verify_legacy_backup(root, backend)[1]


def verify_legacy_backup(directory, backend):
    root = _backup_root(directory)
    file = root / "manifest.json"
    if file.is_symlink() or not file.is_file():
        raise ValueError("Incomplete or unsafe backup manifest")
    with file.open("rb") as stream:
        raw = stream.read(MAX_MANIFEST + 1)
    manifest = decode(raw, MAX_MANIFEST)
    if (set(manifest) != {"format", "bucket", "prefix", "plan", "entries"}
            or manifest["format"] != FORMAT or manifest["bucket"] != backend.bucket
            or manifest["prefix"] != backend.prefix):
        raise ValueError("Backup source identity mismatch")
    seen, hashes = set(), {}
    entries = manifest["entries"]
    if not isinstance(entries, list):
        raise ValueError("Invalid backup inventory")
    for entry in entries:
        if (not isinstance(entry, dict) or set(entry) != {"key", "bytes", "sha256"}
                or not isinstance(entry["key"], str) or not entry["key"]
                or entry["key"] in seen or type(entry["bytes"]) is not int or entry["bytes"] < 0):
            raise ValueError("Invalid backup inventory entry")
        seen.add(entry["key"])
        checksum = digest_text(entry["sha256"])
        if checksum not in hashes:
            hashes[checksum] = _file_hash(root / "objects" / checksum)
        if hashes[checksum] != (entry["bytes"], checksum):
            raise ValueError("Backup blob length/hash mismatch")
    if [e["key"] for e in entries] != sorted(seen):
        raise ValueError("Noncanonical backup inventory order")
    if set(p.name for p in (root / "objects").iterdir()) != set(hashes):
        raise ValueError("Unexpected backup blob")
    plan = manifest["plan"]
    if (plan["source_objects"] != len(entries)
            or plan["source_raw_bytes"] != sum(e["bytes"] for e in entries)
            or plan["source_sha256"] != _inventory_hash(entries)):
        raise ValueError("Backup inventory fingerprint mismatch")
    return manifest, sha256(raw).hexdigest()


def _candidate(backend):
    """Stream one bounded aggregate at a time; do not keep history payloads."""
    for source_key in _entries(backend, RECORDS):
        _, row = _raw_legacy(backend, source_key)
        yield from split_legacy_row(row)


def _candidate_inventory(backend):
    expected = {}
    for suffix, raw in _candidate(backend):
        if suffix in expected:
            raise ValueError("Duplicate staged document")
        expected[suffix] = (len(raw), sha256(raw).hexdigest())
    digest = sha256(b"idm-v2-candidate-inventory-v1")
    for suffix, (size, checksum) in sorted(expected.items()):
        _feed(digest, suffix, size, checksum)
    return expected, digest.hexdigest()


def _put_exact(docs, name, raw, limit):
    actual = docs._raw(name, limit, optional=True)
    if actual is None:
        docs.client.put_object(Bucket=docs.bucket, Key=name, Body=raw,
                               ContentType="application/json", IfNoneMatch="*")
    elif actual != raw:
        raise ValueError("Staged document conflict")
    if docs._raw(name, limit) != raw:
        raise ValueError("Staged document readback mismatch")


def stage_legacy_upgrade(backend, directory):
    """Resume exact intent or start a new generation with verified backup.

    The caller must keep the same source and backup; no overwrite/cleanup
    of unexpected or corrupt staged bytes. No activation is performed.
    """
    backend.check_ready()
    if marker(backend) is not None:
        raise ValueError("Dataset v2 already activated")
    manifest, backup_hash = verify_legacy_backup(directory, backend)
    plan = manifest["plan"]
    bootstrap = DatasetV2Documents(backend, str(uuid4()), validate=lambda *_: None)
    intent_key, ready_key = key(backend, UPGRADE), key(backend, UPGRADE_READY)
    intent = bootstrap._read(intent_key, MAX_METADATA, optional=True)
    if intent is None:
        if bootstrap._raw(ready_key, MAX_METADATA, optional=True) is not None:
            raise ValueError("Upgrade ready marker without intent")
        if plan_legacy_upgrade(backend) != plan:
            raise ValueError("Source differs from verified backup")
        intent = {"schema_version": 1, "generation": bootstrap.generation,
                  "source_sha256": plan["source_sha256"], "candidate_sha256": plan["candidate_sha256"],
                  "backup_sha256": backup_hash}
    else:
        if (set(intent) != {"schema_version", "generation", "source_sha256", "candidate_sha256", "backup_sha256"}
                or type(intent["schema_version"]) is not int or intent["schema_version"] != 1
                or intent["source_sha256"] != plan["source_sha256"]
                or intent["candidate_sha256"] != plan["candidate_sha256"]
                or intent["backup_sha256"] != backup_hash):
            raise ValueError("Upgrade intent conflicts with verified backup")
        uuid_text(intent["generation"])
    generation = intent["generation"]
    if _plan_legacy_upgrade(backend, generation) != plan:
        raise ValueError("Source differs from verified backup")
    docs = DatasetV2Documents(backend, generation, validate=lambda *_: None)
    expected, digest = _candidate_inventory(backend)
    if (digest != plan["candidate_sha256"] or len(expected) != plan["candidate_objects"]
            or sum(n for n, _ in expected.values()) != plan["candidate_raw_bytes"]):
        raise ValueError("Candidate differs from verified plan")
    base = docs.key(docs.base() + "/")
    ready = {**intent, "candidate_objects": len(expected)}
    ready_raw = canonical(ready, MAX_METADATA)
    prior_ready = docs._raw(ready_key, MAX_METADATA, optional=True)
    if prior_ready is not None and prior_ready != ready_raw:
        raise ValueError("Upgrade ready marker conflict")

    def inspect(require_complete=False):
        found = set()
        for object_key in _entries(backend, docs.base() + "/"):
            suffix = object_key[len(base):]
            if suffix not in expected or _hash_object(backend, object_key) != expected[suffix]:
                raise ValueError("Unexpected or corrupt staged document")
            found.add(suffix)
        if require_complete and found != set(expected):
            raise ValueError("Incomplete staged generation")
        return found

    found = inspect(require_complete=prior_ready is not None)
    _put_exact(docs, intent_key, canonical(intent, MAX_METADATA), MAX_METADATA)
    for suffix, raw in _candidate(backend):
        if (len(raw), sha256(raw).hexdigest()) != expected[suffix]:
            raise ValueError("Source changed during staged copy")
        if suffix not in found:
            _put_exact(docs, base + suffix, raw, MAX_PAYLOAD)
    inspect(require_complete=True)
    if _plan_legacy_upgrade(backend, generation) != plan:
        raise ValueError("Source changed during staged copy")
    _put_exact(docs, ready_key, ready_raw, MAX_METADATA)
    return {"generation": generation, "source_sha256": plan["source_sha256"],
            "candidate_sha256": digest, "candidate_objects": len(expected),
            "backup_sha256": backup_hash, "staged": True, "activated": False}
