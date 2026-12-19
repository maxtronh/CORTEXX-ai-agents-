"""Add persistent user-owned artifact metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0006_artifacts"
down_revision = "0005_workbench_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "artifacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(240), nullable=False),
        sa.Column("media_type", sa.String(160), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_key", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_artifacts_owner_created", "artifacts", ["owner_id", "created_at"])
    op.create_index("ix_artifacts_project_created", "artifacts", ["project_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_artifacts_project_created", table_name="artifacts")
    op.drop_index("ix_artifacts_owner_created", table_name="artifacts")
    op.drop_table("artifacts")
