from uuid import UUID

from fastapi import APIRouter, Depends

from app.rag.dependencies import require_local_ai
from app.schemas.research import ResearchEventsResponse, ResearchJobResponse, ResearchRequest
from app.services.research_service import ResearchService, get_research_service

router = APIRouter(prefix="/api/research", tags=["multi-agent research"], dependencies=[Depends(require_local_ai)])


@router.post("", response_model=ResearchJobResponse, status_code=201)
def create_research(request: ResearchRequest, service: ResearchService = Depends(get_research_service)):
    return service.execute(request)


@router.get("/{research_id}", response_model=ResearchJobResponse)
def get_research(research_id: UUID, service: ResearchService = Depends(get_research_service)):
    return service.get_job(str(research_id))


@router.get("/{research_id}/events", response_model=ResearchEventsResponse)
def get_events(research_id: UUID, service: ResearchService = Depends(get_research_service)):
    return service.get_events(str(research_id))
