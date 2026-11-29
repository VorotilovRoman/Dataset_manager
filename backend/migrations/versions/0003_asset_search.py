"""Stage 3 Asset filename searches, including project-specific display names.

Revision ID: 0003_asset_search
Revises: 0002_stage2_catalog

Additive revision; do not rewrite 0001/0002 or damage existing assets.
"""
from __future__ import annotations

import unicodedata

from alembic import op
from sqlalchemy import Column, String, text

revision = "0003_asset_search"
down_revision = "0002_stage2_catalog"
branch_labels = None
depends_on = None


def _key(value: str | None) -> str | None:
    return unicodedata.normalize("NFKC", value).strip().casefold() if value is not None else None


def upgrade() -> None:
    bind = op.get_bind()
    # Nullable for old data compatibility. Application inserts always supply it.
    op.add_column("assets", Column("filename_search", String(500), nullable=True))
    op.add_column("project_assets", Column("display_name_search", String(500), nullable=True))
    for asset_id, original_filename in bind.execute(
        text("SELECT id, original_filename FROM assets")
    ).all():
        bind.execute(
            text("UPDATE assets SET filename_search=:search WHERE id=:id"),
            {"id": asset_id, "search": _key(original_filename)},
        )
    for project_id, asset_id, display_name in bind.execute(
        text("SELECT project_id, asset_id, display_name FROM project_assets")
    ).all():
        bind.execute(
            text("UPDATE project_assets SET display_name_search=:search "
                 "WHERE project_id=:project_id AND asset_id=:asset_id"),
            {
                "project_id": project_id, "asset_id": asset_id,
                "search": _key(display_name),
            },
        )
    op.create_index(
        "ix_assets_filename_search", "assets", ["filename_search", "id"],
    )
    op.create_index(
        "ix_project_assets_display_search", "project_assets",
        ["project_id", "display_name_search", "asset_id"],
    )


def downgrade() -> None:
    # Only use this in disposable test DBs: losing search keys needs rebuild.
    op.drop_index("ix_project_assets_display_search", table_name="project_assets")
    op.drop_index("ix_assets_filename_search", table_name="assets")
    with op.batch_alter_table("project_assets") as batch:
        batch.drop_column("display_name_search")
    with op.batch_alter_table("assets") as batch:
        batch.drop_column("filename_search")
