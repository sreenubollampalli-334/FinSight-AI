from datetime import date, datetime, time
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select

from app.auth.dependencies import current_user
from app.core.exceptions import AppError
from app.database.base import utc_now
from app.database.session import get_db
from app.models import Conversation, Feedback, Report, ResearchJob, SavedReport
from app.models.enums import ResearchStatus
from app.services.research_service import ACTIVE, owned_conversation, owned_job

router = APIRouter(prefix="/api", tags=["research workspace"])


class Title(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=255)


class FeedbackInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(None, max_length=2000)


def conversation_summary(item):
    return {**{key: getattr(item, key) for key in ("id", "user_id", "title", "archived", "created_at", "updated_at")},
            "status": "archived" if item.archived else "active"}


def feedback_summary(item):
    return {key: getattr(item, key) for key in ("id", "research_id", "rating", "comment", "created_at", "updated_at")}


def history_rows(db, owner, offset, limit, *, conversation=None, question=None, ticker=None, status=None,
                 date_from=None, date_to=None, sort="newest", saved_only=False):
    query = select(ResearchJob, Report.report_data, SavedReport.id).select_from(ResearchJob).outerjoin(Report, Report.research_id == ResearchJob.id).outerjoin(
        SavedReport, and_(SavedReport.report_id == Report.id, SavedReport.user_id == owner)
    ).where(ResearchJob.user_id == owner)
    if conversation:
        query = query.where(ResearchJob.conversation_id == conversation)
    if saved_only:
        query = query.where(SavedReport.id.is_not(None))
    if question:
        query = query.where(ResearchJob.question.contains(question, autoescape=True))
    if ticker:
        query = query.where(or_(ResearchJob.filters["tickers"][0].as_string() == ticker.upper(),
                                ResearchJob.filters["tickers"][1].as_string() == ticker.upper()))
    if status:
        query = query.where(ResearchJob.status == status)
    if date_from:
        query = query.where(ResearchJob.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        query = query.where(ResearchJob.created_at <= datetime.combine(date_to, time.max))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = ResearchJob.created_at.asc() if sort == "oldest" else ResearchJob.created_at.desc()
    rows = db.execute(query.order_by(order, ResearchJob.id).offset(offset).limit(limit))
    items = [{"research_id": job.id, "conversation_id": job.conversation_id, "question": job.question,
              "status": job.status.value, "created_at": job.created_at, "completed_at": job.completed_at,
              "tickers": job.filters.get("tickers", []), "companies": job.filters.get("tickers", []),
              "saved": bookmark is not None,
              "report_available": report is not None,
              "summary": report.get("executive_summary", "")[:600] if report else None}
             for job, report, bookmark in rows]
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@router.get("/history")
@router.get("/research/history", include_in_schema=False)
def history(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
            question: str | None = Query(None, max_length=200), search: str | None = Query(None, max_length=200), ticker: str | None = Query(None, max_length=20),
            status: ResearchStatus | None = None, date_from: date | None = None, date_to: date | None = None,
            sort: str = Query("newest", pattern="^(newest|oldest)$"), user=Depends(current_user), db=Depends(get_db)):
    return history_rows(db, user.id, offset, limit, question=question or search, ticker=ticker, status=status,
                        date_from=date_from, date_to=date_to, sort=sort)


@router.post("/conversations", status_code=201)
def create_conversation(body: Title, user=Depends(current_user), db=Depends(get_db)):
    item = Conversation(user_id=user.id, title=body.title)
    db.add(item)
    db.commit()
    return conversation_summary(item)


@router.get("/conversations")
def conversations(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
                  archived: bool = False, user=Depends(current_user), db=Depends(get_db)):
    query = select(Conversation).where(Conversation.user_id == user.id, Conversation.archived == archived)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(Conversation.updated_at.desc(), Conversation.id).limit(limit).offset(offset))
    return {"items": [conversation_summary(item) for item in items], "total": total, "offset": offset, "limit": limit}


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: UUID, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
                 user=Depends(current_user), db=Depends(get_db)):
    item = owned_conversation(db, str(conversation_id), user.id)
    return {**conversation_summary(item), "history": history_rows(db, user.id, offset, limit, conversation=item.id)}


@router.patch("/conversations/{conversation_id}")
def rename(conversation_id: UUID, body: Title, user=Depends(current_user), db=Depends(get_db)):
    item = owned_conversation(db, str(conversation_id), user.id, True)
    item.title = body.title
    db.commit()
    return conversation_summary(item)


@router.delete("/conversations/{conversation_id}", status_code=204)
def archive(conversation_id: UUID, user=Depends(current_user), db=Depends(get_db)):
    item = owned_conversation(db, str(conversation_id), user.id, True)
    if db.scalar(select(ResearchJob.id).where(ResearchJob.conversation_id == item.id, ResearchJob.status.in_(ACTIVE)).limit(1)):
        raise AppError(409, "CONVERSATION_BUSY", "Conversation already has active research")
    item.archived = True
    db.commit()


@router.get("/reports/saved")
def saved(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
          user=Depends(current_user), db=Depends(get_db)):
    return history_rows(db, user.id, offset, limit, saved_only=True)


@router.post("/reports/{research_id}/save")
def save(research_id: UUID, user=Depends(current_user), db=Depends(get_db)):
    job = owned_job(db, str(research_id), user.id, True)
    if job.status not in {ResearchStatus.COMPLETED, ResearchStatus.PARTIAL} or not job.report:
        raise AppError(409, "REPORT_NOT_SAVEABLE", "A completed or partial report is required")
    item = db.scalar(select(SavedReport).where(SavedReport.user_id == user.id, SavedReport.report_id == job.report.id))
    if not item:
        db.add(SavedReport(user_id=user.id, report_id=job.report.id))
        db.commit()
    return {"research_id": job.id, "saved": True}


@router.delete("/reports/{research_id}/save", status_code=204)
def unsave(research_id: UUID, user=Depends(current_user), db=Depends(get_db)):
    job = owned_job(db, str(research_id), user.id, True)
    if job.report:
        item = db.scalar(select(SavedReport).where(SavedReport.user_id == user.id, SavedReport.report_id == job.report.id))
        if item:
            db.delete(item)
            db.commit()


@router.post("/research/{research_id}/feedback")
def submit_feedback(research_id: UUID, body: FeedbackInput, user=Depends(current_user), db=Depends(get_db)):
    job = owned_job(db, str(research_id), user.id, True)
    if job.status in ACTIVE:
        raise AppError(409, "RESEARCH_NOT_FINISHED", "Research must finish before feedback")
    item = db.scalar(select(Feedback).where(Feedback.user_id == user.id, Feedback.research_id == job.id).order_by(Feedback.created_at).limit(1))
    if not item:
        item = Feedback(user_id=user.id, research_id=job.id, rating=body.rating, comment=body.comment)
        db.add(item)
    else:
        item.rating, item.comment, item.updated_at = body.rating, body.comment, utc_now()
    db.commit()
    return feedback_summary(item)


@router.get("/research/{research_id}/feedback")
def get_feedback(research_id: UUID, user=Depends(current_user), db=Depends(get_db)):
    job = owned_job(db, str(research_id), user.id)
    item = db.scalar(select(Feedback).where(Feedback.user_id == user.id, Feedback.research_id == job.id).order_by(Feedback.created_at).limit(1))
    if not item:
        raise AppError(404, "FEEDBACK_NOT_FOUND", "Feedback was not found")
    return feedback_summary(item)
