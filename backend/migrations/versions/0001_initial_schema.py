"""Frozen initial SQL schema, revision 0001_initial.

The DDL below is a snapshot. Do not import current app.storage.sql.models:
future schema changes require a separate numbered Alembic revision.
Revision ID is preserved so existing SQLite/PostgreSQL DBs remain compatible.
"""
from datetime import datetime, timezone

from alembic import op
from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey,
    Integer, JSON, LargeBinary, String, Text, UniqueConstraint,
)

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def id_col() -> Column:
    return Column("id", String(36), primary_key=True)


def created_col() -> Column:
    return Column("created_at", DateTime(timezone=True), nullable=False, default=utc_now)


def updated_col() -> Column:
    return Column("updated_at", DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)



def upgrade() -> None:
    op.create_table(
        "assets",
        id_col(), Column("sha256", String(64), nullable=False, unique=True),
        Column("original_filename", String(500), nullable=False),
        Column("mime_type", String(100), nullable=False),
        Column("byte_size", Integer, nullable=False),
        Column("width", Integer, nullable=False), Column("height", Integer, nullable=False),
        Column("channels", Integer), Column("bit_depth", Integer),
        Column("image_metadata", JSON, nullable=False, default=dict),
        created_col(), Column("deleted_at", DateTime(timezone=True)),
        CheckConstraint("byte_size > 0", name="ck_assets_size_positive"),
        CheckConstraint("width > 0 AND height > 0", name="ck_assets_dimensions_positive"),
    )
    op.create_index("ix_assets_created_at", "assets", ["created_at"], unique=False)
    op.create_table(
        "audit_events",
        id_col(), Column("actor", String(200), nullable=False),
        Column("action", String(100), nullable=False), Column("entity_type", String(100), nullable=False),
        Column("entity_id", String(36), nullable=False), Column("details", JSON, nullable=False, default=dict),
        created_col(),
    )
    op.create_table(
        "domains",
        id_col(), Column("parent_id", String(36), ForeignKey("domains.id")),
        Column("name", String(200), nullable=False),
        Column("slug", String(200), nullable=False, unique=True),
        Column("description", Text),
        created_col(),
    )
    op.create_table(
        "jobs",
        id_col(), Column("kind", String(50), nullable=False),
        Column("state", String(30), nullable=False), Column("progress", Float, nullable=False, default=0),
        Column("result_ref", String(1000)), Column("error_code", String(100)),
        created_col(), Column("finished_at", DateTime(timezone=True)),
    )
    op.create_index("ix_jobs_state_created", "jobs", ["state","created_at"], unique=False)
    op.create_table(
        "storage_probe_records",
        Column("id", String(36), primary_key=True), Column("payload", JSON, nullable=False),
    )
    op.create_table(
        "asset_blobs",
        Column("asset_id", String(36), ForeignKey("assets.id", ondelete="RESTRICT"), primary_key=True),
        Column("data", LargeBinary, nullable=False),
        Column("sha256", String(64), nullable=False),
    )
    op.create_table(
        "asset_previews",
        id_col(), Column("asset_id", String(36), ForeignKey("assets.id"), nullable=False),
        Column("variant", String(40), nullable=False), Column("mime_type", String(100), nullable=False),
        Column("width", Integer, nullable=False), Column("height", Integer, nullable=False),
        Column("data", LargeBinary, nullable=False),
        UniqueConstraint("asset_id", "variant", name="uq_preview_variant"),
    )
    op.create_table(
        "projects",
        id_col(), Column("domain_id", String(36), ForeignKey("domains.id")),
        Column("slug", String(200), nullable=False, unique=True),
        Column("name", String(200), nullable=False), Column("description", Text),
        created_col(), updated_col(), Column("deleted_at", DateTime(timezone=True)),
    )
    op.create_table(
        "storage_probe_blobs",
        Column("id", String(36), ForeignKey("storage_probe_records.id", ondelete="CASCADE"), primary_key=True),
        Column("data", LargeBinary, nullable=False),
    )
    op.create_table(
        "annotation_sets",
        id_col(), Column("project_id", String(36), ForeignKey("projects.id"), nullable=False),
        Column("asset_id", String(36), ForeignKey("assets.id"), nullable=False),
        Column("name", String(200), nullable=False), Column("task_kind", String(40), nullable=False),
        Column("latest_revision_id", String(36)), created_col(), updated_col(),
        UniqueConstraint("project_id", "asset_id", "name", name="uq_annotation_set_name"),
    )
    op.create_index("ix_annotation_sets_project_asset", "annotation_sets", ["project_id","asset_id"], unique=False)
    op.create_table(
        "classes",
        id_col(), Column("project_id", String(36), ForeignKey("projects.id"), nullable=False),
        Column("code", String(100), nullable=False), Column("name", String(200), nullable=False),
        Column("color_hex", String(7), nullable=False), Column("kind", String(20), nullable=False),
        Column("is_active", Boolean, nullable=False, default=True),
        UniqueConstraint("project_id", "code", name="uq_class_project_code"),
        CheckConstraint("kind IN ('image','object','both')", name="ck_class_kind"),
    )
    op.create_table(
        "datasets",
        id_col(), Column("project_id", String(36), ForeignKey("projects.id"), nullable=False),
        Column("name", String(200), nullable=False), Column("description", Text),
        created_col(), updated_col(),
        UniqueConstraint("project_id", "name", name="uq_dataset_project_name"),
    )
    op.create_index("ix_datasets_project", "datasets", ["project_id"], unique=False)
    op.create_table(
        "project_assets",
        Column("project_id", String(36), ForeignKey("projects.id"), primary_key=True),
        Column("asset_id", String(36), ForeignKey("assets.id"), primary_key=True),
        Column("display_name", String(500)), Column("added_at", DateTime(timezone=True), nullable=False, default=utc_now),
    )
    op.create_table(
        "annotation_revisions",
        id_col(), Column("set_id", String(36), ForeignKey("annotation_sets.id"), nullable=False),
        Column("revision_no", Integer, nullable=False),
        Column("parent_revision_id", String(36), ForeignKey("annotation_revisions.id")),
        created_col(), Column("status", String(30), nullable=False, default="saved"),
        UniqueConstraint("set_id", "revision_no", name="uq_revision_per_set"),
    )
    op.create_index("ix_annotation_revisions_set_no", "annotation_revisions", ["set_id","revision_no"], unique=False)
    op.create_table(
        "dataset_versions",
        id_col(), Column("dataset_id", String(36), ForeignKey("datasets.id"), nullable=False),
        Column("version_no", Integer, nullable=False),
        Column("state", String(30), nullable=False, default="draft"),
        Column("classes_snapshot", JSON, nullable=False, default=list),
        created_col(), Column("published_at", DateTime(timezone=True)),
        UniqueConstraint("dataset_id", "version_no", name="uq_dataset_version"),
        CheckConstraint("state IN ('draft','published')", name="ck_dataset_version_state"),
    )
    op.create_index("ix_dataset_versions_dataset_no", "dataset_versions", ["dataset_id","version_no"], unique=False)
    op.create_table(
        "dataset_items",
        Column("version_id", String(36), ForeignKey("dataset_versions.id"), primary_key=True),
        Column("asset_id", String(36), ForeignKey("assets.id"), primary_key=True),
        Column("split", String(20), nullable=False, default="unassigned"),
        Column("annotation_revision_id", String(36), ForeignKey("annotation_revisions.id")),
        CheckConstraint("split IN ('train','val','test','unassigned')", name="ck_dataset_item_split"),
    )
    op.create_index("ix_dataset_items_version_split", "dataset_items", ["version_id","split"], unique=False)
    op.create_index("ix_dataset_items_asset", "dataset_items", ["asset_id"], unique=False)
    op.create_table(
        "image_labels",
        id_col(), Column("revision_id", String(36), ForeignKey("annotation_revisions.id"), nullable=False),
        Column("class_id", String(36), ForeignKey("classes.id"), nullable=False),
        UniqueConstraint("revision_id", "class_id", name="uq_image_label_class"),
    )
    op.create_table(
        "object_annotations",
        id_col(), Column("revision_id", String(36), ForeignKey("annotation_revisions.id"), nullable=False),
        Column("class_id", String(36), ForeignKey("classes.id"), nullable=False),
        Column("kind", String(20), nullable=False, default="bbox"),
        Column("x", Float, nullable=False), Column("y", Float, nullable=False),
        Column("width", Float, nullable=False), Column("height", Float, nullable=False),
        Column("attributes", JSON, nullable=False, default=dict),
        CheckConstraint("width > 0 AND height > 0 AND x >= 0 AND y >= 0", name="ck_bbox_positive"),
    )


