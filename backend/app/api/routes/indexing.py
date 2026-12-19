from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import require_admin
from app.database.session import get_db
from app.rag.dependencies import AIService, get_ai_service, require_local_ai
from app.schemas.rag import IndexStatus, IndexSummary

router = APIRouter(prefix="/api/indexing", tags=["vector indexing"], dependencies=[Depends(require_admin), Depends(require_local_ai)])


@router.post("/filings/{filing_id}", response_model=IndexSummary)
def index_filing(filing_id: UUID, db: Session = Depends(get_db), ai: AIService = Depends(get_ai_service)):
    return ai.indexer.index_filing(db, str(filing_id))


@router.get("/status", response_model=IndexStatus)
def indexing_status(ai: AIService = Depends(get_ai_service)):
    return ai.store.status()
