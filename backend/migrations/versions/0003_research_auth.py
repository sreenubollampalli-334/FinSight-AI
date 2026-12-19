"""Add authenticated conversations, bookmarks, refresh tokens and job lifecycle."""
from alembic import op
import sqlalchemy as sa

revision = "0003_research_auth"
down_revision = "0002_filing_metadata"
branch_labels = None
depends_on = None


def upgrade():
    from app.models.entities import Conversation, RefreshToken, SavedReport
    bind = op.get_bind()
    for model in (Conversation, RefreshToken, SavedReport):
        model.__table__.create(bind)
    op.add_column("research_jobs", sa.Column("conversation_id", sa.CHAR(36), nullable=True))
    op.create_foreign_key("fk_research_conversation", "research_jobs", "conversations", ["conversation_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_research_jobs_conversation_id", "research_jobs", ["conversation_id"])
    op.add_column("research_jobs", sa.Column("checkpoint_thread_id", sa.CHAR(36), nullable=True))
    op.create_unique_constraint("uq_research_checkpoint", "research_jobs", ["checkpoint_thread_id"])
    op.add_column("research_jobs", sa.Column("cancel_requested_at", sa.DateTime(), nullable=True))
    op.add_column("feedback", sa.Column("updated_at", sa.DateTime(), nullable=True))
    op.alter_column("research_jobs", "status", existing_type=sa.Enum("queued", "running", "completed", "partial", "failed", "cancelled"),
                    type_=sa.Enum("queued", "running", "completed", "partial", "failed", "cancelled", "insufficient_evidence", "clarification_required"), existing_nullable=False)


def downgrade():
    raise RuntimeError("Manual data review is required before downgrading user research and authentication.")
