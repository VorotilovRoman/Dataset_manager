"""Stage6-B.2 candidate S3 DatasetRepository.

Explicit generation selected by the authoritative layout marker or isolated tests.
Legacy aggregates are permitted only for verified migrated layout.
Reuse Stage5 domain validation and read/edit contracts; only storage and
head/locator mutation are specialized.
"""
from collections import OrderedDict
from uuid import uuid4

from app.domain.catalog import normalize_search
from app.domain.datasets import (
    DatasetError, dataset_conflict, dataset_values, assign_split,
    read_split_provenance, validate_publish_command, publication_retry,
    publication_metadata,
)
from app.domain.dataset_validation import require_valid_publication
from app.storage.contracts.repositories import CatalogPage
from app.storage.s3.dataset_repository import (
    S3DatasetRepository, VERSION, RECORDS, JOURNAL,
    _dataset, _version, _uuid, _date, _now, _missing,
)
from app.storage.s3.dataset_v2_documents import (
    DatasetV2Documents, LAYOUT, MAX_INTENT, MAX_METADATA, MAX_PAYLOAD,
    canonical, head_check, locator_check, make_locator,
)

CACHE_BYTES = 8 * 1024 * 1024


class PayloadIndex:
    """Mapping interface used by shared Stage5 methods; no resident history."""
    def __init__(self, repo):
        self.repo = repo

    def __contains__(self, vid):
        return vid in self.repo._locators

    def __getitem__(self, vid):
        return self.repo._payload(vid)

    def get(self, vid, default=None):
        return self[vid] if vid in self else default


