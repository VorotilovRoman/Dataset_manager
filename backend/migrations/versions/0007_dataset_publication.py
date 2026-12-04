"""Add publication metadata, preserving existing drafts."""
from alembic import op
from sqlalchemy import Column, JSON, text

revision = "0007_dataset_publication"
down_revision = "0006_dataset_split"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().execute(text("SELECT COUNT(*) FROM dataset_versions WHERE state <> 'draft'")).scalar_one():
        raise RuntimeError("Existing published versions require reviewed migration")
    op.add_column("dataset_versions", Column("publication", JSON(none_as_null=True), nullable=True))


def downgrade():
    if op.get_bind().execute(text("SELECT COUNT(*) FROM dataset_versions WHERE state = 'published' OR publication IS NOT NULL")).scalar_one():
        raise RuntimeError("Published datasets exist; refusing lossy downgrade")
    op.drop_column("dataset_versions", "publication")
