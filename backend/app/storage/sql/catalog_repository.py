"""SQLAlchemy Core implementation of the stage-2 catalog repository.

All compound writes (business row + audit event) share the same transaction.
Never imports FastAPI. SQLite and PostgreSQL run through the same code.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, TypeVar
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import Engine

from app.domain.catalog import (
    CatalogError,
    ClassRecord,
    DomainRecord,
    ProjectRecord,
    conflict,
    invalid_relation,
    normalize_search,
    not_found,
    stale_revision,
)
from app.storage.contracts.repositories import CatalogListQuery, CatalogPage
from app.storage.sql import models
from app.storage.sql.history import history_enabled

T = TypeVar("T")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _domain(row: Any) -> DomainRecord:
    m = row._mapping
    return DomainRecord(
        id=UUID(m["id"]), parent_id=UUID(m["parent_id"]) if m["parent_id"] else None,
        name=m["name"], slug=m["slug"], description=m["description"],
        created_at=m["created_at"], revision=m["revision"],
    )


def _project(row: Any) -> ProjectRecord:
    m = row._mapping
    return ProjectRecord(
        id=UUID(m["id"]), domain_id=UUID(m["domain_id"]) if m["domain_id"] else None,
        name=m["name"], slug=m["slug"], description=m["description"],
        created_at=m["created_at"], updated_at=m["updated_at"],
        deleted_at=m["deleted_at"], revision=m["revision"],
    )


def _class(row: Any) -> ClassRecord:
    m = row._mapping
    return ClassRecord(
        id=UUID(m["id"]), project_id=UUID(m["project_id"]),
        code=m["code"], name=m["name"], color_hex=m["color_hex"],
        kind=m["kind"], is_active=bool(m["is_active"]), revision=m["revision"],
    )


class SQLCatalogRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @staticmethod
    def _get(conn: Any, table: Any, resource_id: UUID, *, active: bool = False) -> Any:
        stmt = select(table).where(table.c.id == str(resource_id))
        if active:
            stmt = stmt.where(table.c.deleted_at.is_(None))
        return conn.execute(stmt).first()

    @staticmethod
    def _ensure_revision(row: Any, expected: int) -> None:
        if row.revision != expected:
            raise stale_revision()

    @staticmethod
    def _audit(conn: Any, action: str, kind: str, entity_id: str) -> None:
        conn.execute(insert(models.audit_events).values(
            id=str(uuid4()), actor="api-token", action=action,
            entity_type=kind, entity_id=entity_id, details={},
        ))

    @staticmethod
    def _as_duplicate(exc: IntegrityError) -> CatalogError:
        # All FK checks are performed before insert/update. Unique violations
        # are still enforced by the DB to prevent races and mapped safely.
        return conflict("Duplicate slug/code or conflicting relationship")

    @staticmethod
    def _page(
        conn: Any, table: Any, query: CatalogListQuery,
        filters: list[Any], mapper: Any,
        allowed_sort: dict[str, Any],
    ) -> CatalogPage[Any]:
        requested = query.sort
        descending = requested.startswith("-")
        key = requested[1:] if descending else requested
        if key not in allowed_sort:
            raise CatalogError(422, "INVALID_SORT", "Unsupported sort field")
        col = allowed_sort[key]
        order = col.desc() if descending else col.asc()
        statement = select(table)
        if filters:
            statement = statement.where(and_(*filters))
        total = int(conn.scalar(
            select(func.count()).select_from(statement.subquery())
        ) or 0)
        result = conn.execute(
            statement.order_by(order, table.c.id.asc())
            .limit(query.limit).offset(query.offset)
        ).all()
        return CatalogPage(
            items=[mapper(item) for item in result],
            total=total, limit=query.limit, offset=query.offset,
        )

    @staticmethod
    def _search_filter(table: Any, query: CatalogListQuery) -> Any | None:
        if not query.q:
            return None
        key = normalize_search(query.q)
        if not key:
            return None
        return or_(
            table.c.name_search.contains(key, autoescape=True),
            table.c.slug.contains(key, autoescape=True)
            if "slug" in table.c else func.lower(table.c.code).contains(key, autoescape=True),
        )

    @staticmethod
    def _check_parent(conn: Any, domain_id: UUID | None, *, editing: UUID | None = None) -> None:
        if domain_id is None:
            return
        if editing == domain_id:
            raise conflict("Domain cannot be its own parent")
        seen: set[str] = set()
        current: str | None = str(domain_id)
        while current is not None:
            if current in seen or (editing is not None and current == str(editing)):
                raise conflict("Domain hierarchy would contain a cycle")
            seen.add(current)
            parent = conn.execute(
                select(models.domains.c.parent_id).where(models.domains.c.id == current)
            ).first()
            if parent is None:
                raise invalid_relation("parent_id refers to an unknown domain")
            current = parent.parent_id

    @staticmethod
    def _check_domain(conn: Any, domain_id: UUID | None) -> None:
        if domain_id is not None and conn.scalar(
            select(models.domains.c.id).where(models.domains.c.id == str(domain_id))
        ) is None:
            raise invalid_relation("domain_id refers to an unknown domain")

    @staticmethod
    def _check_project(conn: Any, project_id: UUID) -> None:
        if conn.scalar(
            select(models.projects.c.id).where(
                models.projects.c.id == str(project_id),
                models.projects.c.deleted_at.is_(None),
            )
        ) is None:
            raise not_found("Project")

    def list_domains(self, query: CatalogListQuery) -> CatalogPage[DomainRecord]:
        filters: list[Any] = []
        if query.parent_id is not None:
            filters.append(models.domains.c.parent_id == str(query.parent_id))
        search = self._search_filter(models.domains, query)
        if search is not None:
            filters.append(search)
        with self.engine.connect() as conn:
            return self._page(conn, models.domains, query, filters, _domain, {
                "created_at": models.domains.c.created_at,
                "name": models.domains.c.name_search,
                "slug": models.domains.c.slug,
            })

    def get_domain(self, domain_id: UUID) -> DomainRecord | None:
        with self.engine.connect() as conn:
            row = self._get(conn, models.domains, domain_id)
            return _domain(row) if row else None

    def create_domain(self, values: dict[str, Any]) -> DomainRecord:
        payload = dict(values)
        entity_id = str(uuid4())
        payload.update(
            id=entity_id, parent_id=str(payload["parent_id"]) if payload.get("parent_id") else None,
            name_search=normalize_search(payload["name"]), revision=1,
            created_at=_utc_now(),
        )
        try:
            with self.engine.begin() as conn:
                self._check_parent(conn, payload["parent_id"] and UUID(payload["parent_id"]))
                conn.execute(insert(models.domains).values(**payload))
                self._audit(conn, "create", "domain", entity_id)
                return _domain(self._get(conn, models.domains, UUID(entity_id)))
        except IntegrityError as exc:
            raise self._as_duplicate(exc) from exc

    def patch_domain(self, domain_id: UUID, values: dict[str, Any], expected_revision: int) -> DomainRecord:
        payload = dict(values)
        if "parent_id" in payload and payload["parent_id"] is not None:
            payload["parent_id"] = str(payload["parent_id"])
        if "name" in payload:
            payload["name_search"] = normalize_search(payload["name"])
        try:
            with self.engine.begin() as conn:
                row = self._get(conn, models.domains, domain_id)
                if row is None:
                    raise not_found("Domain")
                self._ensure_revision(row, expected_revision)
                if "parent_id" in payload:
                    self._check_parent(
                        conn, UUID(payload["parent_id"]) if payload["parent_id"] else None,
                        editing=domain_id,
                    )
                changed = conn.execute(update(models.domains).where(
                    models.domains.c.id == str(domain_id),
                    models.domains.c.revision == expected_revision,
                ).values(**payload, revision=expected_revision + 1))
                if changed.rowcount != 1:
                    raise stale_revision()
                self._audit(conn, "update", "domain", str(domain_id))
                return _domain(self._get(conn, models.domains, domain_id))
        except IntegrityError as exc:
            raise self._as_duplicate(exc) from exc

    def delete_domain(self, domain_id: UUID, expected_revision: int) -> None:
        try:
            with self.engine.begin() as conn:
                row = self._get(conn, models.domains, domain_id)
                if row is None:
                    raise not_found("Domain")
                self._ensure_revision(row, expected_revision)
                children = conn.scalar(select(func.count()).select_from(models.domains).where(
                    models.domains.c.parent_id == str(domain_id)
                ))
                projects = conn.scalar(select(func.count()).select_from(models.projects).where(
                    models.projects.c.domain_id == str(domain_id)
                ))
                if children or projects:
                    raise conflict("Domain has child domains or projects")
                from app.storage.canonical_graph import project
                historical=project("domains",{**row._mapping,"tombstone":True,"revision":expected_revision+1})
                deleted = conn.execute(delete(models.domains).where(
                    models.domains.c.id == str(domain_id),
                    models.domains.c.revision == expected_revision,
                ))
                if deleted.rowcount != 1:
                    raise stale_revision()
                if history_enabled(conn):
                    conn.execute(insert(models.catalog_history).values(kind="domains",identity=str(domain_id),document=historical))
                self._audit(conn, "delete", "domain", str(domain_id))
        except IntegrityError as exc:
            raise conflict("Domain is still referenced") from exc

    def list_projects(self, query: CatalogListQuery) -> CatalogPage[ProjectRecord]:
        filters: list[Any] = [models.projects.c.deleted_at.is_(None)]
        if query.domain_id is not None:
            filters.append(models.projects.c.domain_id == str(query.domain_id))
        search = self._search_filter(models.projects, query)
        if search is not None:
            filters.append(search)
        with self.engine.connect() as conn:
            return self._page(conn, models.projects, query, filters, _project, {
                "created_at": models.projects.c.created_at,
                "name": models.projects.c.name_search,
                "slug": models.projects.c.slug,
            })

    def get_project(self, project_id: UUID) -> ProjectRecord | None:
        with self.engine.connect() as conn:
            row = self._get(conn, models.projects, project_id, active=True)
            return _project(row) if row else None

    def create_project(self, values: dict[str, Any]) -> ProjectRecord:
        payload = dict(values)
        entity_id = str(uuid4())
        now = _utc_now()
        payload.update(
            id=entity_id, domain_id=str(payload["domain_id"]) if payload.get("domain_id") else None,
            name_search=normalize_search(payload["name"]), revision=1,
            created_at=now, updated_at=now,
        )
        try:
            with self.engine.begin() as conn:
                self._check_domain(conn, UUID(payload["domain_id"]) if payload["domain_id"] else None)
                conn.execute(insert(models.projects).values(**payload))
                self._audit(conn, "create", "project", entity_id)
                return _project(self._get(conn, models.projects, UUID(entity_id), active=True))
        except IntegrityError as exc:
            raise self._as_duplicate(exc) from exc

    def patch_project(self, project_id: UUID, values: dict[str, Any], expected_revision: int) -> ProjectRecord:
        payload = dict(values)
        if "domain_id" in payload and payload["domain_id"] is not None:
            payload["domain_id"] = str(payload["domain_id"])
        if "name" in payload:
            payload["name_search"] = normalize_search(payload["name"])
        try:
            with self.engine.begin() as conn:
                row = self._get(conn, models.projects, project_id, active=True)
                if row is None:
                    raise not_found("Project")
                self._ensure_revision(row, expected_revision)
                if "domain_id" in payload:
                    self._check_domain(
                        conn, UUID(payload["domain_id"]) if payload["domain_id"] else None,
                    )
                changed = conn.execute(update(models.projects).where(
                    models.projects.c.id == str(project_id),
                    models.projects.c.deleted_at.is_(None),
                    models.projects.c.revision == expected_revision,
                ).values(**payload, updated_at=_utc_now(), revision=expected_revision + 1))
                if changed.rowcount != 1:
                    raise stale_revision()
                self._audit(conn, "update", "project", str(project_id))
                return _project(self._get(conn, models.projects, project_id, active=True))
        except IntegrityError as exc:
            raise self._as_duplicate(exc) from exc

    def delete_project(self, project_id: UUID, expected_revision: int) -> None:
        with self.engine.begin() as conn:
            row = self._get(conn, models.projects, project_id, active=True)
            if row is None:
                raise not_found("Project")
            self._ensure_revision(row, expected_revision)
            changed = conn.execute(update(models.projects).where(
                models.projects.c.id == str(project_id),
                models.projects.c.deleted_at.is_(None),
                models.projects.c.revision == expected_revision,
            ).values(deleted_at=_utc_now(), updated_at=_utc_now(), revision=expected_revision + 1))
            if changed.rowcount != 1:
                raise stale_revision()
            self._audit(conn, "delete", "project", str(project_id))

    def list_classes(self, query: CatalogListQuery) -> CatalogPage[ClassRecord]:
        if query.project_id is None:
            raise invalid_relation("Project ID is required for class list")
        filters: list[Any] = [models.classes.c.project_id == str(query.project_id)]
        if not query.include_inactive:
            filters.append(models.classes.c.is_active.is_(True))
        search = self._search_filter(models.classes, query)
        if search is not None:
            filters.append(search)
        with self.engine.connect() as conn:
            self._check_project(conn, query.project_id)
            return self._page(conn, models.classes, query, filters, _class, {
                "name": models.classes.c.name_search, "code": models.classes.c.code,
            })

    def get_class(self, class_id: UUID) -> ClassRecord | None:
        with self.engine.connect() as conn:
            row = self._get(conn, models.classes, class_id)
            if row is None:
                return None
            # A class of a deleted project must not be accessible through API.
            if conn.scalar(select(models.projects.c.id).where(
                models.projects.c.id == row.project_id,
                models.projects.c.deleted_at.is_(None),
            )) is None:
                return None
            return _class(row)

    def create_class(self, project_id: UUID, values: dict[str, Any]) -> ClassRecord:
        payload = dict(values)
        entity_id = str(uuid4())
        payload.update(
            id=entity_id, project_id=str(project_id), is_active=True,
            revision=1, name_search=normalize_search(payload["name"]),
        )
        try:
            with self.engine.begin() as conn:
                self._check_project(conn, project_id)
                conn.execute(insert(models.classes).values(**payload))
                self._audit(conn, "create", "class", entity_id)
                return _class(self._get(conn, models.classes, UUID(entity_id)))
        except IntegrityError as exc:
            raise self._as_duplicate(exc) from exc

    def patch_class(self, class_id: UUID, values: dict[str, Any], expected_revision: int) -> ClassRecord:
        payload = dict(values)
        if "name" in payload:
            payload["name_search"] = normalize_search(payload["name"])
        try:
            with self.engine.begin() as conn:
                row = self._get(conn, models.classes, class_id)
                if row is None:
                    raise not_found("Class")
                self._check_project(conn, UUID(row.project_id))
                if not row.is_active:
                    raise conflict("Archived class cannot be modified")
                self._ensure_revision(row, expected_revision)
                changed = conn.execute(update(models.classes).where(
                    models.classes.c.id == str(class_id),
                    models.classes.c.revision == expected_revision,
                    models.classes.c.is_active.is_(True),
                ).values(**payload, revision=expected_revision + 1))
                if changed.rowcount != 1:
                    raise stale_revision()
                self._audit(conn, "update", "class", str(class_id))
                return _class(self._get(conn, models.classes, class_id))
        except IntegrityError as exc:
            raise self._as_duplicate(exc) from exc

    def archive_class(self, class_id: UUID, expected_revision: int) -> None:
        with self.engine.begin() as conn:
            row = self._get(conn, models.classes, class_id)
            if row is None:
                raise not_found("Class")
            self._check_project(conn, UUID(row.project_id))
            if not row.is_active:
                raise conflict("Class already archived")
            self._ensure_revision(row, expected_revision)
            changed = conn.execute(update(models.classes).where(
                models.classes.c.id == str(class_id),
                models.classes.c.revision == expected_revision,
                models.classes.c.is_active.is_(True),
            ).values(is_active=False, revision=expected_revision + 1))
            if changed.rowcount != 1:
                raise stale_revision()
            self._audit(conn, "archive", "class", str(class_id))
