"""Allow outbox entries for orphaned objects without a document."""

from alembic import op


revision = "0008_orphan_storage_deletions"
down_revision = "0007_storage_deletion_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("storage_deletions", "document_id", nullable=True)


def downgrade() -> None:
    op.alter_column("storage_deletions", "document_id", nullable=False)
