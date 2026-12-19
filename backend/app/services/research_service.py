from functools import lru_cache
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.base import utc_now
from app.database.session import SessionLocal
from app.models import Report, ResearchEvent, ResearchJob, User
from app.models.enums import ResearchStatus, UserRole
from app.schemas.reports import ResearchReport
from app.schemas.research import ExecutionEvent, ResearchEventsResponse, ResearchJobResponse, ResearchRequest
from app.workflows.context import RunContext
from app.workflows.graph import run_research


def _dev_email(identifier: str) -> str:
    return f"research-dev-{identifier}@example.invalid"


def provision_dev_user(db, settings: Settings, identifier: str | None = None) -> str:
    if settings.app_env.lower() != "development":
        raise AppError(403, "RESEARCH_DISABLED", "Development user provisioning requires local development")
    identifier = str(UUID(identifier)) if identifier else str(uuid4())
    user = db.get(User, identifier)
    if user is not None:
        if user.email != _dev_email(identifier) or user.is_active or user.role != UserRole.USER:
            raise AppError(409, "RESEARCH_USER_CONFLICT", "Existing user is not the dedicated inactive research user")
        return identifier
    db.add(User(id=identifier, email=_dev_email(identifier), full_name="Local research test user",
        password_hash="!disabled-development-only", role=UserRole.USER, is_active=False))
    db.commit()
    return identifier


def _event_row(research_id: str, event: ExecutionEvent, extra=None):
    payload = event.model_dump(mode="json", exclude={"sequence", "event_type", "agent_name", "timestamp"})
    if extra:
        payload.update(extra)
    return ResearchEvent(research_id=research_id, sequence=event.sequence, event_type=event.event_type,
                         agent_name=event.agent_name, payload=payload, created_at=event.timestamp.replace(tzinfo=None))


class ResearchService:
    def __init__(self, settings: Settings, session_factory=SessionLocal, context_factory=RunContext):
        self.settings = settings
        self.session_factory = session_factory
        self.context_factory = context_factory

    def _owner(self, db) -> str:
        if not self.settings.ai_enabled or self.settings.app_env.lower() != "development":
            raise AppError(403, "RESEARCH_DISABLED", "Research is available only in explicitly enabled local development")
        try:
            identifier = str(UUID(self.settings.research_dev_user_id or ""))
        except (ValueError, TypeError):
            raise AppError(503, "RESEARCH_DEV_USER_REQUIRED", "Configure the dedicated inactive local research user") from None
        user = db.get(User, identifier)
        if not user or user.email != _dev_email(identifier) or user.is_active or user.role != UserRole.USER:
            raise AppError(503, "RESEARCH_DEV_USER_INVALID", "Configured user must be the dedicated inactive research user")
        return identifier

    def _persist_event(self, research_id: str, event: ExecutionEvent):
        try:
            with self.session_factory() as db:
                db.add(_event_row(research_id, event))
                db.commit()
        except SQLAlchemyError:
            raise AppError(503, "RESEARCH_PERSISTENCE_FAILED", "Research event could not be persisted") from None

    def execute(self, request: ResearchRequest) -> ResearchJobResponse:
        with self.session_factory() as db:
            owner = self._owner(db)
            job = ResearchJob(user_id=owner, question=request.question,
                filters=request.model_dump(mode="json", exclude={"question"}), status=ResearchStatus.RUNNING,
                started_at=utc_now())
            db.add(job)
            db.commit()
            identifier = job.id
        try:
            ctx = self.context_factory(self.settings, self.session_factory,
                event_sink=lambda event: self._persist_event(identifier, event))
            ctx.event("workflow", "research_started")
            result = run_research(identifier, request, ctx)
            report = result["final_report"]
            final_event = ExecutionEvent(sequence=len(ctx.events), event_type="research_finished", agent_name="workflow",
                timestamp=datetime.now(timezone.utc), statistics=report.execution_statistics,
                final_status=report.status, error_code=(result.get("errors") or [None])[0])
            with self.session_factory() as db:
                job = db.get(ResearchJob, identifier)
                job.status = (ResearchStatus.COMPLETED if report.status == "completed" else ResearchStatus.FAILED
                              if report.status == "failed" else ResearchStatus.PARTIAL)
                job.completed_at = utc_now()
                job.filters = result.get("user_filters", job.filters)
                job.error_code = (result.get("errors") or [None])[0]
                db.add(Report(research_id=identifier, report_data=report.model_dump(mode="json"),
                    model_id=report.model_id or "deterministic", schema_version="1.0"))
                db.add(_event_row(identifier, final_event, {"final_status": report.status}))
                db.commit()
            return self.get_job(identifier)
        except Exception as exc:
            code = exc.code if isinstance(exc, AppError) else "RESEARCH_PERSISTENCE_FAILED" if isinstance(exc, SQLAlchemyError) else "RESEARCH_FAILED"
            try:
                with self.session_factory() as db:
                    job = db.get(ResearchJob, identifier)
                    if job is not None and job.status == ResearchStatus.RUNNING:
                        job.status = ResearchStatus.FAILED
                        job.error_code = code
                        job.completed_at = utc_now()
                        db.commit()
            except SQLAlchemyError:
                pass
            raise AppError(503, code, "Research could not be completed or persisted safely") from None

    def _job(self, db, identifier: str):
        owner = self._owner(db)
        job = db.scalar(select(ResearchJob).where(ResearchJob.id == identifier, ResearchJob.user_id == owner))
        if job is None:
            raise AppError(404, "RESEARCH_NOT_FOUND", "Research job was not found")
        return job

    def get_job(self, identifier: str) -> ResearchJobResponse:
        with self.session_factory() as db:
            job = self._job(db, identifier)
            report = job.report
            progress = db.scalar(select(func.count()).select_from(ResearchEvent).where(ResearchEvent.research_id == identifier))
            return ResearchJobResponse(research_id=job.id, question=job.question, status=report.report_data["status"] if report else job.status.value,
                created_at=job.created_at, started_at=job.started_at, completed_at=job.completed_at, error_code=job.error_code,
                execution_progress=progress, report_available=report is not None)

    def get_events(self, identifier: str) -> ResearchEventsResponse:
        with self.session_factory() as db:
            job = self._job(db, identifier)
            events = [ExecutionEvent(sequence=event.sequence, event_type=event.event_type, agent_name=event.agent_name,
                timestamp=event.created_at, **event.payload) for event in job.events]
            return ResearchEventsResponse(research_id=identifier, events=events)

    def get_report(self, identifier: str) -> ResearchReport:
        with self.session_factory() as db:
            job = self._job(db, identifier)
            if job.report is None:
                raise AppError(404, "REPORT_NOT_AVAILABLE", "Research report is not available")
            return ResearchReport.model_validate(job.report.report_data)


@lru_cache
def get_research_service() -> ResearchService:
    return ResearchService(get_settings())
