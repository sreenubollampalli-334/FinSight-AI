from ipaddress import ip_address
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import require_admin
from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models import Company, Filing, IngestionJob
from app.models.enums import FilingStatus, FormType, IngestionStatus
from app.schemas.documents import (
    CompanyResponse, FilingDetailResponse, FilingDiscoveryResponse, FilingResponse, IngestionRequest, JobResponse,
)
from app.services.companies import SUPPORTED_COMPANIES, get_company
from app.services.dependencies import get_ingestion_service
from app.services.ingestion import IngestionService

router = APIRouter(prefix="/api", tags=["financial documents"])


def require_local_ingestion(request: Request, settings: Settings = Depends(get_settings)):
    try:
        local = request.client is not None and ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    if not (settings.app_env.lower() == "development" and settings.ingestion_enabled and local):
        raise AppError(403, "INGESTION_DISABLED", "Ingestion is enabled only for local development")


@router.get("/companies", response_model=list[CompanyResponse])
def companies(db: Session = Depends(get_db)):
    ciks = [company.cik for company in SUPPORTED_COMPANIES]
    return db.scalars(select(Company).where(Company.cik.in_(ciks)).order_by(Company.ticker)).all()


@router.get("/companies/{ticker}", response_model=CompanyResponse)
def company(ticker: str, db: Session = Depends(get_db)):
    return get_company(db, ticker)


@router.get("/companies/{ticker}/filings", response_model=list[FilingDiscoveryResponse])
def discover_filings(
    ticker: str, form_type: FormType = FormType.TEN_K, limit: int = Query(2, ge=1, le=20),
    db: Session = Depends(get_db), service: IngestionService = Depends(get_ingestion_service),
):
    company = get_company(db, ticker)
    return service.sec.discover(company.cik, form_type, limit)


@router.get("/documents", response_model=list[FilingResponse])
def list_documents(
    ticker: str | None = None, status: FilingStatus | None = None,
    limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    query = select(Filing)
    if ticker is not None:
        query = query.where(Filing.company_cik == get_company(db, ticker).cik)
    if status is not None:
        query = query.where(Filing.status == status)
    return db.scalars(query.order_by(Filing.filing_date.desc(), Filing.id).limit(limit).offset(offset)).all()


@router.post("/documents/ingest", response_model=JobResponse, status_code=202,
             dependencies=[Depends(require_admin), Depends(require_local_ingestion)])
def ingest_document(
    request: IngestionRequest, background: BackgroundTasks,
    db: Session = Depends(get_db), service: IngestionService = Depends(get_ingestion_service),
):
    company = get_company(db, request.ticker)
    matches = service.sec.discover(company.cik, request.form_type, 1, request.accession_number)
    if not matches:
        raise AppError(404, "FILING_NOT_FOUND", "No matching filing was found")
    job = service.queue(db, company, matches[0])
    response = JobResponse.model_validate(job)
    if job.status == IngestionStatus.QUEUED:
        background.add_task(service.run, job.id)
    return response


@router.get("/ingestion/{job_id}", response_model=JobResponse, dependencies=[Depends(require_admin)])
def ingestion_progress(job_id: UUID, db: Session = Depends(get_db)):
    job = db.get(IngestionJob, str(job_id))
    if job is None:
        raise AppError(404, "INGESTION_NOT_FOUND", "Ingestion job was not found")
    return job


@router.get("/documents/{filing_id}", response_model=FilingDetailResponse, dependencies=[Depends(require_admin)])
def document_details(filing_id: UUID, db: Session = Depends(get_db)):
    filing = db.scalar(select(Filing).where(Filing.id == str(filing_id)).options(selectinload(Filing.ingestion_jobs)))
    if filing is None:
        raise AppError(404, "DOCUMENT_NOT_FOUND", "Document was not found")
    return filing
