from fastapi import APIRouter, Depends

from app.rag.dependencies import AIService, get_ai_service, require_local_ai
from app.schemas.rag import SearchRequest, SearchResponse

router = APIRouter(prefix="/api", tags=["retrieval"], dependencies=[Depends(require_local_ai)])


@router.post("/search", response_model=SearchResponse)
def search(request: SearchRequest, ai: AIService = Depends(get_ai_service)):
    return ai.search.search(request)
