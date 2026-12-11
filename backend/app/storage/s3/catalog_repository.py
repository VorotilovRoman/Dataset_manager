"""Autonomous S3/SILO catalog with a rebuildable RAM index and write-ahead journal.

No SQL database, temporary local file or SQLAlchemy dependency is used.
A *single writer process per bucket/prefix* is required. An RLock protects
threads in that process; it is NOT a cross-process/distributed lock.

Every mutation writes a durable intent, then an entity JSON and an immutable
audit JSON, then removes the intent. An incomplete operation blocks all
further reads and writes until recovery on startup. Replaying the single
pending intent is idempotent; an HTTP failure may therefore have an
*uncertain commit outcome*, which clients must resolve by reading the entity.
This is NOT an ACID multi-object transaction.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from threading import RLock
from typing import Any
from uuid import UUID, uuid4

from app.domain.catalog import (
    CatalogError, ClassRecord, DomainRecord, ProjectRecord, conflict,
    invalid_relation, normalize_search, not_found, stale_revision,
)
from app.storage.contracts.repositories import CatalogListQuery, CatalogPage

LOG = logging.getLogger(__name__)
DOCUMENT_VERSION = 1
_KINDS = ("domains", "projects", "classes")


def _clock() -> str:
    return datetime.now(timezone.utc).isoformat()


def _time(raw: str | None) -> datetime | None:
    return datetime.fromisoformat(raw) if raw is not None else None


def _domain(row: dict[str, Any]) -> DomainRecord:
    return DomainRecord(
        id=UUID(row["id"]), parent_id=UUID(row["parent_id"]) if row["parent_id"] else None,
        name=row["name"], slug=row["slug"], description=row["description"],
        created_at=_time(row["created_at"]), revision=row["revision"],
    )


def _project(row: dict[str, Any]) -> ProjectRecord:
    return ProjectRecord(
        id=UUID(row["id"]), domain_id=UUID(row["domain_id"]) if row["domain_id"] else None,
        name=row["name"], slug=row["slug"], description=row["description"],
        created_at=_time(row["created_at"]), updated_at=_time(row["updated_at"]),
        deleted_at=_time(row["deleted_at"]), revision=row["revision"],
    )


def _class(row: dict[str, Any]) -> ClassRecord:
    return ClassRecord(
        id=UUID(row["id"]), project_id=UUID(row["project_id"]), code=row["code"],
        name=row["name"], color_hex=row["color_hex"], kind=row["kind"],
        is_active=row["is_active"], revision=row["revision"],
    )


class S3CatalogRepository:
    """Persistent JSON catalog; reads are served from validated RAM snapshots."""

    def __init__(self, backend: Any) -> None:
        self.client = backend.client
        self.bucket = backend.bucket
        self.prefix = backend.prefix
        self._lock = RLock()
        self._dirty = True
        self._records: dict[str, dict[str, dict[str, Any]]] = {
            kind: {} for kind in _KINDS
        }
        self._domain_slugs: dict[str, str] = {}
        self._project_slugs: dict[str, str] = {}
        self._class_codes: dict[tuple[str, str], str] = {}

    @property
    def writer_lock(self):
        """Shared process-local coordination for all repository adapters."""
        return self._lock

    def require_recovery(self) -> None:
        with self._lock:
            self._dirty = True

    def check_ready(self) -> None:
        with self._lock:
            self._assert_available()

    def has_project_record(self, project_id: UUID) -> bool:
        """Historical identity includes soft-deleted projects."""
        with self._lock:
            self._assert_available()
            return str(project_id) in self._records["projects"]

    def _key(self, suffix: str) -> str:
        return f"{self.prefix}/{suffix}"

    def _entity_key(self, kind: str, record_id: str) -> str:
        return self._key(f"records/{kind}/{record_id}.json")

    def _keys(self, path: str) -> list[str]:
        keys: list[str] = []
        token = None
        while True:
            params = {"Bucket": self.bucket, "Prefix": self._key(path)}
            if token is not None:
                params["ContinuationToken"] = token
            page = self.client.list_objects_v2(**params)
            keys.extend(obj["Key"] for obj in page.get("Contents", []))
            if not page.get("IsTruncated"):
                break
            token = page["NextContinuationToken"]
        return sorted(keys)

    def _read(self, key: str) -> dict[str, Any]:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        try:
            obj = json.loads(response["Body"].read())
        finally:
            response["Body"].close()
        if not isinstance(obj, dict):
            raise ValueError("S3 catalog JSON document must be an object")
        return obj

    def _put(self, key: str, document: dict[str, Any]) -> None:
        self.client.put_object(
            Bucket=self.bucket, Key=key,
            Body=json.dumps(document, ensure_ascii=False, sort_keys=True).encode("utf-8"),
            ContentType="application/json",
        )

    def _assert_available(self) -> None:
        if self._dirty:
            raise CatalogError(
                503, "CATALOG_RECOVERY_REQUIRED",
                "S3 catalog recovery is required before accepting more requests",
            )

    def _validate(self, data: dict[str, dict[str, dict[str, Any]]]) -> tuple[
        dict[str, str], dict[str, str], dict[tuple[str, str], str]
    ]:
        domain_slugs: dict[str, str] = {}
        project_slugs: dict[str, str] = {}
        class_codes: dict[tuple[str, str], str] = {}
        for kind, entries in data.items():
            for record_id, row in entries.items():
                if (
                    row.get("schema_version") != DOCUMENT_VERSION
                    or row.get("id") != record_id
                    or not isinstance(row.get("revision"), int)
                    or isinstance(row.get("revision"), bool)
                    or row["revision"] < 1
                ):
                    raise ValueError("Corrupt or incompatible S3 catalog document")
                UUID(record_id)
                if kind == "domains":
                    _domain(row)
                    if not row.get("tombstone"):
                        slug = row["slug"]
                        if slug in domain_slugs:
                            raise conflict("Duplicate domain slug")
                        domain_slugs[slug] = record_id
                elif kind == "projects":
                    _project(row)
                    slug = row["slug"]
                    if slug in project_slugs:
                        raise conflict("Duplicate project slug")
                    project_slugs[slug] = record_id
                elif kind == "classes":
                    _class(row)
                    code = (row["project_id"], row["code"])
                    if code in class_codes:
                        raise conflict("Duplicate class code within a project")
                    class_codes[code] = record_id

        for domain_id, row in data["domains"].items():
            if row.get("tombstone"):
                continue
            seen: set[str] = {domain_id}
            parent = row["parent_id"]
            while parent:
                if parent in seen:
                    raise conflict("Domain hierarchy would contain a cycle")
                seen.add(parent)
                p = data["domains"].get(parent)
                if p is None or p.get("tombstone"):
                    raise invalid_relation("parent_id refers to an unknown domain")
                parent = p["parent_id"]
        for row in data["projects"].values():
            domain_id = row["domain_id"]
            if domain_id and (
                domain_id not in data["domains"]
                or data["domains"][domain_id].get("tombstone")
            ):
                raise invalid_relation("domain_id refers to an unknown domain")
        for row in data["classes"].values():
            if row["project_id"] not in data["projects"]:
                raise invalid_relation("Class refers to an unknown project")
        return domain_slugs, project_slugs, class_codes

    def _publish(self, data: dict[str, dict[str, dict[str, Any]]]) -> None:
        ds, ps, cc = self._validate(data)
        self._records = data
        self._domain_slugs, self._project_slugs, self._class_codes = ds, ps, cc

    def initialize(self) -> None:
        """Replay a single incomplete intent before loading the RAM indexes."""
        with self._lock:
            self._dirty = True
            try:
                pending = self._keys("system/catalog/transactions/")
                # A single writer must never leave simultaneous intents in
                # different domains. Check before any recovery mutation.
                all_pending = pending + self._keys("system/assets/transactions/") + self._keys(
                    "system/annotations/transactions/") + self._keys("system/datasets/transactions/") + self._keys(
                    "system/datasets/transactions-v2/") + self._keys("system/jobs/transactions/")
                if len(all_pending) > 1:
                    raise RuntimeError("Multiple pending S3 writes; manual recovery required")
                if pending:
                    intent = self._read(pending[0])
                    kind, record_id = intent["kind"], intent["id"]
                    if kind not in _KINDS:
                        raise ValueError("Invalid catalog recovery intent")
                    key = self._entity_key(kind, record_id)
                    try:
                        actual = self._read(key)
                    except Exception as exc:
                        # Missing can only be accepted for a new record. All
                        # unexpected S3 errors are fatal, not treated as missing.
                        if not self._is_missing(exc) or intent["before"] is not None:
                            raise
                        actual = None
                    if actual not in (intent["before"], intent["after"]):
                        raise RuntimeError("S3 record was modified by another writer")
                    self._put(key, intent["after"])
                    self._put(intent["audit_key"], intent["audit"])
                    self.client.delete_object(Bucket=self.bucket, Key=pending[0])
                    LOG.warning("Replayed pending S3 catalog operation %s", pending[0])
                result = {kind: {} for kind in _KINDS}
                for kind in _KINDS:
                    prefix = self._key(f"records/{kind}/")
                    for key in self._keys(f"records/{kind}/"):
                        if not key.endswith(".json"):
                            raise ValueError("Unexpected S3 catalog object")
                        record_id = key[len(prefix):-5]
                        if str(UUID(record_id)) != record_id:
                            raise ValueError("Unexpected S3 catalog key")
                        result[kind][record_id] = self._read(key)
                self._publish(result)
                self._dirty = False
            except Exception:
                LOG.exception("S3 catalog startup/recovery failed")
                raise

    @staticmethod
    def _is_missing(exc: Exception) -> bool:
        # Only botocore's explicit missing-object response may mean absence.
        from botocore.exceptions import ClientError
        return isinstance(exc, ClientError) and str(
            exc.response.get("Error", {}).get("Code", "")
        ) in {"404", "NoSuchKey", "NotFound"}

    def _commit(self, kind: str, record_id: str, after: dict[str, Any],
                action: str) -> None:
        """Durable intent -> entity -> audit -> delete intent -> RAM publish.

        Caller holds the process-wide lock and has validated business rules.
        Failure after writing the intent is fail-closed until restart/recovery.
        """
        next_data = {k: dict(v) for k, v in self._records.items()}
        before = next_data[kind].get(record_id)
        next_data[kind][record_id] = after
        self._validate(next_data)  # no remote mutation if invalid
        event_id = str(uuid4())
        audit_key = self._key(f"records/audit/{event_id}.json")
        audit = {
            "schema_version": DOCUMENT_VERSION, "id": event_id,
            "entity_type": kind[:-1], "entity_id": record_id,
            "action": action, "created_at": _clock(),
        }
        journal_key = self._key(f"system/catalog/transactions/{uuid4()}.json")
        intent = {
            "schema_version": DOCUMENT_VERSION, "kind": kind, "id": record_id,
            "before": before, "after": after, "audit": audit, "audit_key": audit_key,
        }
        # A timed-out write may still have succeeded on the server. A failed
        # attempt to write the intent must therefore also fail closed.
        try:
            self._put(journal_key, intent)
            self._put(self._entity_key(kind, record_id), after)
            self._put(audit_key, audit)
            self.client.delete_object(Bucket=self.bucket, Key=journal_key)
        except Exception as exc:
            self._dirty = True
            LOG.exception("Uncertain S3 catalog commit; restart/recovery required")
            raise CatalogError(
                503, "CATALOG_WRITE_UNCERTAIN",
                "S3 commit outcome is uncertain; restart/recover before retrying",
            ) from exc
        self._publish(next_data)

    def _current(self, kind: str, record_id: UUID) -> dict[str, Any] | None:
        self._assert_available()
        return self._records[kind].get(str(record_id))

    def _checked(self, kind: str, record_id: UUID, expected: int,
                 *, active: bool = True) -> dict[str, Any]:
        row = self._current(kind, record_id)
        if row is None or (kind == "domains" and row.get("tombstone")) or (
            kind == "projects" and active and row.get("deleted_at") is not None
        ):
            raise not_found(kind[:-1].capitalize())
        if row["revision"] != expected:
            raise stale_revision()
        return row

    @staticmethod
    def _page(kind: str, rows: list[dict[str, Any]], query: CatalogListQuery,
              mapper: Any) -> CatalogPage[Any]:
        fields = {
            "domains": {"created_at", "name", "slug"},
            "projects": {"created_at", "name", "slug"},
            "classes": {"name", "code"},
        }[kind]
        descending = query.sort.startswith("-")
        name = query.sort[1:] if descending else query.sort
        if name not in fields:
            raise CatalogError(422, "INVALID_SORT", "Unsupported sort field")
        column = "name_search" if name == "name" else name
        # SQL always applies id ASC as a stable secondary ordering, even for
        # descending primary sort. Python's stable sort preserves that tie-break.
        rows.sort(key=lambda row: row["id"])
        rows.sort(key=lambda row: row[column], reverse=descending)
        total = len(rows)
        return CatalogPage(
            items=[mapper(row) for row in rows[query.offset:query.offset + query.limit]],
            total=total, limit=query.limit, offset=query.offset,
        )

    def _match(self, kind: str, row: dict[str, Any], query: CatalogListQuery) -> bool:
        key = normalize_search(query.q or "")
        code_field = "code" if kind == "classes" else "slug"
        return not key or key in row["name_search"] or key in row[code_field].casefold()

    def list_domains(self, query: CatalogListQuery) -> CatalogPage[DomainRecord]:
        with self._lock:
            self._assert_available()
            rows = [
                v for v in self._records["domains"].values()
                if not v.get("tombstone")
                and (query.parent_id is None or v["parent_id"] == str(query.parent_id))
                and self._match("domains", v, query)
            ]
            return self._page("domains", rows, query, _domain)

    def get_domain(self, domain_id: UUID) -> DomainRecord | None:
        with self._lock:
            row = self._current("domains", domain_id)
            return _domain(row) if row and not row.get("tombstone") else None

    def create_domain(self, values: dict[str, Any]) -> DomainRecord:
        with self._lock:
            self._assert_available()
            item_id = str(uuid4())
            row = {
                **values, "schema_version": DOCUMENT_VERSION, "id": item_id,
                "parent_id": str(values["parent_id"]) if values.get("parent_id") else None,
                "name_search": normalize_search(values["name"]),
                "created_at": _clock(), "revision": 1, "tombstone": False,
            }
            self._commit("domains", item_id, row, "create")
            return _domain(row)

    def patch_domain(self, domain_id: UUID, values: dict[str, Any],
                     expected_revision: int) -> DomainRecord:
        with self._lock:
            row = dict(self._checked("domains", domain_id, expected_revision))
            after = {**row, **values, "revision": expected_revision + 1}
            if "parent_id" in values and values["parent_id"] is not None:
                after["parent_id"] = str(values["parent_id"])
            if "name" in values:
                after["name_search"] = normalize_search(values["name"])
            self._commit("domains", str(domain_id), after, "update")
            return _domain(after)

    def delete_domain(self, domain_id: UUID, expected_revision: int) -> None:
        with self._lock:
            row = self._checked("domains", domain_id, expected_revision)
            if any(d.get("parent_id") == str(domain_id) and not d.get("tombstone")
                   for d in self._records["domains"].values()):
                raise conflict("Domain has child domains")
            if any(p["domain_id"] == str(domain_id)
                   for p in self._records["projects"].values()):
                raise conflict("Domain has projects")
            after = {**row, "tombstone": True, "revision": expected_revision + 1}
            self._commit("domains", str(domain_id), after, "delete")

    def list_projects(self, query: CatalogListQuery) -> CatalogPage[ProjectRecord]:
        with self._lock:
            self._assert_available()
            rows = [
                v for v in self._records["projects"].values()
                if v["deleted_at"] is None
                and (query.domain_id is None or v["domain_id"] == str(query.domain_id))
                and self._match("projects", v, query)
            ]
            return self._page("projects", rows, query, _project)

    def get_project(self, project_id: UUID) -> ProjectRecord | None:
        with self._lock:
            row = self._current("projects", project_id)
            return _project(row) if row and row["deleted_at"] is None else None

    def create_project(self, values: dict[str, Any]) -> ProjectRecord:
        with self._lock:
            self._assert_available()
            item_id = str(uuid4())
            now = _clock()
            row = {
                **values, "schema_version": DOCUMENT_VERSION, "id": item_id,
                "domain_id": str(values["domain_id"]) if values.get("domain_id") else None,
                "name_search": normalize_search(values["name"]),
                "created_at": now, "updated_at": now, "deleted_at": None, "revision": 1,
            }
            self._commit("projects", item_id, row, "create")
            return _project(row)

    def patch_project(self, project_id: UUID, values: dict[str, Any],
                      expected_revision: int) -> ProjectRecord:
        with self._lock:
            row = dict(self._checked("projects", project_id, expected_revision))
            after = {**row, **values, "revision": expected_revision + 1,
                     "updated_at": _clock()}
            if "domain_id" in values and values["domain_id"] is not None:
                after["domain_id"] = str(values["domain_id"])
            if "name" in values:
                after["name_search"] = normalize_search(values["name"])
            self._commit("projects", str(project_id), after, "update")
            return _project(after)

    def delete_project(self, project_id: UUID, expected_revision: int) -> None:
        with self._lock:
            row = self._checked("projects", project_id, expected_revision)
            after = {
                **row, "deleted_at": _clock(), "updated_at": _clock(),
                "revision": expected_revision + 1,
            }
            self._commit("projects", str(project_id), after, "delete")

    def list_classes(self, query: CatalogListQuery) -> CatalogPage[ClassRecord]:
        with self._lock:
            self._assert_available()
            if query.project_id is None:
                raise invalid_relation("Project ID is required for class list")
            parent = self._records["projects"].get(str(query.project_id))
            if parent is None or parent["deleted_at"] is not None:
                raise not_found("Project")
            rows = [
                v for v in self._records["classes"].values()
                if v["project_id"] == str(query.project_id)
                and (query.include_inactive or v["is_active"])
                and self._match("classes", v, query)
            ]
            return self._page("classes", rows, query, _class)

    def get_class(self, class_id: UUID) -> ClassRecord | None:
        with self._lock:
            row = self._current("classes", class_id)
            if row is None:
                return None
            project = self._records["projects"].get(row["project_id"])
            if project is None or project["deleted_at"] is not None:
                return None
            return _class(row)

    def create_class(self, project_id: UUID, values: dict[str, Any]) -> ClassRecord:
        with self._lock:
            self._assert_available()
            project = self._records["projects"].get(str(project_id))
            if project is None or project["deleted_at"] is not None:
                raise not_found("Project")
            item_id = str(uuid4())
            row = {
                **values, "schema_version": DOCUMENT_VERSION, "id": item_id,
                "project_id": str(project_id), "is_active": True,
                "name_search": normalize_search(values["name"]), "revision": 1,
            }
            self._commit("classes", item_id, row, "create")
            return _class(row)

    def patch_class(self, class_id: UUID, values: dict[str, Any],
                    expected_revision: int) -> ClassRecord:
        with self._lock:
            row = dict(self._checked("classes", class_id, expected_revision))
            project = self._records["projects"].get(row["project_id"])
            if project is None or project["deleted_at"] is not None:
                raise not_found("Project")
            if not row["is_active"]:
                raise conflict("Archived class cannot be modified")
            after = {**row, **values, "revision": expected_revision + 1}
            if "name" in values:
                after["name_search"] = normalize_search(values["name"])
            self._commit("classes", str(class_id), after, "update")
            return _class(after)

    def archive_class(self, class_id: UUID, expected_revision: int) -> None:
        with self._lock:
            row = self._checked("classes", class_id, expected_revision)
            project = self._records["projects"].get(row["project_id"])
            if project is None or project["deleted_at"] is not None:
                raise not_found("Project")
            if not row["is_active"]:
                raise conflict("Class already archived")
            after = {**row, "is_active": False, "revision": expected_revision + 1}
            self._commit("classes", str(class_id), after, "archive")
