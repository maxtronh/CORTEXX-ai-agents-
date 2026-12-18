"""Add persistent workbench sessions and chat messages."""
from alembic import op
import sqlalchemy as sa

revision = "0005_workbench_sessions"
down_revision = "0004_identity_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workbench_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False, server_default="New chat"),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workbench_sessions_owner_id", "workbench_sessions", ["owner_id"])
    op.create_index("ix_workbench_sessions_project_id", "workbench_sessions", ["project_id"])
    op.create_index("ix_workbench_sessions_owner_updated", "workbench_sessions", ["owner_id", "updated_at"])

    op.create_table(
        "workbench_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("workbench_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workbench_messages_session_id", "workbench_messages", ["session_id"])
    op.create_index("ix_workbench_messages_owner_id", "workbench_messages", ["owner_id"])
    op.create_index("ix_workbench_messages_session_created", "workbench_messages", ["session_id", "created_at"])
    op.create_index("ix_workbench_messages_owner_created", "workbench_messages", ["owner_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_workbench_messages_owner_created", table_name="workbench_messages")
    op.drop_index("ix_workbench_messages_session_created", table_name="workbench_messages")
    op.drop_index("ix_workbench_messages_owner_id", table_name="workbench_messages")
    op.drop_index("ix_workbench_messages_session_id", table_name="workbench_messages")
    op.drop_table("workbench_messages")
    op.drop_index("ix_workbench_sessions_owner_updated", table_name="workbench_sessions")
    op.drop_index("ix_workbench_sessions_project_id", table_name="workbench_sessions")
    op.drop_index("ix_workbench_sessions_owner_id", table_name="workbench_sessions")
    op.drop_table("workbench_sessions")
