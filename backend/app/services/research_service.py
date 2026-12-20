from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import logging
from threading import BoundedSemaphore, Event, Lock
from uuid import uuid4

from sqlalchemy import func, select

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.base import utc_now
from app.database.session import SessionLocal
from app.memory.checkpoints import checkpoint_config, checkpoint_store
from app.memory.conversation import resolve_followup
from app.models import Conversation, Report, ResearchEvent, ResearchJob, SavedReport
from app.models.enums import ResearchStatus
from app.schemas.reports import ResearchReport
from app.schemas.research import ExecutionEvent, ResearchEventsResponse, ResearchJobResponse, ResearchRequest
from app.workflows.context import RunContext
from app.workflows.graph import build_graph, run_research

ACTIVE = {ResearchStatus.QUEUED, ResearchStatus.RUNNING}
START_EVENTS = {"supervisor": "planning_started", "research": "research_started_agent",
                "retrieval": "retrieval_started", "financial": "financial_analysis_started",
                "verification": "verification_started", "report": "report_generation_started"}
END_EVENTS = {"supervisor": "planning_completed", "retrieval": "retrieval_completed",
              "verification": "verification_completed", "report": "report_completed"}


def append_event(db, job, event_type, agent=None, payload=None):
    sequence = db.scalar(select(func.max(ResearchEvent.sequence)).where(ResearchEvent.research_id == job.id))
    data = dict(payload or {})
    data.setdefault("message", event_type.replace("_", " ").capitalize())
    db.add(ResearchEvent(research_id=job.id, sequence=0 if sequence is None else sequence + 1,
                         event_type=event_type, agent_name=agent, payload=data))


def owned_job(db, identifier, owner, lock=False):
    query = select(ResearchJob).where(ResearchJob.id == identifier, ResearchJob.user_id == owner)
    if lock:
        query = query.with_for_update()
    job = db.scalar(query)
    if job is None:
        raise AppError(404, "RESEARCH_NOT_FOUND", "Research job was not found")
    return job


def owned_conversation(db, identifier, owner, lock=False):
    query = select(Conversation).where(Conversation.id == identifier, Conversation.user_id == owner)
    if lock:
        query = query.with_for_update()
    item = db.scalar(query)
    if item is None:
        raise AppError(404, "CONVERSATION_NOT_FOUND", "Conversation was not found")
    return item


