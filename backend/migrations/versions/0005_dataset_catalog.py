"""Stage 5 dataset catalog metadata; additive, no legacy data loss."""
from alembic import op
from sqlalchemy import Column, DateTime, Integer, Text, text

revision = "0005_dataset_catalog"
down_revision = "0004_annotation_revisions"
branch_labels = None
depends_on = None


def _require_empty_datasets():
    for table in ("datasets", "dataset_versions", "dataset_items"):
        if op.get_bind().execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one():
            raise RuntimeError("Existing datasets require a reviewed migration; refusing data loss")


def upgrade():
    _require_empty_datasets()
    op.add_column("datasets", Column("name_search", Text, nullable=False))
    op.add_column("datasets", Column("revision", Integer, nullable=False, server_default="1"))
    op.add_column("datasets", Column("deleted_at", DateTime(timezone=True)))
    op.add_column("dataset_versions", Column("revision", Integer, nullable=False, server_default="1"))
    op.create_index("ux_dataset_project_name_search", "datasets", ["project_id", "name_search"], unique=True)
    op.create_index("ux_dataset_one_draft", "dataset_versions", ["dataset_id"], unique=True,
                    sqlite_where=text("state = 'draft'"), postgresql_where=text("state = 'draft'"))


def downgrade():
    _require_empty_datasets()
    op.drop_index("ux_dataset_one_draft", table_name="dataset_versions")
    op.drop_index("ux_dataset_project_name_search", table_name="datasets")
    op.drop_column("dataset_versions", "revision")
    op.drop_column("datasets", "deleted_at")
    op.drop_column("datasets", "revision")
    op.drop_column("datasets", "name_search")
