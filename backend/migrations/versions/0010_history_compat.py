"""Preserve historical catalog records without changing active FK/slug semantics."""
from alembic import op
from sqlalchemy import Column, String, JSON, text

revision = "0010_history_compat"
down_revision = "0009_job_blobs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("catalog_history",
                    Column("kind", String(32), primary_key=True),
                    Column("identity", String(80), primary_key=True),
                    Column("document", JSON, nullable=False))
    # No incoming FK references audit_events. Batch mode is portable to SQLite.
    with op.batch_alter_table("audit_events") as batch:
        batch.alter_column("actor", existing_type=String(200), nullable=True)
    # 0009 canonical import reserved this value solely for absent S3 actors.
    op.execute(text("UPDATE audit_events SET actor=NULL WHERE actor='idm:canonical:absent-actor:v1'"))


def downgrade():
    bind=op.get_bind()
    if bind.execute(text("SELECT COUNT(*) FROM catalog_history")).scalar_one():
        raise RuntimeError("Historical catalog records exist; refusing lossy downgrade")
    if bind.execute(text("SELECT COUNT(*) FROM audit_events WHERE actor IS NULL")).scalar_one():
        raise RuntimeError("Absent audit actors exist; refusing lossy downgrade")
    with op.batch_alter_table("audit_events") as batch:
        batch.alter_column("actor", existing_type=String(200), nullable=False)
    op.drop_table("catalog_history")
