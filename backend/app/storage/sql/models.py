"""SQL model planned for the MVP; business endpoints arrive in later stages.

Portable SQLAlchemy Core definitions work with both SQLite and PostgreSQL.
UUIDv4 values are stored as canonical 36-character strings on both engines.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey,
    Index, Integer, JSON, LargeBinary, MetaData, String, Table, Text,
    UniqueConstraint,
)

metadata = MetaData()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def id_col() -> Column:
    return Column("id", String(36), primary_key=True)


def created_col() -> Column:
    return Column("created_at", DateTime(timezone=True), nullable=False, default=utc_now)


def updated_col() -> Column:
    return Column("updated_at", DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


domains = Table(
    "domains", metadata,
    id_col(), Column("parent_id", String(36), ForeignKey("domains.id")),
    Column("name", String(200), nullable=False),
    Column("slug", String(200), nullable=False, unique=True),
    Column("description", Text),
    Column("revision", Integer, nullable=False, server_default="1"),
    Column("name_search", String(200)),
    created_col(),
)
projects = Table(
    "projects", metadata,
    id_col(), Column("domain_id", String(36), ForeignKey("domains.id")),
    Column("slug", String(200), nullable=False, unique=True),
    Column("name", String(200), nullable=False), Column("description", Text),
    Column("revision", Integer, nullable=False, server_default="1"),
    Column("name_search", String(200)),
    created_col(), updated_col(), Column("deleted_at", DateTime(timezone=True)),
)
assets = Table(
    "assets", metadata,
    id_col(), Column("sha256", String(64), nullable=False, unique=True),
    Column("original_filename", String(500), nullable=False),
    Column("filename_search", String(500)),
    Column("mime_type", String(100), nullable=False),
    Column("byte_size", Integer, nullable=False),
    Column("width", Integer, nullable=False), Column("height", Integer, nullable=False),
    Column("channels", Integer), Column("bit_depth", Integer),
    Column("image_metadata", JSON, nullable=False, default=dict),
    created_col(), Column("deleted_at", DateTime(timezone=True)),
    CheckConstraint("byte_size > 0", name="ck_assets_size_positive"),
    CheckConstraint("width > 0 AND height > 0", name="ck_assets_dimensions_positive"),
)
asset_blobs = Table(
    "asset_blobs", metadata,
    Column("asset_id", String(36), ForeignKey("assets.id", ondelete="RESTRICT"), primary_key=True),
    Column("data", LargeBinary, nullable=False),
    Column("sha256", String(64), nullable=False),
)
asset_previews = Table(
    "asset_previews", metadata,
    id_col(), Column("asset_id", String(36), ForeignKey("assets.id"), nullable=False),
    Column("variant", String(40), nullable=False), Column("mime_type", String(100), nullable=False),
    Column("width", Integer, nullable=False), Column("height", Integer, nullable=False),
    Column("data", LargeBinary, nullable=False),
    UniqueConstraint("asset_id", "variant", name="uq_preview_variant"),
)
project_assets = Table(
    "project_assets", metadata,
    Column("project_id", String(36), ForeignKey("projects.id"), primary_key=True),
    Column("asset_id", String(36), ForeignKey("assets.id"), primary_key=True),
    Column("display_name", String(500)), Column("display_name_search", String(500)),
    Column("added_at", DateTime(timezone=True), nullable=False, default=utc_now),
)
classes = Table(
    "classes", metadata,
    id_col(), Column("project_id", String(36), ForeignKey("projects.id"), nullable=False),
    Column("code", String(100), nullable=False), Column("name", String(200), nullable=False),
    Column("color_hex", String(7), nullable=False), Column("kind", String(20), nullable=False),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("revision", Integer, nullable=False, server_default="1"),
    Column("name_search", String(200)),
    UniqueConstraint("project_id", "code", name="uq_class_project_code"),
    CheckConstraint("kind IN ('image','object','both')", name="ck_class_kind"),
)
annotation_sets = Table(
    "annotation_sets", metadata,
    id_col(), Column("project_id", String(36), ForeignKey("projects.id"), nullable=False),
    Column("asset_id", String(36), ForeignKey("assets.id"), nullable=False),
    Column("name", String(200), nullable=False), Column("task_kind", String(40), nullable=False),
    Column("latest_revision_id", String(36)), created_col(), updated_col(),
    UniqueConstraint("project_id", "asset_id", "name", name="uq_annotation_set_name"),
)
annotation_revisions = Table(
    "annotation_revisions", metadata,
    id_col(), Column("set_id", String(36), ForeignKey("annotation_sets.id"), nullable=False),
    Column("revision_no", Integer, nullable=False),
    Column("parent_revision_id", String(36), ForeignKey("annotation_revisions.id")),
    created_col(), Column("status", String(30), nullable=False, default="saved"),
    Column("classes_snapshot", JSON),
    Column("operation_id", String(36)),
    UniqueConstraint("set_id", "revision_no", name="uq_revision_per_set"),
)
image_labels = Table(
    "image_labels", metadata,
    id_col(), Column("revision_id", String(36), ForeignKey("annotation_revisions.id"), nullable=False),
    Column("class_id", String(36), ForeignKey("classes.id"), nullable=False),
    UniqueConstraint("revision_id", "class_id", name="uq_image_label_class"),
)
object_annotations = Table(
    "object_annotations", metadata,
    id_col(), Column("revision_id", String(36), ForeignKey("annotation_revisions.id"), nullable=False),
    Column("class_id", String(36), ForeignKey("classes.id"), nullable=False),
    Column("object_key", String(36)),
    Column("kind", String(20), nullable=False, default="bbox"),
    Column("x", Float, nullable=False), Column("y", Float, nullable=False),
    Column("width", Float, nullable=False), Column("height", Float, nullable=False),
    Column("attributes", JSON, nullable=False, default=dict),
    CheckConstraint("width > 0 AND height > 0 AND x >= 0 AND y >= 0", name="ck_bbox_positive"),
)
datasets = Table(
    "datasets", metadata,
    id_col(), Column("project_id", String(36), ForeignKey("projects.id"), nullable=False),
    Column("name", String(200), nullable=False), Column("description", Text),
    Column("name_search", Text, nullable=False),
    Column("revision", Integer, nullable=False, server_default="1"),
    Column("deleted_at", DateTime(timezone=True)),
    created_col(), updated_col(),
    UniqueConstraint("project_id", "name", name="uq_dataset_project_name"),
)
dataset_versions = Table(
    "dataset_versions", metadata,
    id_col(), Column("dataset_id", String(36), ForeignKey("datasets.id"), nullable=False),
    Column("version_no", Integer, nullable=False),
    Column("state", String(30), nullable=False, default="draft"),
    Column("revision", Integer, nullable=False, server_default="1"),
    Column("classes_snapshot", JSON, nullable=False, default=list),
    Column("split_provenance", JSON(none_as_null=True)),
    Column("publication", JSON(none_as_null=True)),
    created_col(), Column("published_at", DateTime(timezone=True)),
    UniqueConstraint("dataset_id", "version_no", name="uq_dataset_version"),
    CheckConstraint("state IN ('draft','published')", name="ck_dataset_version_state"),
)
dataset_items = Table(
    "dataset_items", metadata,
    Column("version_id", String(36), ForeignKey("dataset_versions.id"), primary_key=True),
    Column("asset_id", String(36), ForeignKey("assets.id"), primary_key=True),
    Column("split", String(20), nullable=False, default="unassigned"),
    Column("annotation_revision_id", String(36), ForeignKey("annotation_revisions.id")),
    CheckConstraint("split IN ('train','val','test','unassigned')", name="ck_dataset_item_split"),
)
jobs = Table(
    "jobs", metadata,
    id_col(), Column("kind", String(50), nullable=False),
    Column("state", String(30), nullable=False), Column("progress", Float, nullable=False, default=0),
    Column("result_ref", String(1000)), Column("error_code", String(100)),
    created_col(), Column("finished_at", DateTime(timezone=True)),
    Column("job_revision", BigInteger),
    Column("job_key_sha256", String(64)),
    Column("job_document", JSON(none_as_null=True)),
)
job_blobs = Table(
    "job_blobs", metadata,
    id_col(), Column("document", JSON, nullable=False),
)
job_blob_chunks = Table(
    "job_blob_chunks", metadata,
    Column("blob_id", String(36), ForeignKey("job_blobs.id"), primary_key=True),
    Column("part", Integer, primary_key=True),
    Column("data", LargeBinary, nullable=False),
)
audit_events = Table(
    "audit_events", metadata,
    id_col(), Column("actor", String(200), nullable=True),
    Column("action", String(100), nullable=False), Column("entity_type", String(100), nullable=False),
    Column("entity_id", String(36), nullable=False), Column("details", JSON, nullable=False, default=dict),
    created_col(),
)

# Historical records retain original identity and values outside the active
# FK/slug indexes. They are never used to authorize business operations.
catalog_history = Table(
    "catalog_history", metadata,
    Column("kind", String(32), primary_key=True),
    Column("identity", String(80), primary_key=True),
    Column("document", JSON, nullable=False),
)

# Technical stage-1 read/write probe; not used for production asset storage.
probe_records = Table(
    "storage_probe_records", metadata,
    Column("id", String(36), primary_key=True), Column("payload", JSON, nullable=False),
)
probe_blobs = Table(
    "storage_probe_blobs", metadata,
    Column("id", String(36), ForeignKey("storage_probe_records.id", ondelete="CASCADE"), primary_key=True),
    Column("data", LargeBinary, nullable=False),
)

Index("ix_assets_created_at", assets.c.created_at)
# Stage 3, new additive Alembic revision 0003_asset_search.
Index("ix_assets_filename_search", assets.c.filename_search, assets.c.id)
Index("ix_project_assets_display_search", project_assets.c.project_id,
      project_assets.c.display_name_search, project_assets.c.asset_id)
Index("ix_annotation_sets_project_asset", annotation_sets.c.project_id, annotation_sets.c.asset_id)
Index("ix_annotation_revisions_set_no", annotation_revisions.c.set_id, annotation_revisions.c.revision_no)
Index("ux_annotation_operation", annotation_revisions.c.set_id, annotation_revisions.c.operation_id, unique=True)
Index("ux_annotation_object_key", object_annotations.c.revision_id, object_annotations.c.object_key, unique=True)
Index("ix_annotation_label_class", image_labels.c.class_id, image_labels.c.revision_id)
Index("ix_annotation_object_class", object_annotations.c.class_id, object_annotations.c.revision_id)
Index("ix_datasets_project", datasets.c.project_id)
Index("ix_dataset_versions_dataset_no", dataset_versions.c.dataset_id, dataset_versions.c.version_no)
Index("ix_dataset_items_version_split", dataset_items.c.version_id, dataset_items.c.split)
Index("ix_dataset_items_asset", dataset_items.c.asset_id)
Index("ix_jobs_state_created", jobs.c.state, jobs.c.created_at)
Index("ux_jobs_kind_key", jobs.c.kind, jobs.c.job_key_sha256, unique=True)

# Stage 2 catalog indexes (added by 0002_stage2_catalog, never by 0001).
Index("ix_projects_domain_active_created", projects.c.domain_id, projects.c.deleted_at,
      projects.c.created_at, projects.c.id)
Index("ix_classes_project_active_code", classes.c.project_id, classes.c.is_active,
      classes.c.code)
Index("ix_domains_parent_name", domains.c.parent_id, domains.c.name_search, domains.c.id)

Index("ux_dataset_project_name_search", datasets.c.project_id, datasets.c.name_search, unique=True)
Index("ux_dataset_one_draft", dataset_versions.c.dataset_id, unique=True,
      sqlite_where=dataset_versions.c.state == "draft", postgresql_where=dataset_versions.c.state == "draft")
