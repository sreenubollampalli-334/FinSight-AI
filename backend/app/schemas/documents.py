from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import FilingStatus, FormType, IngestionStatus
from app.services.sec import ACCESSION_PATTERN


class CompanyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    cik: str
    ticker: str
    name: str


class FilingDiscoveryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    company_cik: str
    accession_number: str
    form_type: FormType
    fiscal_year: int | None
    filing_date: date
    period_end: date | None
    primary_document: str
    source_url: str


class FilingResponse(FilingDiscoveryResponse):
    id: str
    primary_document: str | None
    status: FilingStatus
    raw_file_path: str | None
    checksum: str | None
    created_at: datetime
    updated_at: datetime


class IngestionRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.-]+$")
    form_type: FormType = FormType.TEN_K
    accession_number: str | None = Field(default=None, pattern=f"^{ACCESSION_PATTERN}$")


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    filing_id: str
    status: IngestionStatus
    attempts: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class FilingDetailResponse(FilingResponse):
    ingestion_jobs: list[JobResponse]
