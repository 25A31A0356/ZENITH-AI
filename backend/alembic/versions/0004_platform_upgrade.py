"""Add collaboration trace, memory scoping/retention, workflow pause/checkpoint, and productivity items."""
from alembic import op
import sqlalchemy as sa

revision = "0004_platform_upgrade"
down_revision = "0003_workflows"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_tasks") as batch_op:
        batch_op.add_column(
            sa.Column("collaboration_trace", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))
        )

    with op.batch_alter_table("memory_records") as batch_op:
        batch_op.add_column(
            sa.Column("scope", sa.String(length=32), nullable=False, server_default=sa.text("'user'"))
        )
        batch_op.add_column(sa.Column("project_name", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("retention_days", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index("ix_memory_records_scope", ["scope"])

    with op.batch_alter_table("workflow_runs") as batch_op:
        batch_op.add_column(
            sa.Column("checkpoint_state", sa.JSON(), nullable=False, server_default=sa.text("'{}'"))
        )
        batch_op.add_column(sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "productivity_items",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=False),
        sa.Column("project_name", sa.String(length=120), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("action_items", sa.JSON(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_productivity_items_user_id", "productivity_items", ["user_id"])
    op.create_index("ix_productivity_items_item_type", "productivity_items", ["item_type"])


def downgrade() -> None:
    op.drop_index("ix_productivity_items_item_type", table_name="productivity_items")
    op.drop_index("ix_productivity_items_user_id", table_name="productivity_items")
    op.drop_table("productivity_items")

    with op.batch_alter_table("workflow_runs") as batch_op:
        batch_op.drop_column("paused_at")
        batch_op.drop_column("checkpoint_state")

    with op.batch_alter_table("memory_records") as batch_op:
        batch_op.drop_index("ix_memory_records_scope")
        batch_op.drop_column("expires_at")
        batch_op.drop_column("retention_days")
        batch_op.drop_column("project_name")
        batch_op.drop_column("scope")

    with op.batch_alter_table("agent_tasks") as batch_op:
        batch_op.drop_column("collaboration_trace")
