"""Add chunked job binary storage without altering existing records."""
from alembic import op
from sqlalchemy import Column, ForeignKey, Integer, JSON, LargeBinary, String, text

revision = "0009_job_blobs"
down_revision = "0008_durable_jobs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("job_blobs",
                    Column("id", String(36), primary_key=True),
                    Column("document", JSON, nullable=False))
    op.create_table("job_blob_chunks",
                    Column("blob_id", String(36), ForeignKey("job_blobs.id"), primary_key=True),
                    Column("part", Integer, primary_key=True),
                    Column("data", LargeBinary, nullable=False))


def downgrade():
    if op.get_bind().execute(text("SELECT COUNT(*) FROM job_blobs")).scalar_one():
        raise RuntimeError("Job blobs exist; refusing lossy downgrade")
    op.drop_table("job_blob_chunks")
    op.drop_table("job_blobs")