class S3DatasetV2Repository(S3DatasetRepository):
    def __init__(self, backend, catalog, annotations, *, generation, preserved_legacy=False):
        super().__init__(backend, catalog, annotations)
        self._preserved_legacy = preserved_legacy
        self.documents = DatasetV2Documents(backend, generation, validate=self._transition)
        self._locators = {}
        self._by_dataset = {}
        self._versions = PayloadIndex(self)
        self._cache = OrderedDict()
        self._cache_bytes = 0

    def _fail(self):
        self._dirty = True
        self.catalog.require_recovery()

    def _remember(self, locator, payload):
        key = (locator["id"], locator["payload_sha256"])
        size = locator["payload_bytes"]
        if key in self._cache:
            self._cache.move_to_end(key)
            return
        if size > CACHE_BYTES:
            return
        while self._cache and self._cache_bytes + size > CACHE_BYTES:
            _, (_, removed) = self._cache.popitem(last=False)
            self._cache_bytes -= removed
        self._cache[key] = (payload, size)
        self._cache_bytes += size

    def _payload(self, vid):
        locator = self._locators[vid]
        key = (locator["id"], locator["payload_sha256"])
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key][0]
        try:
            payload = self.documents.read_payload(locator)
        except Exception as exc:
            self._fail()
            raise DatasetError(503, "DATASET_STORAGE_UNAVAILABLE", "Dataset payload unavailable") from exc
        self._remember(locator, payload)
        return payload

    def _check_head(self, head):
        head_check(head)
        # Reuse the legacy domain head validation without materializing history.
        common = {k: v for k, v in head.items()
                  if k not in ("version_count", "latest_version_id", "draft_version_id")}
        super()._validate_row({**common, "schema_version": VERSION, "versions": []}, _uuid(head["id"]))

    def _check_version(self, head, locator, payload):
        if make_locator(payload) != locator or locator["dataset_id"] != head["id"]:
            raise ValueError("Dataset v2 version identity mismatch")
        self._validate_version_row(_dataset(head), payload, locator["version_no"], head["version_count"])

    def _scan(self, pending=None):
        """Read compact graph, normalize an interrupted intent to the old view.

        Validate all reachable old payloads before recovery changes anything.
        The primitive independently checks actual touched keys/order.
        """
        docs = self.documents
        base = docs.base()
        heads, locators = {}, {}
        for key in self._keys(base + "/heads/"):
            row = docs._read(key, MAX_METADATA)
            self._check_head(row)
            if key != docs.head_key(row["id"]) or row["id"] in heads:
                raise ValueError("Invalid or duplicate v2 head key")
            heads[row["id"]] = row
        for key in self._keys(base + "/version-heads/"):
            row = docs._read(key, MAX_METADATA)
            locator_check(row)
            if key != docs.locator_key(row["dataset_id"], row["version_no"]):
                raise ValueError("Invalid v2 locator key")
            identity = (row["dataset_id"], row["version_no"])
            if identity in locators:
                raise ValueError("Duplicate dataset v2 locator")
            locators[identity] = row
        if pending is not None:
            changes = docs._plan(pending)
            docs._inspect(changes, recovery=True)
            before, after = pending["head_before"], pending["head_after"]
            if before is None:
                heads.pop(after["id"], None)
            else:
                heads[before["id"]] = before
            old, new = pending["locator_before"], pending["locator_after"]
            if new is not None:
                k = (new["dataset_id"], new["version_no"])
                if old is None:
                    locators.pop(k, None)
                else:
                    locators[k] = old
        names, versions, by_dataset = set(), {}, {}
        for did, head in heads.items():
            self._check_head(head)
            name = (head["project_id"], normalize_search(head["name"]))
            if name in names:
                raise ValueError("Duplicate v2 dataset name")
            names.add(name)
            by_dataset[_uuid(did)] = []
        grouped = {}
        for (did, number), loc in locators.items():
            if did not in heads:
                raise ValueError("Orphan dataset v2 locator")
            grouped.setdefault(did, []).append((number, loc))
        for did, head in heads.items():
            seq = sorted(grouped.get(did, []))
            if len(seq) != head["version_count"]:
                raise ValueError("Dataset v2 version count mismatch")
            latest = draft = None
            for expected, (number, loc) in enumerate(seq, 1):
                if number != expected:
                    raise ValueError("Dataset v2 version sequence gap")
                vid = _uuid(loc["id"])
                if vid in versions:
                    raise ValueError("Duplicate dataset v2 version UUID")
                payload = docs.read_payload(loc)
                self._check_version(head, loc, payload)
                if loc["state"] == "draft":
                    if draft is not None:
                        raise ValueError("Multiple dataset v2 drafts")
                    draft = loc["id"]
                latest = loc["id"]
                versions[vid] = loc
                by_dataset[_uuid(did)].append(vid)
            if latest != head["latest_version_id"] or draft != head["draft_version_id"]:
                raise ValueError("Dataset v2 latest/draft pointer mismatch")
        self._rows = {_uuid(did): head for did, head in heads.items()}
        self._locators, self._by_dataset = versions, by_dataset
        self._cache.clear()
        self._cache_bytes = 0

    def initialize(self):
        with self._lock:
            self._dirty = True
            try:
                # Candidate may never open a legacy store or pending legacy write.
                if (self._keys(RECORDS) and not self._preserved_legacy) or self._keys(JOURNAL):
                    raise ValueError("Legacy dataset store requires explicit upgrade")
                pending = self.documents.pending()
                intent = self.documents._read(pending[0], MAX_INTENT) if pending else None
                if intent is not None and self.documents.intent_key(intent["id"]) != pending[0]:
                    raise ValueError("Dataset v2 intent key mismatch")
                self._scan(intent)
                self.documents.recover()
                if intent is not None:
                    self._scan()
                self._dirty = False
            except Exception:
                self._fail()
                raise

    def _transition(self, intent, old, new):
        before, after, action = intent["head_before"], intent["head_after"], intent["action"]
        did = _uuid(after["id"])
        if self._rows.get(did) != before:
            raise ValueError("Dataset v2 transition does not match indexed head")
        self._check_head(after)
        _date(intent["audit"]["created_at"])
        if before is not None and _date(after["updated_at"]) < _date(before["updated_at"]):
            raise ValueError("Dataset timestamp regressed")
        self._unique(_uuid(after["project_id"]), after["name"], did)
        if new is None:
            return
        loc = intent["locator_after"]
        vid = _uuid(loc["id"])
        self._check_version(after, loc, new)
        if self._locators.get(vid) != intent["locator_before"]:
            raise ValueError("Dataset v2 transition does not match indexed locator")
        pid = _uuid(after["project_id"])
        if action == "draft":
            previous = self._versions[_uuid(before["latest_version_id"])] if before["latest_version_id"] else {}
            if (previous and previous["state"] != "published") or (
                    new.get("items", []) != previous.get("items", []) or
                    new.get("split_provenance") != previous.get("split_provenance")):
                raise ValueError("Invalid v2 draft copy")
        elif action in ("items", "split"):
            if "items" not in new or any(old.get(k) != new.get(k) for k in set(old) | set(new)
                                        if k not in {"items", "revision", "split_provenance"}):
                raise ValueError("Invalid v2 item transition")
            if action == "items" and new.get("split_provenance") is not None:
                raise ValueError("Manual edit must clear split provenance")
            if action == "split" and assign_split(self._decode_items(old),
                    read_split_provenance(new.get("split_provenance"))) != self._decode_items(new):
                raise ValueError("Split changed membership or pins")
            self._validate_references(pid, self._decode_items(new), membership=True)
        elif action == "publish":
            if any(old.get(k) != new.get(k) for k in set(old) | set(new)
                   if k not in {"state", "revision", "published_at", "classes_snapshot", "publication"}):
                raise ValueError("Invalid v2 publication transition")
            report = self._validation_report(before, old, pid, new["publication"]["allow_unannotated"])
            if not report["valid"] or report["classes_snapshot"] != new["classes_snapshot"]:
                raise ValueError("Invalid v2 publication snapshot")

    def _commit(self, before, after, action, payload=None):
        try:
            loc = make_locator(payload) if payload is not None else None
        except ValueError as exc:
            if "exceeds configured limit" in str(exc):
                raise DatasetError(422, "DATASET_DOCUMENT_LIMIT", "Dataset version document exceeds S3 limit") from exc
            raise
        vid = _uuid(loc["id"]) if loc else None
        old = self._locators.get(vid) if loc else None
        audit = {"schema_version": VERSION, "id": str(uuid4()),
                 "entity_type": "dataset_version" if loc else "dataset",
                 "entity_id": loc["id"] if loc else after["id"],
                 "action": "create" if action == "draft" else action, "created_at": _now()}
        intent = {"schema_version": LAYOUT, "generation": self.documents.generation,
                  "id": str(uuid4()), "action": action, "head_before": before, "head_after": after,
                  "locator_before": old, "locator_after": loc, "audit": audit}
        try:
            canonical(intent, MAX_INTENT)
        except ValueError as exc:
            if "exceeds configured limit" in str(exc):
                raise DatasetError(422, "DATASET_DOCUMENT_LIMIT", "Dataset intent exceeds S3 limit") from exc
            raise
        try:
            self.documents.commit(intent, payload)
        except Exception as exc:
            self._fail()
            raise DatasetError(503, "DATASET_WRITE_UNCERTAIN", "Dataset write uncertain; restart/recover before retry") from exc
        did = _uuid(after["id"])
        self._rows[did] = after
        if loc is not None:
            if old is None:
                self._by_dataset.setdefault(did, []).append(vid)
            self._locators[vid] = loc
            self._remember(loc, payload)
        else:
            self._by_dataset.setdefault(did, [])

    def create_dataset(self, project_id, values):
        values = dataset_values(values, create=True)
        with self._lock:
            self.check_ready()
            self._project(project_id)
            self._unique(project_id, values["name"])
            t = _now()
            row = {"schema_version": LAYOUT, "id": str(uuid4()), "project_id": str(project_id),
                   "description": None, **values, "revision": 1, "created_at": t,
                   "updated_at": t, "deleted_at": None, "version_count": 0,
                   "latest_version_id": None, "draft_version_id": None}
            self._commit(None, row, "create")
            return _dataset(row)

    def list_versions(self, dataset_id, limit, offset):
        with self._lock:
            self.check_ready()
            self._row(dataset_id)
            ids = self._by_dataset[dataset_id]
            stop = len(ids) - offset
            selected = reversed(ids[max(0, stop-limit):max(0, stop)])
            return CatalogPage([_version(self._versions[vid]) for vid in selected], len(ids), limit, offset)

    def create_draft(self, dataset_id, expected_revision):
        with self._lock:
            self.check_ready()
            before = self._active(dataset_id, expected_revision)
            if before["draft_version_id"] is not None:
                raise dataset_conflict("An active draft already exists")
            previous = self._versions[_uuid(before["latest_version_id"])] if before["latest_version_id"] else {}
            t = _now()
            version = {"id": str(uuid4()), "dataset_id": str(dataset_id),
                       "version_no": before["version_count"] + 1, "state": "draft", "revision": 1,
                       "created_at": t, "published_at": None, "items": previous.get("items", []),
                       "split_provenance": previous.get("split_provenance")}
            after = {**before, "revision": expected_revision + 1, "updated_at": t,
                     "version_count": version["version_no"], "latest_version_id": version["id"],
                     "draft_version_id": version["id"]}
            self._commit(before, after, "draft", version)
            return _version(version)

    def _store_items(self, before, version, pid, items, provenance, action):
        self._validate_references(pid, items, membership=True)
        changed = {**version, "revision": version["revision"] + 1,
                   "items": self._encode_items(items), "split_provenance": provenance}
        after = {**before, "revision": before["revision"] + 1, "updated_at": _now()}
        self._commit(before, after, action, changed)
        return _version(changed)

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
            t = _now()
            changed = {**version, "state": "published", "revision": version["revision"] + 1,
                       "published_at": t, "classes_snapshot": snapshot,
                       "publication": publication_metadata(self._decode_items(version),
                           version.get("split_provenance"), snapshot, allow_unannotated, operation_id)}
            after = {**before, "revision": before["revision"] + 1, "updated_at": t, "draft_version_id": None}
            self._commit(before, after, "publish", changed)
            return _version(changed)
