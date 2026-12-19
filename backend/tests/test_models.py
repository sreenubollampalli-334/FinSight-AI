from datetime import date, datetime
from importlib import import_module

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from app.database.base import Base
from app.models import Company, Feedback, Filing, IngestionJob, Report, ResearchEvent, ResearchJob, User
from app.models.enums import FormType, ResearchStatus


@pytest.fixture
def db():
    # In-memory SQLite checks relational constraints without touching MySQL.
    engine = create_engine("sqlite://")
    migration = import_module("migrations.versions.0001_backend_foundation")
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def research(db):
    user = User(email="test@example.test", full_name="Test User", password_hash="test-hash")
    job = ResearchJob(user=user, question="Example question")
    db.add(job)
    db.commit()
    return job


def test_metadata_mysql_compatible():
    assert set(Base.metadata.tables) == {
        "users", "companies", "filings", "ingestion_jobs", "research_jobs",
        "reports", "research_events", "feedback",
    }
    ddl = {name: str(CreateTable(table).compile(dialect=mysql.dialect()))
           for name, table in Base.metadata.tables.items()}
    assert "CHAR(10)" in ddl["companies"]
    assert "JSON" in ddl["research_jobs"] and "JSON" in ddl["reports"] and "JSON" in ddl["research_events"]
    assert all("ON DELETE RESTRICT" in ddl[name] for name in ddl if name not in {"users", "companies"})
    assert "ENUM('queued','running','completed','partial','failed','cancelled')" in ddl["research_jobs"]


def test_defaults_and_cik(db, research):
    company = Company(cik="0000320193", ticker="AAPL", name="Example")
    db.add(company)
    db.commit()
    assert db.get(Company, "0000320193").cik == "0000320193"
    assert research.status == ResearchStatus.QUEUED
    assert research.filters == {}
    assert len(research.id) == 36
    assert isinstance(research.created_at, datetime) and research.created_at.tzinfo is None


def test_unique_email(db, research):
    db.add(User(email=research.user.email, full_name="Duplicate", password_hash="hash"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_unique_ticker(db):
    db.add_all([Company(cik="0000000001", ticker="TEST", name="One"),
                Company(cik="0000000002", ticker="TEST", name="Two")])
    with pytest.raises(IntegrityError):
        db.flush()


def test_unique_accession_number(db):
    company = Company(cik="0000000001", ticker="TEST", name="Example")
    for form in (FormType.TEN_K, FormType.TEN_Q):
        db.add(Filing(
            company=company, accession_number="0000000001-26-000001",
            form_type=form, fiscal_year=2026, filing_date=date(2026, 1, 1),
            source_url="https://example.test/filing",
        ))
    with pytest.raises(IntegrityError):
        db.flush()


def test_ingestion_attempts_cannot_be_negative(db):
    company = Company(cik="0000000001", ticker="TEST", name="Example")
    filing = Filing(
        company=company, accession_number="0000000001-26-000001",
        form_type=FormType.TEN_K, fiscal_year=2026, filing_date=date(2026, 1, 1),
        source_url="https://example.test/filing",
    )
    db.add(IngestionJob(filing=filing, attempts=-1))
    with pytest.raises(IntegrityError):
        db.flush()


def test_one_report_per_research(db, research):
    for _ in range(2):
        db.add(Report(research_id=research.id, report_data={}, model_id="test", schema_version="1"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_event_sequence_unique(db, research):
    for _ in range(2):
        db.add(ResearchEvent(research_id=research.id, sequence=1, event_type="test", payload={}))
    with pytest.raises(IntegrityError):
        db.flush()


@pytest.mark.parametrize("rating", [0, 6])
def test_invalid_feedback_rating(db, research, rating):
    db.add(Feedback(user_id=research.user_id, research_id=research.id, rating=rating))
    with pytest.raises(IntegrityError):
        db.flush()


def test_valid_feedback_rating(db, research):
    db.add(Feedback(user_id=research.user_id, research_id=research.id, rating=5))
    db.commit()
    assert db.query(Feedback).one().rating == 5


def test_restrict_parent_delete(db, research):
    db.delete(research.user)
    with pytest.raises(IntegrityError):
        db.flush()
