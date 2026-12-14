"""Add collection-level membership grants."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_collection_access"
down_revision = "0003_chunks_retrieval"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "collection_grants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("collection_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission", sa.String(16), nullable=False, server_default="read"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "collection_id", "user_id", name="uq_collection_grant_user"),
        sa.CheckConstraint("permission IN ('read', 'write')", name="ck_collection_grant_permission"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "collection_id"],
            ["collections.tenant_id", "collections.id"],
            ondelete="CASCADE",
            name="fk_collection_grant_collection",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            ondelete="CASCADE",
            name="fk_collection_grant_membership",
        ),
    )
    op.create_index("ix_collection_grants_tenant_user", "collection_grants", ["tenant_id", "user_id"])


def downgrade() -> None:
    op.drop_table("collection_grants")
