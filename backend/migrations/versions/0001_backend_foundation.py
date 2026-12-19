"""Create the eight Phase 1 foundation tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001_backend_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('companies',
        sa.Column('cik', sa.CHAR(length=10), nullable=False),
        sa.Column('ticker', sa.String(length=20), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('cik')
    )
    op.create_index('ix_companies_ticker', 'companies', ['ticker'], unique=True)
    op.create_table('users',
        sa.Column('id', sa.CHAR(length=36), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('role', sa.Enum('USER', 'ADMIN', name='userrole'), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email')
    )
    op.create_table('filings',
        sa.Column('id', sa.CHAR(length=36), nullable=False),
        sa.Column('company_cik', sa.CHAR(length=10), nullable=False),
        sa.Column('accession_number', sa.String(length=32), nullable=False),
        sa.Column('form_type', sa.Enum('10-K', '10-Q', name='formtype'), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('filing_date', sa.Date(), nullable=False),
        sa.Column('period_end', sa.Date(), nullable=True),
        sa.Column('source_url', sa.Text(), nullable=False),
        sa.Column('raw_file_path', sa.Text(), nullable=True),
        sa.Column('checksum', sa.String(length=64), nullable=True),
        sa.Column('status', sa.Enum('pending', 'processing', 'completed', 'failed', name='filingstatus'), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['company_cik'], ['companies.cik'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('accession_number')
    )
    op.create_index('ix_filings_company_date', 'filings', ['company_cik', 'filing_date'], unique=False)
    op.create_index('ix_filings_company_form_year', 'filings', ['company_cik', 'form_type', 'fiscal_year'], unique=False)
    op.create_index(op.f('ix_filings_status'), 'filings', ['status'], unique=False)
    op.create_table('research_jobs',
        sa.Column('id', sa.CHAR(length=36), nullable=False),
        sa.Column('user_id', sa.CHAR(length=36), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('filters', sa.JSON(), nullable=False),
        sa.Column('status', sa.Enum('queued', 'running', 'completed', 'partial', 'failed', 'cancelled', name='researchstatus'), nullable=False),
        sa.Column('error_code', sa.String(length=64), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_research_jobs_status_created', 'research_jobs', ['status', 'created_at'], unique=False)
    op.create_index('ix_research_jobs_user_created', 'research_jobs', ['user_id', 'created_at'], unique=False)
    op.create_table('feedback',
        sa.Column('id', sa.CHAR(length=36), nullable=False),
        sa.Column('user_id', sa.CHAR(length=36), nullable=False),
        sa.Column('research_id', sa.CHAR(length=36), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('rating BETWEEN 1 AND 5', name='ck_feedback_rating'),
        sa.ForeignKeyConstraint(['research_id'], ['research_jobs.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_feedback_research_id'), 'feedback', ['research_id'], unique=False)
    op.create_index('ix_feedback_user_created', 'feedback', ['user_id', 'created_at'], unique=False)
    op.create_table('ingestion_jobs',
        sa.Column('id', sa.CHAR(length=36), nullable=False),
        sa.Column('filing_id', sa.CHAR(length=36), nullable=False),
        sa.Column('status', sa.Enum('queued', 'running', 'completed', 'failed', 'cancelled', name='ingestionstatus'), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('error_code', sa.String(length=64), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.CheckConstraint('attempts >= 0', name='ck_ingestion_jobs_attempts'),
        sa.ForeignKeyConstraint(['filing_id'], ['filings.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_ingestion_jobs_filing_id'), 'ingestion_jobs', ['filing_id'], unique=False)
    op.create_index('ix_ingestion_jobs_status_created', 'ingestion_jobs', ['status', 'created_at'], unique=False)
    op.create_table('reports',
        sa.Column('id', sa.CHAR(length=36), nullable=False),
        sa.Column('research_id', sa.CHAR(length=36), nullable=False),
        sa.Column('report_data', sa.JSON(), nullable=False),
        sa.Column('model_id', sa.String(length=255), nullable=False),
        sa.Column('schema_version', sa.String(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['research_id'], ['research_jobs.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('research_id')
    )
    op.create_table('research_events',
        sa.Column('id', sa.CHAR(length=36), nullable=False),
        sa.Column('research_id', sa.CHAR(length=36), nullable=False),
        sa.Column('sequence', sa.Integer(), nullable=False),
        sa.Column('event_type', sa.String(length=64), nullable=False),
        sa.Column('agent_name', sa.String(length=128), nullable=True),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('sequence >= 0', name='ck_research_events_sequence'),
        sa.ForeignKeyConstraint(['research_id'], ['research_jobs.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('research_id', 'sequence', name='uq_research_events_sequence')
    )


def downgrade() -> None:
    op.drop_table('research_events')
    op.drop_table('reports')
    op.drop_table('ingestion_jobs')
    op.drop_table('feedback')
    op.drop_table('research_jobs')
    op.drop_table('filings')
    op.drop_table('users')
    op.drop_table('companies')
