"""Stage6-C.1: offline, strictly read-only legacy dataset upgrade preflight.

No recovery, copy, activation, local backup or deletion is performed here.
Run with every writer stopped. The returned digests describe exact observed
source bytes and deterministic candidate documents, not a distributed snapshot.
"""
from hashlib import sha256
import json
from types import SimpleNamespace

from app.domain.catalog import normalize_search
from app.storage.s3.asset_repository import S3AssetRepository
from app.storage.s3.annotation_repository import S3AnnotationRepository
from app.storage.s3.catalog_repository import S3CatalogRepository
from app.storage.s3.dataset_layout import exists, select_layout, marker, MARKER, UPGRADE, UPGRADE_READY
from app.storage.s3.dataset_repository import S3DatasetRepository, MAX_DOCUMENT, RECORDS, _uuid
from app.storage.s3.dataset_v2_documents import (
    LAYOUT, MAX_METADATA, MAX_PAYLOAD, canonical, head_check, make_locator,
)

CHUNK = 1024 * 1024
PENDING = (
    "system/catalog/transactions/",
    "system/assets/transactions/",
    "system/annotations/transactions/",
    "system/datasets/transactions/",
    "system/datasets/transactions-v2/",
    "system/jobs/transactions/",
)


class ReadOnlyClient:
    """Fail closed on any method other than the read operations used below."""
    def __init__(self, client):
        self._client = client

    def get_object(self, **kwargs):
        return self._client.get_object(**kwargs)

    def list_objects_v2(self, **kwargs):
        return self._client.list_objects_v2(**kwargs)

    def head_bucket(self, **kwargs):
        return self._client.head_bucket(**kwargs)

    def __getattr__(self, name):
        raise RuntimeError("Upgrade preflight attempted a non-read S3 operation")


def _clean_source(backend, generation=None, active=None):
    if any(exists(backend, prefix) for prefix in PENDING):
        raise ValueError("Pending S3 intent; recover legacy storage separately before preflight")
    if generation is None:
        if select_layout(backend) is not None or marker(backend) is not None:
            raise ValueError("Dataset v2 already activated or migration rolled back; legacy upgrade preflight refused")
    else:
        if marker(backend) != active:
            raise ValueError("Dataset layout changed during maintenance")
        allowed = backend.prefix + "/datasets-v2/" + generation + "/"
        if any(not key.startswith(allowed) for key in _entries(backend, "datasets-v2/")):
            raise ValueError("Foreign staged generation")


def _source_keys(backend, generation=None):
    keys = _entries(backend)
    if generation is None:
        return keys
    base = backend.prefix + "/"
    excluded = {base + UPGRADE, base + UPGRADE_READY, base + MARKER}
    staged = base + "datasets-v2/" + generation + "/"
    return [key for key in keys if key not in excluded and not key.startswith(staged)]


def _entries(backend, suffix=""):
    prefix = backend.prefix + "/" + suffix
    result, token = set(), None
    while True:
        kwargs = {"Bucket": backend.bucket, "Prefix": prefix}
        if token is not None:
            kwargs["ContinuationToken"] = token
        page = backend.client.list_objects_v2(**kwargs)
        for item in page.get("Contents", []):
            key = item["Key"]
            if not key.startswith(prefix) or key in result:
                raise ValueError("Invalid or duplicate source inventory key")
            result.add(key)
        if not page.get("IsTruncated"):
            return sorted(result)
        new = page["NextContinuationToken"]
        if not new or new == token:
            raise ValueError("Invalid source inventory continuation")
        token = new


def _raw_legacy(backend, key):
    body = backend.client.get_object(Bucket=backend.bucket, Key=key)["Body"]
    try:
        raw = body.read(MAX_DOCUMENT + 1)
    finally:
        body.close()
    if len(raw) > MAX_DOCUMENT:
        raise ValueError("Oversized legacy aggregate")
    def pairs(values):
        result = {}
        for name, value in values:
            if name in result:
                raise ValueError("Duplicate legacy JSON field")
            result[name] = value
        return result
    def reject_constant(value):
        raise ValueError("Nonfinite legacy JSON value")
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
    if not isinstance(row, dict):
        raise ValueError("Invalid legacy aggregate")
    return raw, row


def split_legacy_row(row):
    """Deterministic conversion without generating IDs, timestamps or audit."""
    versions = row["versions"]
    latest = versions[-1] if versions else None
    head = {k: v for k, v in row.items() if k != "versions"}
    head.update(schema_version=LAYOUT, version_count=len(versions),
                latest_version_id=latest["id"] if latest else None,
                draft_version_id=latest["id"] if latest and latest["state"] == "draft" else None)
    head_check(head)
    yield f"heads/{head['id']}.json", canonical(head, MAX_METADATA)
    for version in versions:
        loc = make_locator(version)
        yield (f"version-heads/{head['id']}/{loc['version_no']:010d}.json",
               canonical(loc, MAX_METADATA))
        yield (f"versions/{loc['id']}/{loc['payload_sha256']}.json",
               canonical(version, MAX_PAYLOAD))


