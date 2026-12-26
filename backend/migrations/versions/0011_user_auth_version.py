"""Add authentication version for user session revocation."""

from alembic import op
import sqlalchemy as sa

revision = "0011_user_auth_version"
down_revision = "0010_audit_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("auth_version", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "auth_version")
