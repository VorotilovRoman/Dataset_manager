"""Stage 2.8-B: instrument real SQLAlchemy statements for catalog pagination.

No timings or query plans are guessed: before_cursor_execute records the SQL
executed by the repository. Data is generated only in disposable test DBs.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import event, insert
from sqlalchemy.engine import Engine

from app.storage.contracts.repositories import CatalogListQuery
from app.storage.sql import models
from app.storage.sql.catalog_repository import SQLCatalogRepository


@contextmanager
def capture_sql(engine: Engine):
    """Capture every SQL statement, not only SELECT, during one repository call."""
    statements: list[str] = []

    def on_execute(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", on_execute)
    try:
        yield statements
    finally:
        # Never leave engine-wide listeners attached after a failed assertion.
        event.remove(engine, "before_cursor_execute", on_execute)


def assert_catalog_query_budget(engine: Engine, size: int) -> None:
    """Prove bounded SQL work and stable pages at 1/20/100 stored records.

    SQL counts: domains=2, projects=2 (COUNT + page); classes=3 (active
    project check + COUNT + page). Test all page limits, including 100 items,
    and offset beyond the first page to detect per-row lazy-load regressions.
    """
    assert size in (1, 20, 100)
    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    domain_rows = [
        {
            "id": str(uuid4()), "slug": f"budget-domain-{i:04d}",
            "name": "Domain sample", "name_search": "domain sample",
            "created_at": when,
        }
        for i in range(size)
    ]
    project_rows = [
        {
            "id": str(uuid4()), "domain_id": domain_rows[0]["id"],
            "slug": f"budget-project-{i:04d}",
            "name": "Inspection project", "name_search": "inspection project",
            "created_at": when, "updated_at": when,
            "deleted_at": when if size >= 20 and i == size - 1 else None,
        }
        for i in range(size)
    ]
    class_rows = [
        {
            "id": str(uuid4()), "project_id": project_rows[0]["id"],
            "code": f"C{i:04d}", "name": "Defect label",
            "name_search": "defect label", "kind": "object",
            "color_hex": "#112233",
            "is_active": not (size >= 20 and i == size - 1),
        }
        for i in range(size)
    ]
    with engine.begin() as conn:
        conn.execute(insert(models.domains), domain_rows)
        conn.execute(insert(models.projects), project_rows)
        conn.execute(insert(models.classes), class_rows)

    domain_ids = sorted(row["id"] for row in domain_rows)
    project_ids = sorted(row["id"] for row in project_rows if row["deleted_at"] is None)
    active_class_ids = [row["id"] for row in class_rows if row["is_active"]]
    all_class_ids = [row["id"] for row in class_rows]
    domain_id = UUID(domain_rows[0]["id"])
    project_id = UUID(project_rows[0]["id"])
    repo = SQLCatalogRepository(engine)

    cases = [
        (
            "domains", repo.list_domains, domain_ids, 2,
            lambda limit, offset: CatalogListQuery(
                limit=limit, offset=offset, q="DOMAIN", sort="-created_at",
            ),
        ),
        (
            "projects", repo.list_projects, project_ids, 2,
            lambda limit, offset: CatalogListQuery(
                domain_id=domain_id, limit=limit, offset=offset,
                q="INSPECTION", sort="-created_at",
            ),
        ),
        (
            "classes", repo.list_classes, active_class_ids, 3,
            lambda limit, offset: CatalogListQuery(
                project_id=project_id, limit=limit, offset=offset,
                q="DEFECT", sort="code",
            ),
        ),
        (
            "classes including archived", repo.list_classes, all_class_ids, 3,
            lambda limit, offset: CatalogListQuery(
                project_id=project_id, limit=limit, offset=offset,
                q="defect", sort="code", include_inactive=True,
            ),
        ),
    ]

    for label, list_func, expected_ids, budget, query in cases:
        for offset, limit in ((0, 1), (0, 20), (0, 100), (20, 20)):
            with capture_sql(engine) as statements:
                page = list_func(query(limit, offset))
            assert len(statements) == budget, (
                f"{label}, rows={size}, limit={limit}, offset={offset}: "
                f"expected {budget} SQL statements, got {len(statements)}: "
                f"{statements}"
            )
            assert all(
                statement.lstrip().upper().startswith(("SELECT", "WITH"))
                for statement in statements
            ), f"{label}: unexpected SQL while listing: {statements}"
            assert page.total == len(expected_ids), (label, size, page.total)
            assert page.limit == limit and page.offset == offset
            assert [str(item.id) for item in page.items] == expected_ids[offset:offset + limit], (
                label, size, offset, limit,
            )

        # Even when all creation timestamps are identical, the id tie-breaker
        # prevents duplicate or missing entries between adjacent pages.
        with capture_sql(engine) as statements:
            first = list_func(query(20, 0))
            second = list_func(query(20, 20))
        assert len(statements) == 2 * budget
        first_ids = {item.id for item in first.items}
        second_ids = {item.id for item in second.items}
        assert first_ids.isdisjoint(second_ids), (label, size)

    print(
        f"[SQL QUERY BUDGET PASS] {engine.dialect.name}: rows={size}; "
        "domains=2, projects=2, classes=3 SQL statements per page"
    )