class ResearchService:
    def __init__(self, settings: Settings, session_factory=SessionLocal, context_factory=RunContext):
        self.ready = True
        self.settings = settings
        self.session_factory = session_factory
        self.context_factory = context_factory
        self.pool = ThreadPoolExecutor(max_workers=settings.max_concurrent_research_jobs, thread_name_prefix="research")
        self.capacity = BoundedSemaphore(settings.max_pending_research_jobs + settings.max_concurrent_research_jobs)
        self.cancel_signals = {}
        self.lock = Lock()

    def recover_interrupted(self):
        with self.session_factory() as db:
            for job in db.scalars(select(ResearchJob).where(ResearchJob.status.in_(ACTIVE)).with_for_update()):
                job.status = ResearchStatus.FAILED
                job.error_code = "RESEARCH_INTERRUPTED"
                job.completed_at = utc_now()
                append_event(db, job, "research_failed", payload={"error_code": job.error_code, "final_status": "failed"})
            db.commit()

    def shutdown(self):
        with self.lock:
            for signal in self.cancel_signals.values():
                signal.set()
        self.pool.shutdown(wait=True)

    def submit(self, request: ResearchRequest, owner: str):
        if not self.ready:
            raise AppError(503, "RESEARCH_UNAVAILABLE", "Research startup recovery was unavailable")
        if not self.settings.ai_enabled:
            raise AppError(403, "AI_DISABLED", "Research is disabled")
        if not self.capacity.acquire(blocking=False):
            raise AppError(429, "RESEARCH_QUEUE_FULL", "Research queue is full")
        identifier = None
        clarification = None
        try:
            with self.session_factory() as db:
                if request.conversation_id:
                    conversation = owned_conversation(db, str(request.conversation_id), owner, True)
                    if conversation.archived:
                        raise AppError(409, "CONVERSATION_ARCHIVED", "Conversation is archived")
                    if db.scalar(select(ResearchJob.id).where(ResearchJob.conversation_id == conversation.id,
                                                              ResearchJob.status.in_(ACTIVE)).limit(1)):
                        raise AppError(409, "CONVERSATION_BUSY", "Conversation already has an active research job")
                    request, clarification = resolve_followup(db, conversation.id, request, self.settings)
                else:
                    conversation = Conversation(user_id=owner, title=request.question[:255])
                    db.add(conversation)
                    db.flush()
                identifier = str(uuid4())
                job = ResearchJob(id=identifier, user_id=owner, conversation_id=conversation.id,
                                  checkpoint_thread_id=str(uuid4()), question=request.question,
                                  filters=request.model_dump(mode="json", exclude={"question", "conversation_id"}),
                                  status=ResearchStatus.QUEUED)
                db.add(job)
                db.flush()
                conversation.updated_at = utc_now()
                db.commit()
                response = self._response(db, job)
            signal = Event()
            with self.lock:
                self.cancel_signals[identifier] = signal
            try:
                self.pool.submit(self._worker, identifier, request, signal, clarification)
            except RuntimeError:
                with self.session_factory() as db:
                    job = db.scalar(select(ResearchJob).where(ResearchJob.id == identifier).with_for_update())
                    if job.status == ResearchStatus.QUEUED:
                        job.status = ResearchStatus.FAILED
                        job.completed_at = utc_now()
                        job.error_code = "RESEARCH_EXECUTOR_STOPPED"
                        append_event(db, job, "research_failed", payload={"error_code": job.error_code, "final_status": "failed"})
                        db.commit()
                raise AppError(503, "RESEARCH_EXECUTOR_STOPPED", "Research executor is shutting down") from None
            return response
        except Exception:
            self.capacity.release()
            if identifier:
                with self.lock:
                    self.cancel_signals.pop(identifier, None)
            raise

    def _persist_event(self, identifier, event):
        event_type = event.event_type
        if event_type == "node_started":
            event_type = START_EVENTS.get(event.agent_name, event_type)
        elif event_type == "node_completed":
            event_type = END_EVENTS.get(event.agent_name, event_type)
        with self.session_factory() as db:
            job = db.scalar(select(ResearchJob).where(ResearchJob.id == identifier).with_for_update())
            if job.status != ResearchStatus.RUNNING:
                return
            payload = event.model_dump(mode="json", exclude={"sequence", "event_type", "agent_name", "timestamp", "message"})
            append_event(db, job, event_type, event.agent_name, payload)
            db.commit()

    def _worker(self, identifier, request, signal, clarification=None):
        try:
            with self.session_factory() as db:
                job = db.scalar(select(ResearchJob).where(ResearchJob.id == identifier).with_for_update())
                if job.status != ResearchStatus.QUEUED:
                    return
                job.status = ResearchStatus.RUNNING
                job.started_at = utc_now()
                thread_id = job.checkpoint_thread_id
                append_event(db, job, "research_started", "workflow")
                db.commit()
            ctx = self.context_factory(self.settings, self.session_factory,
                                       event_sink=lambda event: self._persist_event(identifier, event))
            ctx.cancelled = signal.is_set
            with checkpoint_store(self.settings.checkpoint_db_path) as saver:
                result = run_research(identifier, request, ctx, saver, thread_id, clarification=clarification)
            report = result["final_report"]
            with self.session_factory() as db:
                job = db.scalar(select(ResearchJob).where(ResearchJob.id == identifier).with_for_update())
                cancelled = signal.is_set() or job.cancel_requested_at is not None
                if cancelled:
                    report = report.model_copy(update={"status": "cancelled"})
                job.status = ResearchStatus(report.status)
                job.completed_at = utc_now()
                job.error_code = "RESEARCH_CANCELLED" if cancelled else (result.get("errors") or [None])[0]
                job.filters = {**result.get("user_filters", job.filters), "tickers": report.companies}
                db.add(Report(research_id=identifier, report_data=report.model_dump(mode="json"),
                              model_id=report.model_id or "deterministic", schema_version="1.0"))
                event_type = ("research_cancelled" if cancelled else "research_failed" if report.status == "failed"
                              else "research_completed")
                append_event(db, job, event_type, "workflow", {"final_status": job.status.value,
                             "statistics": report.execution_statistics.model_dump(), "error_code": job.error_code})
                db.commit()
        except Exception as exc:
            logging.getLogger("finsight").warning("research_execution_failed category=%s", type(exc).__name__)
            code = exc.code if isinstance(exc, AppError) else "RESEARCH_FAILED"
            with self.session_factory() as db:
                job = db.scalar(select(ResearchJob).where(ResearchJob.id == identifier).with_for_update())
                if job and job.status in ACTIVE:
                    cancelled = signal.is_set() or job.cancel_requested_at is not None
                    job.status = ResearchStatus.CANCELLED if cancelled else ResearchStatus.FAILED
                    job.error_code = "RESEARCH_CANCELLED" if cancelled else code
                    job.completed_at = utc_now()
                    append_event(db, job, "research_cancelled" if cancelled else "research_failed",
                                 payload={"error_code": job.error_code, "final_status": job.status.value})
                    db.commit()
        finally:
            with self.lock:
                self.cancel_signals.pop(identifier, None)
            self.capacity.release()

    def cancel(self, identifier, owner):
        with self.session_factory() as db:
            job = owned_job(db, identifier, owner, True)
            if job.status not in ACTIVE:
                return self._response(db, job)
            job.cancel_requested_at = utc_now()
            if job.status == ResearchStatus.QUEUED:
                job.status = ResearchStatus.CANCELLED
                job.completed_at = utc_now()
                append_event(db, job, "research_cancelled", payload={"final_status": "cancelled"})
            db.commit()
            with self.lock:
                signal = self.cancel_signals.get(identifier)
                if signal:
                    signal.set()
            return self._response(db, job)

    def _response(self, db, job):
        progress = db.scalar(select(func.count()).select_from(ResearchEvent).where(ResearchEvent.research_id == job.id))
        report = job.report
        saved = report is not None and db.scalar(select(SavedReport.id).where(
            SavedReport.report_id == report.id, SavedReport.user_id == job.user_id)) is not None
        return ResearchJobResponse(research_id=job.id, question=job.question, status=job.status.value,
            created_at=job.created_at, started_at=job.started_at, completed_at=job.completed_at, error_code=job.error_code,
            execution_progress=progress, report_available=report is not None, conversation_id=job.conversation_id, saved=saved)

    def get_job(self, identifier, owner):
        with self.session_factory() as db:
            return self._response(db, owned_job(db, identifier, owner))

    def event_batch(self, identifier, owner, after=-1):
        with self.session_factory() as db:
            job = owned_job(db, identifier, owner)
            rows = db.scalars(select(ResearchEvent).where(ResearchEvent.research_id == identifier,
                             ResearchEvent.sequence > after).order_by(ResearchEvent.sequence)).all()
            events = [ExecutionEvent(sequence=row.sequence, event_type=row.event_type, agent_name=row.agent_name,
                                     timestamp=row.created_at, **row.payload) for row in rows]
            return events, job.status not in ACTIVE

    def get_events(self, identifier, owner):
        events, _ = self.event_batch(identifier, owner)
        return ResearchEventsResponse(research_id=identifier, events=events)

    def get_report(self, identifier, owner):
        with self.session_factory() as db:
            job = owned_job(db, identifier, owner)
            if not job.report:
                raise AppError(404, "REPORT_NOT_AVAILABLE", "Research report is not available")
            return ResearchReport.model_validate(job.report.report_data)

    def get_checkpoint(self, identifier, owner):
        with self.session_factory() as db:
            thread_id = owned_job(db, identifier, owner).checkpoint_thread_id
        if not thread_id or not self.settings.checkpoint_db_path.exists():
            raise AppError(404, "CHECKPOINT_NOT_FOUND", "Checkpoint is not available")
        with checkpoint_store(self.settings.checkpoint_db_path) as saver:
            graph = build_graph(self.context_factory(self.settings, self.session_factory), saver)
            snapshot = graph.get_state(checkpoint_config(thread_id))
            if not snapshot.values:
                raise AppError(404, "CHECKPOINT_NOT_FOUND", "Checkpoint is not available")
            return {"research_id": identifier, "thread_id": thread_id, "next_nodes": list(snapshot.next),
                    "status": snapshot.values.get("status"), "created_at": snapshot.created_at}


@lru_cache
def get_research_service() -> ResearchService:
    return ResearchService(get_settings())
