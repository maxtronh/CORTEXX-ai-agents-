"""Add durable retry scheduling for queued jobs."""
from alembic import op
import sqlalchemy as sa

revision = "0003_job_retry_schedule"
down_revision = "0002_durable_job_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("dead_letter_published_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_jobs_status_next_attempt", "jobs", ["status", "next_attempt_at"])


def downgrade() -> None:
    op.drop_index("ix_jobs_status_next_attempt", table_name="jobs")
    op.drop_column("jobs", "dead_letter_published_at")
    op.drop_column("jobs", "next_attempt_at")
