"""Stage 2 catalog revision and normalized search columns.

Revision ID: 0002_stage2_catalog
Revises: 0001_initial

Safe additive migration. Never drops existing domain data and never alters
the historical 0001 schema. Backfill works for SQLite and PostgreSQL.
"""
from __future__ import annotations

import unicodedata

from alembic import op
from sqlalchemy import Column, Index, Integer, String, inspect, text

revision = "0002_stage2_catalog"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

_TABLES = ("domains", "projects", "classes")


def _search_key(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


def upgrade() -> None:
    conn = op.get_bind()
    for table in _TABLES:
        op.add_column(
            table, Column("revision", Integer(), nullable=False, server_default="1"),
        )
        # Nullable only for compatibility with old SQLite tables during backfill;
        # all new application writes must set name_search.
        op.add_column(table, Column("name_search", String(200), nullable=True))
        rows = conn.execute(text(f"SELECT id, name FROM {table}")).all()
        for row in rows:
            conn.execute(
                text(f"UPDATE {table} SET name_search = :key WHERE id = :id"),
                {"key": _search_key(row.name), "id": row.id},
            )
    op.create_index(
        "ix_projects_domain_active_created",
        "projects", ["domain_id", "deleted_at", "created_at", "id"],
    )
    op.create_index(
        "ix_classes_project_active_code",
        "classes", ["project_id", "is_active", "code"],
    )
    op.create_index(
        "ix_domains_parent_name",
        "domains", ["parent_id", "name_search", "id"],
    )


def downgrade() -> None:
    # Downgrade is for isolated test databases only. Before using it, make
    # backups: dropping these fields discards optimistic-lock revisions.
    op.drop_index("ix_domains_parent_name", table_name="domains")
    op.drop_index("ix_classes_project_active_code", table_name="classes")
    op.drop_index("ix_projects_domain_active_created", table_name="projects")
    for table in reversed(_TABLES):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("name_search")
            batch.drop_column("revision")
