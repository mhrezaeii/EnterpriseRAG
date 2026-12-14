"""Add durable queue leasing and retry metadata."""

from alembic import op
import sqlalchemy as sa

revision = "0006_durable_ingestion_queue"
down_revision = "0005_normalized_document"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ingestion_jobs",
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("max_attempts", sa.Integer(), server_default="5", nullable=False),
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("ingestion_jobs", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("ingestion_jobs", sa.Column("locked_by", sa.String(length=128), nullable=True))
    op.execute(
        "UPDATE ingestion_jobs SET status = 'queued' WHERE status = 'processing'"
    )
    op.execute(
        "UPDATE documents SET status = 'queued' WHERE status = 'processing'"
    )
    op.create_check_constraint(
        "ck_ingestion_job_status",
        "ingestion_jobs",
        "status IN ('queued', 'processing', 'completed', 'failed')",
    )
    op.create_check_constraint(
        "ck_ingestion_job_attempts",
        "ingestion_jobs",
        "attempts >= 0 AND max_attempts > 0",
    )
    op.create_index(
        "ix_ingestion_jobs_claim",
        "ingestion_jobs",
        ["status", "available_at", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_ingestion_jobs_claim", table_name="ingestion_jobs")
    op.drop_constraint("ck_ingestion_job_attempts", "ingestion_jobs", type_="check")
    op.drop_constraint("ck_ingestion_job_status", "ingestion_jobs", type_="check")
    op.drop_column("ingestion_jobs", "locked_by")
    op.drop_column("ingestion_jobs", "locked_until")
    op.drop_column("ingestion_jobs", "available_at")
    op.drop_column("ingestion_jobs", "max_attempts")
    op.drop_column("ingestion_jobs", "attempts")
