"""Add visual Workflow and WorkflowRun tables."""
from alembic import op
from backend.app.db.models import Base, Workflow, WorkflowRun

revision = "0003_workflows"
down_revision = "0002_pgvector_support"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, tables=[Workflow.__table__, WorkflowRun.__table__])


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, tables=[WorkflowRun.__table__, Workflow.__table__])
