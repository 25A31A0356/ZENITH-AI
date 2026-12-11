"""Enable pgvector extension and native vector(256) column on PostgreSQL."""
from alembic import op
from sqlalchemy import text

revision = "0002_pgvector_support"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        op.execute(
            text(
                "ALTER TABLE knowledge_chunks "
                "ADD COLUMN IF NOT EXISTS embedding_pg vector(256)"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            text("ALTER TABLE knowledge_chunks DROP COLUMN IF EXISTS embedding_pg")
        )