def _feed(digest, name, size, content_sha):
    # Length-framed canonical entry; no ambiguous concatenation.
    entry = json.dumps([name, size, content_sha], ensure_ascii=True,
                       separators=(",", ":")).encode("ascii")
    digest.update(len(entry).to_bytes(8, "big"))
    digest.update(entry)


def _hash_object(backend, key):
    response = backend.client.get_object(Bucket=backend.bucket, Key=key)
    body = response["Body"]
    digest, size = sha256(), 0
    try:
        while True:
            block = body.read(CHUNK)
            if not block:
                break
            size += len(block)
            digest.update(block)
    finally:
        body.close()
    if "ContentLength" in response and size != response["ContentLength"]:
        raise ValueError("Source object length changed during inventory")
    return size, digest.hexdigest()


def plan_legacy_upgrade(backend):
    return _plan_legacy_upgrade(backend)


def _plan_legacy_upgrade(backend, generation=None, *, active=None, verify_candidate=False):
    """Read-only source plan. Caller attests offline/exclusive maintenance."""
    backend.check_ready()
    source = SimpleNamespace(client=ReadOnlyClient(backend.client),
                             bucket=backend.bucket, prefix=backend.prefix)
    _clean_source(source, generation, active)
    initial_keys = _source_keys(source, generation)
    catalog = S3CatalogRepository(source)
    catalog.initialize()
    assets = S3AssetRepository(source, catalog)
    assets.initialize()
    annotations = S3AnnotationRepository(source, catalog, assets)
    annotations.initialize()
    assets.bind_annotation_index(annotations)
    legacy = S3DatasetRepository(source, catalog, annotations)

    expected = {}
    for asset in assets._assets.values():
        facts, preview = asset["facts"], asset["preview"]
        expected[assets._original_key(facts["sha256"])] = (facts["byte_size"], facts["sha256"])
        expected[assets._preview_key(asset["id"])] = (preview["byte_size"], preview["sha256"])

    # Only one bounded v1 aggregate is parsed at a time. Compact UUID/name
    # sets and per-document hash metadata remain, not entire version payloads.
    names, version_ids, candidate = set(), set(), {}
    counts = dict(datasets=0, versions=0, published=0, drafts=0, items=0,
                  archived_datasets=0, assets=len(assets._assets))
    source_dataset_bytes = 0
    for key in _entries(source, RECORDS):
        raw, row = _raw_legacy(source, key)
        did = _uuid(row["id"])
        if key != legacy._record_key(did):
            raise ValueError("Legacy dataset key/identity mismatch")
        legacy._validate_row(row, did)
        name = (row["project_id"], normalize_search(row["name"]))
        if name in names:
            raise ValueError("Duplicate legacy dataset name")
        names.add(name)
        counts["datasets"] += 1
        counts["archived_datasets"] += int(row["deleted_at"] is not None)
        for version in row["versions"]:
            vid = _uuid(version["id"])
            if vid in version_ids:
                raise ValueError("Duplicate legacy version UUID")
            version_ids.add(vid)
            counts["versions"] += 1
            counts["published" if version["state"] == "published" else "drafts"] += 1
            counts["items"] += len(version.get("items", []))
        expected[key] = (len(raw), sha256(raw).hexdigest())
        source_dataset_bytes += len(raw)
        for name, data in split_legacy_row(row):
            if name in candidate:
                raise ValueError("Duplicate candidate document")
            candidate[name] = (len(data), sha256(data).hexdigest())

    if verify_candidate:
        from app.storage.s3.dataset_v2_repository import S3DatasetV2Repository
        repo = S3DatasetV2Repository(source, catalog, annotations, generation=generation)
        repo._scan()

    digest = sha256(b"idm-v1-source-inventory-v1")
    total = 0
    checked = set()
    for key in initial_keys:
        size, checksum = _hash_object(source, key)
        if key in expected:
            if expected[key] != (size, checksum):
                raise ValueError("Source referenced object length/hash mismatch")
            checked.add(key)
        total += size
        _feed(digest, key[len(source.prefix) + 1:], size, checksum)
    if checked != set(expected):
        raise ValueError("Missing source referenced object")
    if _source_keys(source, generation) != initial_keys:
        raise ValueError("Source inventory changed during preflight")
    _clean_source(source, generation, active)
    staged = sha256(b"idm-v2-candidate-inventory-v1")
    for name, (size, checksum) in sorted(candidate.items()):
        _feed(staged, name, size, checksum)
    return {
        "mode": "read-only-preflight", "source_layout": 1, "target_layout": 2,
        "counts": counts, "source_objects": len(initial_keys),
        "source_raw_bytes": total, "source_dataset_bytes": source_dataset_bytes,
        "source_sha256": digest.hexdigest(), "candidate_objects": len(candidate),
        "candidate_raw_bytes": sum(size for size, _ in candidate.values()),
        "candidate_sha256": staged.hexdigest(),
        "backup_created": False, "activated": False,
    }
