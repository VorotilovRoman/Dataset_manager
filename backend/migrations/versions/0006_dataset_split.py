"""Persist automatic split provenance without changing existing drafts."""
from alembic import op
from sqlalchemy import Column, JSON

revision = "0006_dataset_split"
down_revision = "0005_dataset_catalog"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("dataset_versions", Column("split_provenance", JSON(none_as_null=True), nullable=True))


def downgrade():
    # Do not silently discard reproducibility metadata.
    from sqlalchemy import text
    if op.get_bind().execute(text("SELECT COUNT(*) FROM dataset_versions WHERE split_provenance IS NOT NULL")).scalar_one():
        raise RuntimeError("Automatic split metadata exists; refusing lossy downgrade")
    op.drop_column("dataset_versions", "split_provenance")
