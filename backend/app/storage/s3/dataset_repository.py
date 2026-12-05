"""Autonomous S3 dataset catalog, shared lock, durable before/after intent.

Stage 5-C stores one bounded aggregate per dataset with version headers.
A single writer process is required; RAM is rebuilt from S3 on startup.
"""
from datetime import datetime, timezone
import json
from uuid import UUID, uuid4

from botocore.exceptions import ClientError

from app.domain.catalog import normalize_search
from app.domain.dataset_statistics import dataset_statistics, unavailable
from app.domain.dataset_validation import validate_dataset, require_valid_publication
from app.domain.datasets import (
    DatasetError, DatasetRecord, DatasetVersionRecord, dataset_conflict,
    dataset_values, require_revision, DraftItem, bounded_items,
    invalid_item_reference, check_draft_revision, assign_split, split_provenance, read_split_provenance,
    validate_publish_command, publication_retry, publication_metadata, check_publication,
)
from app.storage.contracts.repositories import CatalogPage

VERSION = 1
MAX_DOCUMENT = 32 * 1024 * 1024
RECORDS = "records/datasets/"
JOURNAL = "system/datasets/transactions/"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _uuid(value):
    result = UUID(value)
    if str(result) != value:
        raise ValueError("Noncanonical dataset UUID")
    return result


