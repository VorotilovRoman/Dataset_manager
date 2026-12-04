"""Explicit dataset layout selection. No implicit activation or upgrade.

The marker is authoritative. Existing unmarked v1 stores remain v1. An
unmarked v2 tree is never interpreted as an empty v1 store. Migrated v2 binds a completed upgrade receipt and preserved legacy bytes.
An explicit rollback pointer is permitted only by offline cutover checks.
"""
from uuid import uuid4
from hashlib import sha256

from botocore.exceptions import ClientError

from app.storage.s3.dataset_v2_documents import canonical, decode, uuid_text, digest_text, MAX_METADATA

MARKER = "system/datasets/layout.json"
UPGRADE = "system/datasets/upgrade.json"
UPGRADE_READY = "system/datasets/upgrade-ready.json"
V1 = ("records/datasets/", "system/datasets/transactions/")
V2 = ("datasets-v2/", "system/datasets/transactions-v2/")


def key(backend, suffix):
    return f"{backend.prefix}/{suffix}"


def exists(backend, suffix):
    page = backend.client.list_objects_v2(Bucket=backend.bucket, Prefix=key(backend, suffix), MaxKeys=1)
    return bool(page.get("Contents"))


def _read_optional(backend, suffix):
    try:
        response = backend.client.get_object(Bucket=backend.bucket, Key=key(backend, suffix))
    except ClientError as exc:
        if str(exc.response.get("Error", {}).get("Code")) in {"404", "NoSuchKey", "NotFound"}:
            return None
        raise
    body = response["Body"]
    try:
        return decode(body.read(MAX_METADATA + 1), MAX_METADATA)
    finally:
        body.close()


def marker(backend):
    doc = _read_optional(backend, MARKER)
    if doc is None:
        return None
    simple = {"schema_version", "generation"}
    migrated = simple | {"receipt_sha256", "legacy_sha256"}
    if (type(doc.get("schema_version")) is not int
            or not (set(doc) == simple and doc["schema_version"] == 2
                    or set(doc) == migrated and doc["schema_version"] in (1, 2))):
        raise ValueError("Unsupported dataset layout marker")
    uuid_text(doc["generation"])
    if set(doc) == migrated:
        digest_text(doc["receipt_sha256"])
        digest_text(doc["legacy_sha256"])
    return doc


def receipt(backend):
    intent = _read_optional(backend, UPGRADE)
    ready = _read_optional(backend, UPGRADE_READY)
    fields = {"schema_version", "generation", "source_sha256", "candidate_sha256", "backup_sha256"}
    if (intent is None or ready is None or set(intent) != fields
            or type(intent["schema_version"]) is not int or intent["schema_version"] != 1
            or set(ready) != fields | {"candidate_objects"}
            or type(ready["schema_version"]) is not int
            or any(ready[k] != intent[k] for k in fields)
            or type(ready["candidate_objects"]) is not int or ready["candidate_objects"] < 0):
        raise ValueError("Invalid or incomplete upgrade receipt")
    uuid_text(intent["generation"])
    for field in ("source_sha256", "candidate_sha256", "backup_sha256"):
        digest_text(intent[field])
    return ready


def receipt_hash(ready):
    return sha256(canonical(ready, MAX_METADATA)).hexdigest()


def legacy_hash(backend):
    from app.storage.s3.dataset_upgrade import _entries, _feed, _hash_object
    digest = sha256(b"idm-preserved-v1-datasets-v1")
    for name in _entries(backend, V1[0]):
        size, checksum = _hash_object(backend, name)
        _feed(digest, name[len(backend.prefix)+1:], size, checksum)
    return digest.hexdigest()


def staged_hash(backend, generation):
    from app.storage.s3.dataset_upgrade import _entries, _feed, _hash_object
    prefix = "datasets-v2/" + generation + "/"
    digest = sha256(b"idm-v2-candidate-inventory-v1")
    keys = _entries(backend, prefix)
    for name in keys:
        size, checksum = _hash_object(backend, name)
        _feed(digest, name[len(key(backend, prefix)):], size, checksum)
    return len(keys), digest.hexdigest()


def select_layout(backend):
    doc = marker(backend)
    if doc is None:
        if exists(backend, UPGRADE) or exists(backend, UPGRADE_READY):
            raise ValueError("Dataset upgrade in progress; explicit maintenance required")
        if any(exists(backend, suffix) for suffix in V2):
            raise ValueError("Unmarked v2 dataset objects; explicit recovery required")
        return None
    migrated = "receipt_sha256" in doc
    if migrated:
        ready = receipt(backend)
        if ready["generation"] != doc["generation"] or receipt_hash(ready) != doc["receipt_sha256"]:
            raise ValueError("Dataset upgrade receipt mismatch")
        if doc["schema_version"] == 2:
            if exists(backend, V1[1]) or legacy_hash(backend) != doc["legacy_sha256"]:
                raise ValueError("Preserved legacy dataset bytes changed or pending legacy intent")
        elif (exists(backend, V2[1]) or staged_hash(backend, doc["generation"])
              != (ready["candidate_objects"], ready["candidate_sha256"])):
            raise ValueError("Rolled back v2 generation changed")
    else:
        if exists(backend, UPGRADE) or exists(backend, UPGRADE_READY):
            raise ValueError("Unexpected upgrade receipt for fresh layout")
        if any(exists(backend, suffix) for suffix in V1):
            raise ValueError("Legacy dataset store requires explicit upgrade")
    # Refuse a foreign generation rather than silently ignoring its records.
    prefix = key(backend, V2[0])
    allowed = prefix + doc["generation"] + "/"
    token = None
    while True:
        options = {"Bucket": backend.bucket, "Prefix": prefix}
        if token:
            options["ContinuationToken"] = token
        page = backend.client.list_objects_v2(**options)
        if any(not item["Key"].startswith(allowed) for item in page.get("Contents", [])):
            raise ValueError("Foreign v2 dataset generation; explicit recovery required")
        if not page.get("IsTruncated"):
            return doc["generation"] if doc["schema_version"] == 2 else None
        token = page["NextContinuationToken"]


def activate_empty(backend):
    """Offline maintenance only. Caller must exclude all other writers.

    Conditional create prevents replacing an existing marker. No distributed
    writer lock is implied. Refuse existing dataset records/transactions.
    """
    backend.check_ready()
    current = select_layout(backend)
    if current is not None or marker(backend) is not None:
        raise ValueError("Dataset v2 already activated or migration rolled back")
    if any(exists(backend, suffix) for suffix in V1 + V2):
        raise ValueError("Only an empty dataset namespace can be activated; use explicit upgrade")
    doc = {"schema_version": 2, "generation": str(uuid4())}
    backend.client.put_object(Bucket=backend.bucket, Key=key(backend, MARKER),
                              Body=canonical(doc, MAX_METADATA), ContentType="application/json",
                              IfNoneMatch="*")
    if marker(backend) != doc:
        raise ValueError("Dataset layout activation readback failed")
    return doc


def make_dataset_repository(backend, catalog, annotations, generation):
    if generation is None:
        from app.storage.s3.dataset_repository import S3DatasetRepository
        return S3DatasetRepository(backend, catalog, annotations)
    from app.storage.s3.dataset_v2_repository import S3DatasetV2Repository
    doc = marker(backend)
    return S3DatasetV2Repository(backend, catalog, annotations, generation=generation,
                                 preserved_legacy=bool(doc and "receipt_sha256" in doc))
