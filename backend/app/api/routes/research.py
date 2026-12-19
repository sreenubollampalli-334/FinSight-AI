import asyncio
import json
from datetime import datetime, timezone
from time import monotonic
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.auth.dependencies import current_user
from app.core.exceptions import AppError
from app.schemas.research import ResearchEventsResponse, ResearchJobResponse, ResearchRequest
from app.services.research_service import ResearchService, get_research_service

router = APIRouter(prefix="/api/research", tags=["multi-agent research"])


@router.post("", response_model=ResearchJobResponse, status_code=202)
def create_research(request: ResearchRequest, user=Depends(current_user), service: ResearchService = Depends(get_research_service)):
    return service.submit(request, user.id)


@router.get("/{research_id}", response_model=ResearchJobResponse)
def get_research(research_id: UUID, user=Depends(current_user), service: ResearchService = Depends(get_research_service)):
    return service.get_job(str(research_id), user.id)


@router.get("/{research_id}/events", response_model=ResearchEventsResponse)
def get_events(research_id: UUID, user=Depends(current_user), service: ResearchService = Depends(get_research_service)):
    return service.get_events(str(research_id), user.id)


@router.post("/{research_id}/cancel", response_model=ResearchJobResponse)
def cancel(research_id: UUID, user=Depends(current_user), service: ResearchService = Depends(get_research_service)):
    return service.cancel(str(research_id), user.id)


@router.get("/{research_id}/checkpoint")
def checkpoint(research_id: UUID, user=Depends(current_user), service: ResearchService = Depends(get_research_service)):
    return service.get_checkpoint(str(research_id), user.id)


@router.get("/{research_id}/stream")
async def stream(research_id: UUID, request: Request, last_event_id: str | None = Header(None),
                 user=Depends(current_user), service: ResearchService = Depends(get_research_service)):
    identifier, owner = str(research_id), user.id
    await run_in_threadpool(service.get_job, identifier, owner)
    try:
        cursor = int(last_event_id) if last_event_id is not None else -1
        if cursor < -1:
            raise ValueError
    except ValueError:
        raise AppError(400, "INVALID_EVENT_CURSOR", "Last-Event-ID must be an event sequence") from None

    async def generate():
        nonlocal cursor
        heartbeat = monotonic()
        while not await request.is_disconnected():
            events, terminal = await run_in_threadpool(service.event_batch, identifier, owner, cursor)
            for event in events:
                cursor = event.sequence
                data = {"research_id": identifier, **event.model_dump(mode="json")}
                yield f"id: {cursor}\nevent: {event.event_type}\ndata: {json.dumps(data)}\n\n"
                heartbeat = monotonic()
            if terminal:
                return
            if monotonic() - heartbeat >= service.settings.sse_heartbeat_seconds:
                data = {"research_id": identifier, "sequence": cursor, "event_type": "heartbeat",
                        "agent_name": None, "message": "Research in progress",
                        "timestamp": datetime.now(timezone.utc).isoformat()}
                yield f"event: heartbeat\ndata: {json.dumps(data)}\n\n"
                heartbeat = monotonic()
            await asyncio.sleep(0.25)

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
