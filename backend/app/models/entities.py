from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean, CHAR, CheckConstraint, Date, DateTime, Enum, ForeignKey,
    Index, Integer, JSON, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, new_uuid, utc_now
from app.models.enums import FilingStatus, FormType, IngestionStatus, ResearchStatus, UserRole


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, validate_strings=True), default=UserRole.USER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    research_jobs: Mapped[list["ResearchJob"]] = relationship(back_populates="user", passive_deletes="all")
    feedback: Mapped[list["Feedback"]] = relationship(back_populates="user", passive_deletes="all")


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (Index("ix_companies_ticker", "ticker", unique=True),)

    cik: Mapped[str] = mapped_column(CHAR(10), primary_key=True)
    ticker: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    filings: Mapped[list["Filing"]] = relationship(back_populates="company", passive_deletes="all")


class Filing(Base):
    __tablename__ = "filings"
    __table_args__ = (
        Index("ix_filings_company_date", "company_cik", "filing_date"),
        Index("ix_filings_company_form_year", "company_cik", "form_type", "fiscal_year"),
    )

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    company_cik: Mapped[str] = mapped_column(ForeignKey("companies.cik", ondelete="RESTRICT"))
    accession_number: Mapped[str] = mapped_column(String(32), unique=True)
    form_type: Mapped[FormType] = mapped_column(
        Enum(FormType, values_callable=lambda members: [member.value for member in members], validate_strings=True)
    )
    fiscal_year: Mapped[int | None] = mapped_column(Integer)
    filing_date: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    primary_document: Mapped[str | None] = mapped_column(String(255))
    raw_file_path: Mapped[str | None] = mapped_column(Text)
    checksum: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[FilingStatus] = mapped_column(
        Enum(FilingStatus, values_callable=lambda members: [member.value for member in members], validate_strings=True),
        default=FilingStatus.PENDING,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    company: Mapped["Company"] = relationship(back_populates="filings")
    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(back_populates="filing", passive_deletes="all")


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint("attempts >= 0", name="ck_ingestion_jobs_attempts"),
        Index("ix_ingestion_jobs_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    filing_id: Mapped[str] = mapped_column(ForeignKey("filings.id", ondelete="RESTRICT"), index=True)
    status: Mapped[IngestionStatus] = mapped_column(
        Enum(IngestionStatus, values_callable=lambda members: [member.value for member in members], validate_strings=True),
        default=IngestionStatus.QUEUED,
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)

    filing: Mapped["Filing"] = relationship(back_populates="ingestion_jobs")


class ResearchJob(Base):
    __tablename__ = "research_jobs"
    __table_args__ = (
        Index("ix_research_jobs_user_created", "user_id", "created_at"),
        Index("ix_research_jobs_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id", ondelete="RESTRICT"), index=True)
    checkpoint_thread_id: Mapped[str | None] = mapped_column(CHAR(36), unique=True)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime)
    question: Mapped[str] = mapped_column(Text)
    filters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[ResearchStatus] = mapped_column(
        Enum(ResearchStatus, values_callable=lambda members: [member.value for member in members], validate_strings=True),
        default=ResearchStatus.QUEUED,
    )
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)

    user: Mapped["User"] = relationship(back_populates="research_jobs")
    report: Mapped["Report | None"] = relationship(back_populates="research", passive_deletes="all")
    events: Mapped[list["ResearchEvent"]] = relationship(
        back_populates="research", order_by="ResearchEvent.sequence", passive_deletes="all"
    )
    feedback: Mapped[list["Feedback"]] = relationship(back_populates="research", passive_deletes="all")


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    research_id: Mapped[str] = mapped_column(ForeignKey("research_jobs.id", ondelete="RESTRICT"), unique=True)
    report_data: Mapped[dict[str, Any]] = mapped_column(JSON)
    model_id: Mapped[str] = mapped_column(String(255))
    schema_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    research: Mapped["ResearchJob"] = relationship(back_populates="report")


class ResearchEvent(Base):
    __tablename__ = "research_events"
    __table_args__ = (
        UniqueConstraint("research_id", "sequence", name="uq_research_events_sequence"),
        CheckConstraint("sequence >= 0", name="ck_research_events_sequence"),
    )

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    research_id: Mapped[str] = mapped_column(ForeignKey("research_jobs.id", ondelete="RESTRICT"))
    sequence: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(64))
    agent_name: Mapped[str | None] = mapped_column(String(128))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    research: Mapped["ResearchJob"] = relationship(back_populates="events")


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_feedback_rating"),
        Index("ix_feedback_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    research_id: Mapped[str] = mapped_column(ForeignKey("research_jobs.id", ondelete="RESTRICT"), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    updated_at: Mapped[datetime | None] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    user: Mapped["User"] = relationship(back_populates="feedback")
    research: Mapped["ResearchJob"] = relationship(back_populates="feedback")


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_owner_updated", "user_id", "updated_at"),)

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(255))
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (Index("ix_refresh_family", "family_id"),)

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    family_id: Mapped[str] = mapped_column(CHAR(36))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    replaced_by_id: Mapped[str | None] = mapped_column(CHAR(36))


class SavedReport(Base):
    __tablename__ = "saved_reports"
    __table_args__ = (UniqueConstraint("user_id", "report_id", name="uq_saved_report_owner"),)

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
