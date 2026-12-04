"""Add managed job metadata. Legacy rows are retained unchanged and unbound."""
from alembic import op
from sqlalchemy import BigInteger, Column, JSON, String, text

revision = "0008_durable_jobs"
down_revision = "0007_dataset_publication"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("jobs", Column("job_revision", BigInteger, nullable=True))
    op.add_column("jobs", Column("job_key_sha256", String(64), nullable=True))
    op.add_column("jobs", Column("job_document", JSON(none_as_null=True), nullable=True))
    op.create_index("ux_jobs_kind_key", "jobs", ["kind", "job_key_sha256"], unique=True)


def downgrade():
    if op.get_bind().execute(text("SELECT COUNT(*) FROM jobs WHERE job_document IS NOT NULL OR job_revision IS NOT NULL OR job_key_sha256 IS NOT NULL")).scalar_one():
        raise RuntimeError("Managed jobs exist; refusing lossy downgrade")
    op.drop_index("ux_jobs_kind_key", table_name="jobs")
    op.drop_column("jobs", "job_document")
    op.drop_column("jobs", "job_key_sha256")
    op.drop_column("jobs", "job_revision")
