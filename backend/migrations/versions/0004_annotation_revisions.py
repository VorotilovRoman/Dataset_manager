"""Stage 4 immutable revisions: additive metadata and logical object IDs.

Revision ID: 0004_annotation_revisions
Revises: 0003_asset_search
"""
from alembic import op
from sqlalchemy import Column, JSON, String, text

revision = "0004_annotation_revisions"
down_revision = "0003_asset_search"
branch_labels = None
depends_on = None


def _require_empty_history():
    bind = op.get_bind()
    for table in ("annotation_sets", "annotation_revisions", "image_labels", "object_annotations"):
        if bind.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one():
            raise RuntimeError(
                "Existing annotation history requires an explicit reviewed migration; "
                "refusing to invent historical class snapshots"
            )


def upgrade():
    _require_empty_history()
    # Nullable additive columns avoid rebuilding referenced SQLite tables.
    # New application writes require a snapshot and logical object key.
    op.add_column("annotation_revisions", Column("classes_snapshot", JSON))
    op.add_column("annotation_revisions", Column("operation_id", String(36)))
    op.add_column("object_annotations", Column("object_key", String(36)))
    op.create_index("ux_annotation_operation", "annotation_revisions",
                    ["set_id", "operation_id"], unique=True)
    op.create_index("ux_annotation_object_key", "object_annotations",
                    ["revision_id", "object_key"], unique=True)
    op.create_index("ix_annotation_label_class", "image_labels", ["class_id", "revision_id"])
    op.create_index("ix_annotation_object_class", "object_annotations", ["class_id", "revision_id"])


def downgrade():
    _require_empty_history()
    op.drop_index("ix_annotation_object_class", table_name="object_annotations")
    op.drop_index("ix_annotation_label_class", table_name="image_labels")
    op.drop_index("ux_annotation_object_key", table_name="object_annotations")
    op.drop_index("ux_annotation_operation", table_name="annotation_revisions")
    # Native DROP COLUMN (SQLite >=3.35) avoids recreating referenced tables.
    op.drop_column("object_annotations", "object_key")
    op.drop_column("annotation_revisions", "operation_id")
    op.drop_column("annotation_revisions", "classes_snapshot")
