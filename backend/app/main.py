from contextlib import asynccontextmanager
from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool
from app.api.routes.auth import router as auth_router
from app.api.routes.workspace import router as workspace_router
from app.services.research_service import get_research_service
import logging
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.api.routes.health import APP_VERSION, router
from app.api.routes.documents import router as documents_router
from app.api.routes.indexing import router as indexing_router
from app.api.routes.search import router as search_router
from app.api.routes.rag import router as rag_router
from app.api.routes.financial import router as financial_router
from app.api.routes.research import router as research_router
from app.api.routes.reports import router as reports_router
from app.config import get_settings
from app.core.exceptions import (
    AppError, app_error_handler, database_error_handler, http_error_handler,
    validation_error_handler,
)
from app.core.request_limits import RequestSizeLimit
from app.core.logging import RequestLoggingMiddleware, UnexpectedErrorMiddleware, configure_logging

settings = get_settings()
configure_logging(settings.log_level)

@asynccontextmanager
async def lifespan(app):
    service = app.dependency_overrides.get(get_research_service, get_research_service)()
    try:
        await run_in_threadpool(service.recover_interrupted)
    except SQLAlchemyError:
        service.ready = False
        logging.getLogger("finsight").warning("Research recovery unavailable; research submission disabled")
    try:
        yield
    finally:
        await run_in_threadpool(service.shutdown)
        get_research_service.cache_clear()


app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    description="Multi-Agent Financial Research Assistant",
    version=APP_VERSION,
)

app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(HTTPException, http_error_handler)
app.add_exception_handler(SQLAlchemyError, database_error_handler)
app.add_middleware(UnexpectedErrorMiddleware)
app.add_middleware(RequestSizeLimit, limit=settings.max_request_bytes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(RequestLoggingMiddleware)
app.include_router(router)
app.include_router(documents_router)
app.include_router(indexing_router)
app.include_router(search_router)
app.include_router(rag_router)
app.include_router(financial_router)
app.include_router(auth_router)
app.include_router(workspace_router)
app.include_router(research_router)
app.include_router(reports_router)