def downgrade() -> None:
    op.drop_table("object_annotations")
    op.drop_table("image_labels")
    op.drop_index("ix_dataset_items_asset", table_name="dataset_items")
    op.drop_index("ix_dataset_items_version_split", table_name="dataset_items")
    op.drop_table("dataset_items")
    op.drop_index("ix_dataset_versions_dataset_no", table_name="dataset_versions")
    op.drop_table("dataset_versions")
    op.drop_index("ix_annotation_revisions_set_no", table_name="annotation_revisions")
    op.drop_table("annotation_revisions")
    op.drop_table("project_assets")
    op.drop_index("ix_datasets_project", table_name="datasets")
    op.drop_table("datasets")
    op.drop_table("classes")
    op.drop_index("ix_annotation_sets_project_asset", table_name="annotation_sets")
    op.drop_table("annotation_sets")
    op.drop_table("storage_probe_blobs")
    op.drop_table("projects")
    op.drop_table("asset_previews")
    op.drop_table("asset_blobs")
    op.drop_table("storage_probe_records")
    op.drop_index("ix_jobs_state_created", table_name="jobs")
    op.drop_table("jobs")
    op.drop_table("domains")
    op.drop_table("audit_events")
    op.drop_index("ix_assets_created_at", table_name="assets")
    op.drop_table("assets")