def _date(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("Dataset timestamp lacks timezone")
    return result.astimezone(timezone.utc)


def _missing(entity):
    return DatasetError(404, "NOT_FOUND", f"{entity} not found")


def _dataset(row):
    return DatasetRecord(_uuid(row["id"]), _uuid(row["project_id"]), row["name"],
                         row["description"], row["revision"], _date(row["created_at"]),
                         _date(row["updated_at"]), _date(row["deleted_at"]) if row["deleted_at"] else None)


def _version(row):
    return DatasetVersionRecord(_uuid(row["id"]), _uuid(row["dataset_id"]), row["version_no"],
                                row["state"], row["revision"], _date(row["created_at"]),
                                _date(row["published_at"]) if row["published_at"] else None, row.get("split_provenance"), row.get("classes_snapshot", []), row.get("publication"))


class S3DatasetRepository:
    def __init__(self, backend, catalog, annotations):
        self.client, self.bucket, self.prefix = backend.client, backend.bucket, backend.prefix
        self.catalog, self.annotations = catalog, annotations
        self._lock = catalog.writer_lock
        self._dirty = True
        self._rows = {}
        self._versions = {}

    def _key(self, suffix):
        return f"{self.prefix}/{suffix}"

    def _record_key(self, did):
        return self._key(f"{RECORDS}{did}.json")

    def _keys(self, suffix):
        token, result = None, []
        while True:
            args = {"Bucket": self.bucket, "Prefix": self._key(suffix)}
            if token:
                args["ContinuationToken"] = token
            page = self.client.list_objects_v2(**args)
            result.extend(item["Key"] for item in page.get("Contents", []))
            if not page.get("IsTruncated"):
                return sorted(result)
            token = page["NextContinuationToken"]

    def _read(self, key, optional=False):
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if optional and str(exc.response.get("Error", {}).get("Code")) in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise
        body = response["Body"]
        try:
            raw = body.read(MAX_DOCUMENT + 1)
        finally:
            body.close()
        if len(raw) > MAX_DOCUMENT:
            raise ValueError("Oversized dataset document")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("Invalid dataset document")
        return value

    def _put(self, key, value):
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                         separators=(",", ":")).encode("utf-8")
        if len(raw) > MAX_DOCUMENT:
            raise ValueError("Oversized dataset document")
        self.client.put_object(Bucket=self.bucket, Key=key, Body=raw, ContentType="application/json")

    def check_ready(self):
        with self._lock:
            if self._dirty:
                raise DatasetError(503, "DATASET_RECOVERY_REQUIRED", "Dataset recovery required")
            try:
                self.annotations.check_ready()
            except Exception as exc:
                raise DatasetError(503, "DATASET_STORAGE_UNAVAILABLE", "Dataset dependencies unavailable") from exc

    def _validate_row(self, row, did):
        if set(row) != {"schema_version", "id", "project_id", "name", "description", "revision",
                        "created_at", "updated_at", "deleted_at", "versions"}:
            raise ValueError("Invalid dataset fields")
        if type(row["schema_version"]) is not int or row["schema_version"] != VERSION or _uuid(row["id"]) != did:
            raise ValueError("Invalid dataset identity")
        record = _dataset(row)
        require_revision(record.revision)
        if dataset_values({"name": row["name"], "description": row["description"]}, create=True)["name"] != row["name"]:
            raise ValueError("Noncanonical dataset name")
        if not self.catalog.has_project_record(record.project_id):
            raise ValueError("Dataset references unknown project")
        if record.updated_at < record.created_at or (
            record.deleted_at is not None and not record.created_at <= record.deleted_at <= record.updated_at
        ):
            raise ValueError("Invalid dataset timestamps")
        if not isinstance(row["versions"], list):
            raise ValueError("Invalid dataset versions")
        drafts = 0
        for number, version in enumerate(row["versions"], 1):
            self._validate_version_row(record, version, number, len(row["versions"]))
            drafts += version["state"] == "draft"
        if drafts > 1:
            raise ValueError("Multiple active dataset drafts")

    def _validate_version_row(self, record, version, number, total):
        did = record.id
        fields = {"id", "dataset_id", "version_no", "state", "revision", "created_at", "published_at"}
        if not fields <= set(version) <= fields | {"items", "split_provenance", "classes_snapshot", "publication"}:
            raise ValueError("Invalid version fields")
        item = _version(version)
        require_revision(item.revision)
        if (item.dataset_id != did or type(item.version_no) is not int or item.version_no != number
                or item.created_at < record.created_at or item.created_at > record.updated_at):
            raise ValueError("Invalid dataset version identity or sequence")
        if item.state == "draft":
            if item.published_at is not None or item.publication is not None or item.classes_snapshot or number != total:
                raise ValueError("Invalid draft state")
        elif item.state == "published":
            if item.published_at is None or not item.created_at <= item.published_at <= record.updated_at or item.revision < 2:
                raise ValueError("Invalid published version state")
            check_publication(self._decode_items(version), item.split_provenance,
                              item.classes_snapshot, item.publication)
        else:
            raise ValueError("Unsupported dataset version state")
        if "items" in version:
            items = self._decode_items(version)
            self._validate_references(record.project_id, items, membership=False)
        if version.get("split_provenance") is not None:
            items = self._decode_items(version)
            if assign_split(items, read_split_provenance(version["split_provenance"])) != items:
                raise ValueError("Split provenance does not match dataset items")

    def _validate_index(self, rows):
        names, versions = set(), {}
        for did, row in rows.items():
            self._validate_row(row, did)
            name = (row["project_id"], normalize_search(row["name"]))
            if name in names:
                raise ValueError("Duplicate dataset name")
            names.add(name)
            for version in row["versions"]:
                vid = _uuid(version["id"])
                if vid in versions:
                    raise ValueError("Duplicate dataset version UUID")
                versions[vid] = version
        return versions

    def _intent(self, key, intent):
        if not key.startswith(self._key(JOURNAL)) or not key.endswith(".json"):
            raise ValueError("Invalid dataset intent key")
        _uuid(key[len(self._key(JOURNAL)):-5])
        if set(intent) != {"schema_version", "action", "before", "after", "audit"} or intent["schema_version"] != VERSION:
            raise ValueError("Invalid dataset intent")
        before, after, action, audit = (intent[k] for k in ("before", "after", "action", "audit"))
        did = _uuid(after["id"])
        self._validate_row(after, did)
        entity_type, entity_id = "dataset", str(did)
        if action == "create":
            if before is not None or after["revision"] != 1 or after["versions"] or after["deleted_at"] is not None:
                raise ValueError("Invalid dataset create intent")
        else:
            self._validate_row(before, did)
            if (before["deleted_at"] is not None or after["revision"] != before["revision"] + 1
                    or _date(after["updated_at"]) < _date(before["updated_at"])):
                raise ValueError("Invalid dataset transition")
            mutable = {"revision", "updated_at"}
            if action == "update":
                mutable |= {"name", "description"}
            elif action == "archive":
                mutable.add("deleted_at")
                if after["deleted_at"] is None:
                    raise ValueError("Invalid archive intent")
            elif action in {"items", "split"}:
                mutable.add("versions")
                if (not before["versions"] or len(before["versions"]) != len(after["versions"])
                        or before["versions"][:-1] != after["versions"][:-1]):
                    raise ValueError("Invalid item replacement intent")
                old, new = before["versions"][-1], after["versions"][-1]
                if old["state"] != "draft" or new["state"] != "draft":
                    raise ValueError("Published version cannot be edited")
                if (new["revision"] != old["revision"] + 1 or "items" not in new
                        or any(old[k] != new.get(k) for k in old if k not in {"items", "revision", "split_provenance"})):
                    raise ValueError("Invalid draft item transition")
                if action == "items" and new.get("split_provenance") is not None:
                    raise ValueError("Manual edit must clear split provenance")
                if action == "split":
                    spec = read_split_provenance(new.get("split_provenance"))
                    if assign_split(self._decode_items(old), spec) != self._decode_items(new):
                        raise ValueError("Split changed membership or pinned revisions")
                self._validate_references(_uuid(after["project_id"]), self._decode_items(new), membership=True)
                entity_type, entity_id = "dataset_version", new["id"]
            elif action == "publish":
                mutable.add("versions")
                if (not before["versions"] or len(before["versions"]) != len(after["versions"])
                        or before["versions"][:-1] != after["versions"][:-1]):
                    raise ValueError("Invalid publish intent")
                old, new = before["versions"][-1], after["versions"][-1]
                if (old["state"] != "draft" or new["state"] != "published"
                        or new["revision"] != old["revision"] + 1
                        or any(old.get(k) != new.get(k) for k in
                               {"id", "dataset_id", "version_no", "created_at", "items", "split_provenance"})):
                    raise ValueError("Invalid publication transition")
                report = self._validation_report(before, old, _uuid(before["project_id"]),
                                                  new["publication"]["allow_unannotated"])
                if not report["valid"] or report["classes_snapshot"] != new["classes_snapshot"]:
                    raise ValueError("Publication snapshot differs from validated pins")
                entity_type, entity_id = "dataset_version", new["id"]
            elif action == "draft":
                mutable.add("versions")
                if len(after["versions"]) != len(before["versions"]) + 1 or after["versions"][:-1] != before["versions"]:
                    raise ValueError("Invalid draft intent")
                new = after["versions"][-1]
                previous = before["versions"][-1] if before["versions"] else {}
                if (new["state"] != "draft" or new["revision"] != 1
                        or (previous and previous["state"] != "published")
                        or new.get("items", []) != previous.get("items", [])
                        or new.get("split_provenance") != previous.get("split_provenance")):
                    raise ValueError("Invalid draft copy intent")
                entity_type, entity_id = "dataset_version", new["id"]
            else:
                raise ValueError("Unknown dataset action")
            if any(before[k] != after[k] for k in before if k not in mutable):
                raise ValueError("Intent changes immutable dataset fields")
        if set(audit) != {"schema_version", "id", "action", "entity_type", "entity_id", "created_at"}:
            raise ValueError("Invalid dataset audit fields")
        _uuid(audit["id"])
        _date(audit["created_at"])
        if (audit["schema_version"] != VERSION or audit["entity_id"] != entity_id
                or audit["entity_type"] != entity_type or audit["action"] != ("create" if action == "draft" else action)):
            raise ValueError("Invalid dataset audit")
        return did

    def _apply(self, key, intent, rows):
        did = self._intent(key, intent)
        before, after = intent["before"], intent["after"]
        actual = self._read(self._record_key(did), optional=True)
        if actual not in (before, after) or rows.get(did) != actual:
            raise ValueError("Dataset changed outside journal")
        prospective = {**rows, did: after}
        versions = self._validate_index(prospective)
        audit = intent["audit"]
        audit_key = self._key(f"records/audit/{audit['id']}.json")
        prior = self._read(audit_key, optional=True)
        if prior is not None and prior != audit:
            raise ValueError("Immutable dataset audit mismatch")
        if actual != after:
            self._put(self._record_key(did), after)
        if prior is None:
            self._put(audit_key, audit)
        self.client.delete_object(Bucket=self.bucket, Key=key)
        return prospective, versions

    def initialize(self):
        with self._lock:
            self._dirty = True
            try:
                pending = self._keys(JOURNAL)
                if len(pending) > 1:
                    raise ValueError("Multiple pending dataset intents")
                rows = {}
                for key in self._keys(RECORDS):
                    did = _uuid(key[len(self._key(RECORDS)):-5])
                    if key != self._record_key(did):
                        raise ValueError("Invalid dataset key")
                    rows[did] = self._read(key)
                versions = self._validate_index(rows)
                if pending:
                    rows, versions = self._apply(pending[0], self._read(pending[0]), rows)
                self._rows, self._versions = rows, versions
                self._dirty = False
            except Exception:
                self.catalog.require_recovery()
                raise

    def _commit(self, before, after, action):
        entity_type = "dataset_version" if action in {"draft", "items", "split", "publish"} else "dataset"
        entity_id = after["versions"][-1]["id"] if action in {"draft", "items", "split", "publish"} else after["id"]
        audit = {"schema_version": VERSION, "id": str(uuid4()), "entity_type": entity_type,
                 "entity_id": entity_id, "action": "create" if action == "draft" else action, "created_at": _now()}
        intent = {"schema_version": VERSION, "action": action, "before": before, "after": after, "audit": audit}
        key = self._key(f"{JOURNAL}{uuid4()}.json")
        # Bound the before/after journal before any write; oversize is not an uncertain commit.
        if len(json.dumps(intent, ensure_ascii=False, sort_keys=True, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")) > MAX_DOCUMENT:
            raise DatasetError(422, "DATASET_HISTORY_LIMIT", "Dataset history exceeds S3 journal limit")
        did = self._intent(key, intent)
        self._validate_index({**self._rows, did: after})
        try:
            self._put(key, intent)
            self._rows, self._versions = self._apply(key, intent, self._rows)
        except Exception as exc:
            self._dirty = True
            self.catalog.require_recovery()
            raise DatasetError(503, "DATASET_WRITE_UNCERTAIN",
                               "Dataset write uncertain; restart/recover before retry") from exc

    def _project(self, project_id):
        if self.catalog.get_project(project_id) is None:
            raise _missing("Project")

    def _row(self, did):
        if did not in self._rows:
            raise _missing("Dataset")
        return self._rows[did]

    def _active(self, did, expected):
        require_revision(expected)
        row = self._row(did)
        self._project(_uuid(row["project_id"]))
        if row["deleted_at"] is not None:
            raise dataset_conflict("Dataset is archived")
        if row["revision"] != expected:
            raise dataset_conflict("Dataset revision has changed")
        return row

    def _unique(self, project_id, name, exclude=None):
        if any(did != exclude and row["project_id"] == str(project_id)
               and normalize_search(row["name"]) == normalize_search(name)
               for did, row in self._rows.items()):
            raise dataset_conflict("Duplicate dataset name")

    def list_datasets(self, project_id, limit, offset, include_archived=False):
        with self._lock:
            self.check_ready()
            self._project(project_id)
            rows = [row for row in self._rows.values() if row["project_id"] == str(project_id)
                    and (include_archived or row["deleted_at"] is None)]
            rows.sort(key=lambda row: row["id"])
            rows.sort(key=lambda row: _date(row["created_at"]), reverse=True)
            return CatalogPage([_dataset(row) for row in rows[offset:offset + limit]], len(rows), limit, offset)

    def get_dataset(self, dataset_id):
        with self._lock:
            self.check_ready()
            return _dataset(self._row(dataset_id))

    def create_dataset(self, project_id, values):
        payload = dataset_values(values, create=True)
        with self._lock:
            self.check_ready()
            self._project(project_id)
            self._unique(project_id, payload["name"])
            now = _now()
            row = {"schema_version": VERSION, "id": str(uuid4()), "project_id": str(project_id),
                   "description": None, **payload, "revision": 1, "created_at": now,
                   "updated_at": now, "deleted_at": None, "versions": []}
            self._commit(None, row, "create")
            return _dataset(row)

    def patch_dataset(self, dataset_id, values, expected_revision):
        payload = dataset_values(values)
        with self._lock:
            self.check_ready()
            before = self._active(dataset_id, expected_revision)
            if "name" in payload:
                self._unique(_uuid(before["project_id"]), payload["name"], dataset_id)
            after = {**before, **payload, "revision": expected_revision + 1, "updated_at": _now()}
            self._commit(before, after, "update")
            return _dataset(after)

    def archive_dataset(self, dataset_id, expected_revision):
        with self._lock:
            self.check_ready()
            before = self._active(dataset_id, expected_revision)
            now = _now()
            after = {**before, "revision": expected_revision + 1, "updated_at": now, "deleted_at": now}
            self._commit(before, after, "archive")

    def list_versions(self, dataset_id, limit, offset):
        with self._lock:
            self.check_ready()
            rows = list(reversed(self._row(dataset_id)["versions"]))
            return CatalogPage([_version(row) for row in rows[offset:offset + limit]], len(rows), limit, offset)

    def get_version(self, version_id):
        with self._lock:
            self.check_ready()
            if version_id not in self._versions:
                raise _missing("Dataset version")
            return _version(self._versions[version_id])

    def create_draft(self, dataset_id, expected_revision):
        with self._lock:
            self.check_ready()
            before = self._active(dataset_id, expected_revision)
            previous = before["versions"][-1] if before["versions"] else {}
            if previous and previous["state"] == "draft":
                raise dataset_conflict("An active draft already exists")
            now = _now()
            version = {"id": str(uuid4()), "dataset_id": str(dataset_id),
                       "version_no": len(before["versions"]) + 1,
                       "state": "draft", "revision": 1, "created_at": now, "published_at": None,
                       "items": previous.get("items", []), "split_provenance": previous.get("split_provenance")}
            after = {**before, "revision": expected_revision + 1, "updated_at": now,
                     "versions": [*before["versions"], version]}
            self._commit(before, after, "draft")
            return _version(version)


    @staticmethod
    def _encode_items(items):
        return [{"asset_id": str(item.asset_id), "split": item.split,
                 "annotation_revision_id": str(item.annotation_revision_id) if item.annotation_revision_id else None}
                for item in items]

    def _decode_items(self, version):
        raw = version.get("items", [])
        if not isinstance(raw, list):
            raise ValueError("Invalid dataset item list")
        items = bounded_items(DraftItem(_uuid(row["asset_id"]),
                             _uuid(row["annotation_revision_id"]) if row["annotation_revision_id"] is not None else None,
                             row["split"]) for row in raw)
        if self._encode_items(items) != raw:
            raise ValueError("Noncanonical dataset item list")
        return items

    def _validate_references(self, project_id, items, *, membership):
        assets = self.annotations.assets
        for item in items:
            asset=assets.get_asset(item.asset_id) if membership else assets.get_historical_asset(item.asset_id)
            if asset is None or (
                membership and not assets.has_membership(project_id, item.asset_id)
            ):
                raise invalid_item_reference()
            if item.annotation_revision_id is not None and self.annotations.revision_scope(
                item.annotation_revision_id
            ) != (project_id, item.asset_id):
                raise invalid_item_reference()

    def list_items(self, version_id, limit, offset):
        with self._lock:
            self.check_ready()
            if version_id not in self._versions:
                raise _missing("Dataset version")
            version = self._versions[version_id]
            items = self._decode_items(version)
            return version["revision"], CatalogPage(list(items[offset:offset+limit]), len(items), limit, offset)

    def _edit_context(self, version_id, expected_revision):
        self.check_ready()
        if version_id not in self._versions:
            raise _missing("Dataset version")
        version = self._versions[version_id]
        before = self._row(_uuid(version["dataset_id"]))
        pid = _uuid(before["project_id"])
        self._project(pid)
        check_draft_revision(version["state"], before["deleted_at"] is not None,
                             version["revision"], expected_revision)
        return before, version, pid

    def _store_items(self, before, version, pid, items, provenance, action):
        self._validate_references(pid, items, membership=True)
        changed = {**version, "revision": version["revision"] + 1,
                   "items": self._encode_items(items), "split_provenance": provenance}
        after = {**before, "revision": before["revision"] + 1, "updated_at": _now(),
                 "versions": [changed if row["id"] == changed["id"] else row for row in before["versions"]]}
        self._commit(before, after, action)
        return _version(changed)

    def replace_items(self, version_id, expected_revision, items):
        items = bounded_items(items)
        with self._lock:
            before, version, pid = self._edit_context(version_id, expected_revision)
            return self._store_items(before, version, pid, items, None, "items")

    def auto_split(self, version_id, expected_revision, spec):
        with self._lock:
            before, version, pid = self._edit_context(version_id, expected_revision)
            items = assign_split(self._decode_items(version), spec)
            return self._store_items(before, version, pid, items, split_provenance(spec), "split")


    def _validation_report(self, before, version, pid, allow_unannotated):
        assets = self.annotations.assets

        def resolve(item):
            image = assets.get_asset(item.asset_id)
            if image is None or not assets.has_membership(pid, item.asset_id):
                return None
            dimensions = (image.facts.width, image.facts.height)
            if item.annotation_revision_id is None:
                return (*dimensions, None, None)
            if self.annotations.revision_scope(item.annotation_revision_id) != (pid, item.asset_id):
                return None
            pinned = self.annotations.get_revision(item.annotation_revision_id)
            task_kind = self.annotations.get_set(pinned.set_id).task_kind
            return (*dimensions, task_kind, pinned)

        return validate_dataset(version_id=_uuid(version["id"]), revision=version["revision"],
                                project_id=pid, items=self._decode_items(version),
                                provenance=version.get("split_provenance"),
                                allow_unannotated=allow_unannotated, resolve=resolve)

    def validate_version(self, version_id, expected_revision, allow_unannotated=False):
        with self._lock:
            before, version, pid = self._edit_context(version_id, expected_revision)
            return self._validation_report(before, version, pid, allow_unannotated)


    def publish(self, version_id, expected_revision, allow_unannotated, operation_id):
        validate_publish_command(expected_revision, allow_unannotated, operation_id)
        with self._lock:
            self.check_ready()
            version = self._versions.get(version_id)
            if version is None:
                raise _missing("Dataset version")
            if publication_retry(version["state"], version["revision"], version.get("publication"),
                                 expected_revision, allow_unannotated, operation_id):
                return _version(version)
            before, version, pid = self._edit_context(version_id, expected_revision)
            snapshot = require_valid_publication(self._validation_report(before, version, pid, allow_unannotated))
            now = _now()
            changed = {**version, "state": "published", "revision": version["revision"] + 1,
                       "published_at": now, "classes_snapshot": snapshot,
                       "publication": publication_metadata(self._decode_items(version),
                           version.get("split_provenance"), snapshot, allow_unannotated, operation_id)}
            after = {**before, "revision": before["revision"] + 1, "updated_at": now,
                     "versions": [*before["versions"][:-1], changed]}
            self._commit(before, after, "publish")
            return _version(changed)


    def statistics(self, version_id):
        with self._lock:
            self.check_ready()
            version = self._versions.get(version_id)
            if version is None:
                raise _missing("Dataset version")
            dataset = self._row(_uuid(version["dataset_id"]))
            pid = _uuid(dataset["project_id"])
            def resolve(item):
                asset = self.annotations.assets.get_asset(item.asset_id)
                if asset is None:
                    raise unavailable()
                if item.annotation_revision_id is None:
                    return asset.facts.byte_size, {}, {}
                if self.annotations.revision_scope(item.annotation_revision_id) != (pid, item.asset_id):
                    raise unavailable()
                counts = self.annotations.historical_counts(item.annotation_revision_id)
                if counts is None:
                    raise unavailable()
                return asset.facts.byte_size, *counts
            return dataset_statistics(_version(version), self._decode_items(version), resolve)
