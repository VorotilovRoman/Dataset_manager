"""Immutable revision documents, shared writer lock and durable S3 intents."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.domain.annotations import (
    AnnotationError, AnnotationRevision, AnnotationSet, AppendResult, AppendRevision,
    ClassSnapshot, CreateAnnotationSet, Geometry, ImageLabel, ObjectAnnotation,
    RevisionSummary, annotation_state, revision_conflict, validate_revision,
)
from app.domain.catalog import ClassRecord
from app.storage.contracts.repositories import CatalogPage

VERSION = 1
MAX_DOCUMENT = 32 * 1024 * 1024


def _now():
    return datetime.now(timezone.utc)


def _uuid(value):
    parsed = UUID(value)
    if str(parsed) != value:
        raise ValueError("Noncanonical UUID")
    return parsed


def _maybe(value):
    return None if value is None else _uuid(value)


def _date(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Missing timestamp timezone")
    return parsed.astimezone(timezone.utc)


def _json_default(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError("Unsupported annotation document value")


def _encode(value):
    return json.dumps(value, default=_json_default, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":")).encode("utf-8")


def _doc(value):
    return json.loads(_encode(value))


def _digest(value):
    return hashlib.sha256(_encode(value)).hexdigest()


def _not_found(kind):
    return AnnotationError(404, f"ANNOTATION_{kind}_NOT_FOUND", f"Annotation {kind.lower()} not found")


def _unlinked():
    return AnnotationError(409, "ASSET_NOT_LINKED", "Asset is not linked to the project")


def _unavailable():
    return AnnotationError(503, "ANNOTATION_STORAGE_UNAVAILABLE", "Annotation storage unavailable")


class S3AnnotationRepository:
    def __init__(self, backend, catalog, assets):
        self.client, self.bucket, self.prefix = backend.client, backend.bucket, backend.prefix
        self.catalog, self.assets = catalog, assets
        self._lock = catalog.writer_lock
        self._dirty = True
        self._sets = {}
        self._revisions = {}  # revision UUID -> (summary, canonical digest, class IDs)
        self._stats_counts = {}  # historical revision UUID -> label/bbox count maps
        self._by_set = {}
        self._names = {}
        self._pairs = {}
        self._operations = {}

    def _key(self, suffix):
        return f"{self.prefix}/{suffix}"

    def _set_key(self, sid):
        return self._key(f"records/annotation_sets/{sid}.json")

    def _revision_key(self, rid):
        return self._key(f"records/annotation_revisions/{rid}.json")

    def _keys(self, suffix):
        prefix = self._key(suffix)
        token = None
        result = []
        while True:
            args = {"Bucket": self.bucket, "Prefix": prefix}
            if token:
                args["ContinuationToken"] = token
            page = self.client.list_objects_v2(**args)
            result.extend(item["Key"] for item in page.get("Contents", []))
            if not page.get("IsTruncated"):
                return sorted(result)
            token = page["NextContinuationToken"]

    def _read(self, key, optional=False):
        from botocore.exceptions import ClientError
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if optional and str(exc.response.get("Error", {}).get("Code", "")) in {
                "404", "NoSuchKey", "NotFound"
            }:
                return None
            raise
        body = response["Body"]
        try:
            raw = body.read(MAX_DOCUMENT + 1)
        finally:
            body.close()
        if len(raw) > MAX_DOCUMENT:
            raise ValueError("Oversized annotation document")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("Invalid annotation document")
        return value

    def _put(self, key, value):
        raw = _encode(value)
        if len(raw) > MAX_DOCUMENT:
            raise ValueError("Oversized annotation document")
        self.client.put_object(Bucket=self.bucket, Key=key, Body=raw, ContentType="application/json")

    def _immutable_put(self, key, value):
        previous = self._read(key, optional=True)
        if previous is None:
            self._put(key, value)
        elif previous != value:
            raise ValueError("Immutable annotation document differs")

    def check_ready(self):
        with self._lock:
            if self._dirty:
                raise AnnotationError(503, "ANNOTATION_RECOVERY_REQUIRED", "Annotation recovery required")
            self.assets.check_ready()

    def _validate_set(self, row, sid):
        if set(row) != {"schema_version", "id", "project_id", "asset_id", "name", "task_kind",
                        "latest_revision_id", "created_at", "updated_at"}:
            raise ValueError("Invalid annotation set fields")
        if row["schema_version"] != VERSION or _uuid(row["id"]) != sid:
            raise ValueError("Invalid annotation set identity")
        pid, aid = _uuid(row["project_id"]), _uuid(row["asset_id"])
        command = CreateAnnotationSet(pid, aid, row["name"], row["task_kind"])
        if command.name != row["name"]:
            raise ValueError("Noncanonical annotation set name")
        if not self.catalog.has_project_record(pid) or self.assets.get_historical_asset(aid) is None:
            raise ValueError("Unknown annotation project or asset")
        _maybe(row["latest_revision_id"])
        if _date(row["updated_at"]) < _date(row["created_at"]):
            raise ValueError("Invalid annotation set timestamps")

    def _decode_revision(self, row, set_row):
        fields = {"schema_version", "id", "set_id", "revision_no", "parent_revision_id",
                  "created_at", "status", "image_label_count", "object_count", "operation_id",
                  "image_labels", "objects", "classes_snapshot"}
        if set(row) != fields or row["schema_version"] != VERSION or row["status"] != "saved":
            raise ValueError("Invalid revision fields")
        if row["set_id"] != set_row["id"] or type(row["revision_no"]) is not int or row["revision_no"] < 1:
            raise ValueError("Invalid revision identity")
        rid, sid = _uuid(row["id"]), _uuid(row["set_id"])
        parent, operation = _maybe(row["parent_revision_id"]), _maybe(row["operation_id"])
        labels = tuple(ImageLabel(_uuid(x["class_id"])) for x in row["image_labels"])
        objects = tuple(ObjectAnnotation(_uuid(x["id"]), _uuid(x["class_id"]),
                                         Geometry(**x["geometry"]), x["kind"]) for x in row["objects"])
        command = AppendRevision(parent, labels, objects, operation)
        snapshots = tuple(ClassSnapshot(**{**x, "id": _uuid(x["id"])}) for x in row["classes_snapshot"])
        pid, aid = _uuid(set_row["project_id"]), _uuid(set_row["asset_id"])
        historical = {s.id: ClassRecord(s.id, pid, s.code, s.name, s.color_hex, s.kind, True,
                                         s.class_revision) for s in snapshots}
        image = self.assets.get_historical_asset(aid)
        if image is None:
            raise ValueError("Missing annotation asset")
        expected = validate_revision(command, project_id=pid, task_kind=set_row["task_kind"],
                                     width=image.facts.width, height=image.facts.height, classes=historical)
        if expected != snapshots or row["image_label_count"] != len(labels) or row["object_count"] != len(objects):
            raise ValueError("Invalid historical snapshot or counts")
        value = AnnotationRevision(rid, sid, row["revision_no"], parent, _date(row["created_at"]),
                                   "saved", len(labels), len(objects), operation,
                                   command.image_labels, command.objects, snapshots)
        if _doc({**asdict(value), "schema_version": VERSION}) != row:
            raise ValueError("Noncanonical revision content")
        return value

    @staticmethod
    def _summary(rev):
        return RevisionSummary(rev.id, rev.set_id, rev.revision_no, rev.parent_revision_id,
                               rev.created_at, rev.status, rev.image_label_count, rev.object_count,
                               rev.operation_id)

    def _index_set(self, row):
        sid = _uuid(row["id"])
        pair = (_uuid(row["project_id"]), _uuid(row["asset_id"]))
        name = (*pair, row["name"])
        if self._names.get(name, sid) != sid:
            raise ValueError("Duplicate annotation set name")
        self._sets[sid] = row
        self._names[name] = sid
        self._pairs.setdefault(pair, set()).add(sid)

    def _index_revision(self, revision, row):
        if revision.id in self._revisions:
            raise ValueError("Duplicate annotation revision")
        self._revisions[revision.id] = (self._summary(revision), _digest(row),
                                        frozenset(s.id for s in revision.classes_snapshot))
        from app.domain.dataset_statistics import revision_counts
        self._stats_counts[revision.id] = revision_counts(revision)
        self._by_set.setdefault(revision.set_id, []).append(revision.id)
        if revision.operation_id is not None:
            key = (revision.set_id, revision.operation_id)
            if key in self._operations:
                raise ValueError("Duplicate annotation operation")
            self._operations[key] = revision.id

    def _validate_intent(self, key, intent):
        prefix = self._key("system/annotations/transactions/")
        if not key.startswith(prefix) or not key.endswith(".json"):
            raise ValueError("Invalid annotation intent key")
        _uuid(key[len(prefix):-5])
        if (set(intent) != {"schema_version", "kind", "before", "after", "revision", "audit"}
                or intent["schema_version"] != VERSION or intent["kind"] not in ("create", "append")):
            raise ValueError("Invalid annotation intent")
        before, after, revision = intent["before"], intent["after"], intent["revision"]
        sid = _uuid(after["id"])
        self._validate_set(after, sid)
        if intent["kind"] == "create":
            if before is not None or revision is not None or after["latest_revision_id"] is not None:
                raise ValueError("Invalid create intent")
            entity_type, entity_id = "annotation_set", after["id"]
        else:
            self._validate_set(before, sid)
            if any(before[k] != after[k] for k in before if k not in ("latest_revision_id", "updated_at")):
                raise ValueError("Annotation intent changes immutable set")
            rev = self._decode_revision(revision, after)
            if after["latest_revision_id"] != str(rev.id) or rev.parent_revision_id != _maybe(before["latest_revision_id"]):
                raise ValueError("Invalid annotation intent pointer")
            if rev.parent_revision_id is None:
                number = 1
            else:
                parent = self._decode_revision(self._read(self._revision_key(rev.parent_revision_id)), before)
                if parent.id != rev.parent_revision_id:
                    raise ValueError("Invalid parent revision identity")
                number = parent.revision_no + 1
            if rev.revision_no != number:
                raise ValueError("Invalid annotation intent sequence")
            entity_type, entity_id = "annotation_revision", str(rev.id)
        audit = intent["audit"]
        _uuid(audit["id"])
        _date(audit["created_at"])
        if (set(audit) != {"schema_version", "id", "entity_type", "entity_id", "action", "created_at"}
                or audit["schema_version"] != VERSION or audit["entity_type"] != entity_type
                or audit["entity_id"] != entity_id or audit["action"] != intent["kind"]):
            raise ValueError("Invalid annotation audit")
        return sid

    def _apply(self, key, intent):
        sid = self._validate_intent(key, intent)
        before, after, revision = intent["before"], intent["after"], intent["revision"]
        actual = self._read(self._set_key(sid), optional=True)
        if actual not in (before, after):
            raise ValueError("Annotation set changed outside journal")
        if revision is not None:
            self._immutable_put(self._revision_key(revision["id"]), revision)
        if actual != after:
            self._put(self._set_key(sid), after)
        audit = intent["audit"]
        self._immutable_put(self._key(f"records/audit/{audit['id']}.json"), audit)
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def initialize(self):
        with self._lock:
            self._dirty = True
            try:
                pending = self._keys("system/annotations/transactions/")
                if len(pending) > 1:
                    raise ValueError("Multiple pending annotation writes")
                if pending:
                    self._apply(pending[0], self._read(pending[0]))
                self._sets.clear()
                self._revisions.clear()
                self._stats_counts.clear()
                self._by_set.clear()
                self._names.clear()
                self._pairs.clear()
                self._operations.clear()
                for key in self._keys("records/annotation_sets/"):
                    sid = _uuid(key[len(self._key("records/annotation_sets/")):-5])
                    if key != self._set_key(sid):
                        raise ValueError("Invalid annotation set key")
                    row = self._read(key)
                    self._validate_set(row, sid)
                    self._index_set(row)
                for key in self._keys("records/annotation_revisions/"):
                    rid = _uuid(key[len(self._key("records/annotation_revisions/")):-5])
                    if key != self._revision_key(rid):
                        raise ValueError("Invalid revision key")
                    row = self._read(key)
                    rev = self._decode_revision(row, self._sets[_uuid(row["set_id"])])
                    if rev.id != rid:
                        raise ValueError("Revision key/identity mismatch")
                    self._index_revision(rev, row)
                for sid, row in self._sets.items():
                    ids = self._by_set.get(sid, [])
                    ids.sort(key=lambda rid: self._revisions[rid][0].revision_no)
                    parent = None
                    for number, rid in enumerate(ids, 1):
                        summary = self._revisions[rid][0]
                        if summary.revision_no != number or summary.parent_revision_id != parent:
                            raise ValueError("Broken annotation revision chain")
                        parent = rid
                    if parent != _maybe(row["latest_revision_id"]):
                        raise ValueError("Annotation history/latest pointer mismatch")
                self._dirty = False
            except Exception:
                self.catalog.require_recovery()
                raise

    def _commit(self, before, after, revision):
        action = "append" if revision else "create"
        audit = {"schema_version": VERSION, "id": str(uuid4()), "action": action,
                 "entity_type": "annotation_revision" if revision else "annotation_set",
                 "entity_id": revision["id"] if revision else after["id"], "created_at": _now().isoformat()}
        key = self._key(f"system/annotations/transactions/{uuid4()}.json")
        intent = {"schema_version": VERSION, "kind": action, "before": before, "after": after,
                  "revision": revision, "audit": audit}
        # Validation before durable write, and deterministic replay after.
        try:
            self._validate_intent(key, intent)
        except Exception as exc:
            raise _unavailable() from exc
        try:
            self._put(key, intent)
            self._apply(key, intent)
            if revision:
                self._index_revision(self._decode_revision(revision, after), revision)
            self._index_set(after)
        except Exception as exc:
            self._dirty = True
            self.catalog.require_recovery()
            raise AnnotationError(503, "ANNOTATION_WRITE_UNCERTAIN",
                                  "Annotation write uncertain; restart/recover before retry") from exc

    def _pair(self, pid, aid):
        if self.catalog.get_project(pid) is None:
            raise AnnotationError(404, "PROJECT_NOT_FOUND", "Project not found")
        image = self.assets.get_asset(aid)
        if image is None:
            raise AnnotationError(404, "ASSET_NOT_FOUND", "Asset not found")
        return image, self.assets.has_membership(pid, aid)

    def _accessible(self, sid):
        row = self._sets.get(sid)
        if row is None or self.catalog.get_project(_uuid(row["project_id"])) is None or self.assets.get_asset(_uuid(row["asset_id"])) is None:
            raise _not_found("SET")
        return row

    def _set(self, row):
        sid, pid, aid = _uuid(row["id"]), _uuid(row["project_id"]), _uuid(row["asset_id"])
        rid = _maybe(row["latest_revision_id"])
        latest = self._revisions[rid][0] if rid else None
        return AnnotationSet(sid, pid, aid, row["name"], row["task_kind"], rid,
                             latest.revision_no if latest else None, _date(row["created_at"]),
                             _date(row["updated_at"]), annotation_state(
                                 latest.revision_no if latest else None,
                                 latest.image_label_count if latest else 0,
                                 latest.object_count if latest else 0),
                             self.assets.has_membership(pid, aid))

    def list_sets(self, project_id, asset_id, limit, offset):
        with self._lock:
            self.check_ready()
            _, linked = self._pair(project_id, asset_id)
            ids = self._pairs.get((project_id, asset_id), set())
            if not linked and not ids:
                raise AnnotationError(404, "ASSET_NOT_FOUND", "Asset has no membership or annotation history")
            rows = sorted((self._sets[sid] for sid in ids), key=lambda row: row["id"])
            rows.sort(key=lambda row: row["created_at"], reverse=True)
            return CatalogPage([self._set(row) for row in rows[offset:offset + limit]], len(rows), limit, offset)

    def get_set(self, set_id):
        with self._lock:
            self.check_ready()
            return self._set(self._accessible(set_id))

    def create_set(self, command):
        with self._lock:
            self.check_ready()
            _, linked = self._pair(command.project_id, command.asset_id)
            if not linked:
                raise _unlinked()
            if (command.project_id, command.asset_id, command.name) in self._names:
                raise AnnotationError(409, "ANNOTATION_SET_NAME_CONFLICT", "Annotation set name already exists")
            now = _now().isoformat()
            row = {"schema_version": VERSION, "id": str(uuid4()), "project_id": str(command.project_id),
                   "asset_id": str(command.asset_id), "name": command.name, "task_kind": command.task_kind,
                   "latest_revision_id": None, "created_at": now, "updated_at": now}
            self._commit(None, row, None)
            return self._set(row)

    def list_revisions(self, set_id, limit, offset):
        with self._lock:
            self.check_ready()
            self._accessible(set_id)
            ids = self._by_set.get(set_id, [])
            page = list(reversed(ids))[offset:offset + limit]
            return CatalogPage([self._revisions[rid][0] for rid in page], len(ids), limit, offset)

    def get_revision(self, revision_id):
        with self._lock:
            self.check_ready()
            record = self._revisions.get(revision_id)
            if record is None:
                raise _not_found("REVISION")
            try:
                row = self._accessible(record[0].set_id)
            except AnnotationError as exc:
                raise _not_found("REVISION") from exc
            try:
                doc = self._read(self._revision_key(revision_id))
                if _digest(doc) != record[1]:
                    raise ValueError("Revision changed after index construction")
                return self._decode_revision(doc, row)
            except Exception as exc:
                raise _unavailable() from exc

    def append_revision(self, set_id, command):
        with self._lock:
            self.check_ready()
            before = self._accessible(set_id)
            pid, aid = _uuid(before["project_id"]), _uuid(before["asset_id"])
            image, linked = self._pair(pid, aid)
            existing = self._operations.get((set_id, command.operation_id))
            if existing:
                rev = self.get_revision(existing)
                if (rev.parent_revision_id != command.base_revision_id
                        or rev.image_labels != command.image_labels or rev.objects != command.objects):
                    raise AnnotationError(409, "OPERATION_ID_CONFLICT", "Operation ID already used for another payload")
                return AppendResult(rev, False)
            if not linked:
                raise _unlinked()
            latest = _maybe(before["latest_revision_id"])
            number = self._revisions[latest][0].revision_no if latest else None
            if latest != command.base_revision_id:
                raise revision_conflict(latest, number)
            classes = {cid: cls for cid in command.class_ids if (cls := self.catalog.get_class(cid)) is not None}
            snapshot = validate_revision(command, project_id=pid, task_kind=before["task_kind"],
                                         width=image.facts.width, height=image.facts.height, classes=classes)
            rev = AnnotationRevision(uuid4(), set_id, (number or 0) + 1, latest, _now(), "saved",
                                     len(command.image_labels), len(command.objects), command.operation_id,
                                     command.image_labels, command.objects, snapshot)
            after = {**before, "latest_revision_id": str(rev.id), "updated_at": rev.created_at.isoformat()}
            self._commit(before, after, _doc({**asdict(rev), "schema_version": VERSION}))
            return AppendResult(rev, True)

    def current_summary(self, project_id, asset_id):
        """RAM-only aggregate for current project-scoped gallery filtering."""
        with self._lock:
            self.check_ready()
            ids = self._pairs.get((project_id, asset_id), set())
            current = [self._revisions[_uuid(self._sets[sid]["latest_revision_id"])]
                       for sid in ids if self._sets[sid]["latest_revision_id"] is not None]
            classes = frozenset(cid for _, _, values in current for cid in values)
            state = "annotated" if classes else "empty" if current else "unstarted"
            return state, len(ids), len(current), classes


    def revision_scope(self, revision_id):
        """Historical identity from the validated RAM index, even after unlink/archive."""
        with self._lock:
            self.check_ready()
            entry = self._revisions.get(revision_id)
            if entry is None:
                return None
            row = self._sets[entry[0].set_id]
            return _uuid(row["project_id"]), _uuid(row["asset_id"])


    def historical_counts(self, revision_id):
        """Validated RAM index, including archived projects and detached assets.

        No S3 GET; immutable revision documents were validated during indexing.
        Callers must not mutate the returned maps.
        """
        with self._lock:
            self.check_ready()
            value = self._stats_counts.get(revision_id)
            return (dict(value[0]), dict(value[1])) if value is not None else None
