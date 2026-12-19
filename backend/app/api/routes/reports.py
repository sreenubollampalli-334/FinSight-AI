from uuid import UUID
from fastapi import APIRouter, Depends
from app.auth.dependencies import current_user
from app.schemas.reports import ResearchReport
from app.services.research_service import ResearchService, get_research_service

router = APIRouter(prefix="/api/reports", tags=["research reports"])


@router.get("/{research_id}", response_model=ResearchReport)
def get_report(research_id: UUID, user=Depends(current_user), service: ResearchService = Depends(get_research_service)):
    return service.get_report(str(research_id), user.id)
