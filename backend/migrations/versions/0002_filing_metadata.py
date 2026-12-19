"""Allow unknown fiscal years and retain the SEC primary document."""
from alembic import op
import sqlalchemy as sa

revision = "0002_filing_metadata"
down_revision = "0001_backend_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("filings", "fiscal_year", existing_type=sa.Integer(), nullable=True)
    op.add_column("filings", sa.Column("primary_document", sa.String(255), nullable=True))


def downgrade() -> None:
    # A downgrade could otherwise discard primary document metadata or fail on NULL fiscal years.
    raise RuntimeError("This migration requires manual data review before downgrade")
