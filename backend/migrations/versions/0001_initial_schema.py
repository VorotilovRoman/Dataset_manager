"""Initial schema (18 business/technical tables).

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-16

All definitions live in SQLAlchemy metadata to keep initial SQLite/PostgreSQL
schemas identical. Subsequent changes MUST use explicit Alembic migrations.
"""
from alembic import op
from app.storage.sql.models import metadata

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.drop_all(bind=op.get_bind(), checkfirst=True)
