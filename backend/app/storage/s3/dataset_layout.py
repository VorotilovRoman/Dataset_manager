"""Explicit dataset layout selection. No implicit activation or upgrade.

The marker is authoritative. Existing unmarked v1 stores remain v1. An
unmarked v2 tree is never interpreted as an empty v1 store. This version
does not support coexistence with preserved legacy aggregates (Stage6-C).
"""
from uuid import uuid4

from botocore.exceptions import ClientError

from app.storage.s3.dataset_v2_documents import canonical, decode, uuid_text, MAX_METADATA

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


def marker(backend):
    try:
        response = backend.client.get_object(Bucket=backend.bucket, Key=key(backend, MARKER))
    except ClientError as exc:
        if str(exc.response.get("Error", {}).get("Code")) in {"404", "NoSuchKey", "NotFound"}:
            return None
        raise
    body = response["Body"]
    try:
        doc = decode(body.read(MAX_METADATA + 1), MAX_METADATA)
    finally:
        body.close()
    if set(doc) != {"schema_version", "generation"} or type(doc["schema_version"]) is not int or doc["schema_version"] != 2:
        raise ValueError("Unsupported dataset layout marker")
    uuid_text(doc["generation"])
    return doc


def select_layout(backend):
    if exists(backend, UPGRADE) or exists(backend, UPGRADE_READY):
        raise ValueError("Dataset upgrade in progress; explicit maintenance required")
    doc = marker(backend)
    if doc is None:
        if any(exists(backend, suffix) for suffix in V2):
            raise ValueError("Unmarked v2 dataset objects; explicit recovery required")
        return None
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
            return doc["generation"]
        token = page["NextContinuationToken"]


def activate_empty(backend):
    """Offline maintenance only. Caller must exclude all other writers.

    Conditional create prevents replacing an existing marker. No distributed
    writer lock is implied. Refuse existing dataset records/transactions.
    """
    backend.check_ready()
    current = select_layout(backend)
    if current is not None:
        raise ValueError("Dataset v2 already activated")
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
    return S3DatasetV2Repository(backend, catalog, annotations, generation=generation)
