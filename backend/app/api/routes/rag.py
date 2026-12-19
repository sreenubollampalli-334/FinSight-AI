from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.rag.dependencies import AIService, get_ai_service, require_local_ai
from app.schemas.rag import RagRequest, RagResponse

router = APIRouter(prefix="/api/rag", tags=["financial research"], dependencies=[Depends(require_local_ai)])


@router.post("/query", response_model=RagResponse)
def rag_query(request: RagRequest, db: Session = Depends(get_db), ai: AIService = Depends(get_ai_service)):
    return ai.rag.query(db, request)
