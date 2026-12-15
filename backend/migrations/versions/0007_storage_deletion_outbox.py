"""Add durable storage deletion outbox."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007_storage_deletion_outbox"
down_revision = "0006_durable_ingestion_queue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "storage_deletions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=128), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('queued', 'processing', 'completed')", name="ck_storage_deletion_status"),
        sa.CheckConstraint("attempts >= 0", name="ck_storage_deletion_attempts"),
        sa.UniqueConstraint("tenant_id", "storage_key", name="uq_storage_deletion_key"),
    )
    op.create_index(
        "ix_storage_deletions_claim",
        "storage_deletions",
        ["status", "available_at", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_storage_deletions_claim", table_name="storage_deletions")
    op.drop_table("storage_deletions")
