from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import FormType
from app.schemas.financial import CalculationResult, FactResult

QueryText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
RetrievalMode = Literal["semantic", "keyword", "hybrid"]


class RetrievalFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str | None = Field(default=None, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.-]+$")
    company_cik: str | None = Field(default=None, pattern=r"^[0-9]{1,10}$")
    fiscal_year: int | None = Field(default=None, ge=1900, le=2100)
    form_type: FormType | None = None
    section: str | None = Field(default=None, min_length=1, max_length=100)
    accession_number: str | None = Field(default=None, pattern=r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")
    period_end: date | None = None


class SearchRequest(RetrievalFilters):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "query": "What are Apple's major risk factors?",
        "ticker": "AAPL",
        "fiscal_year": 2026,
        "retrieval_mode": "hybrid",
        "top_k": 5,
    }]})
    query: QueryText
    retrieval_mode: RetrievalMode = "hybrid"
    top_k: int | None = Field(default=None, ge=1, le=12)


class RagRequest(RetrievalFilters):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "question": "What are Apple's major risk factors?",
        "ticker": "AAPL",
        "fiscal_year": 2026,
        "retrieval_mode": "hybrid",
        "top_k": 5,
    }]})
    question: QueryText
    retrieval_mode: RetrievalMode = "hybrid"
    top_k: int | None = Field(default=None, ge=1, le=12)


class StoredChunk(BaseModel):
    chunk_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    ticker: str
    company_cik: str = Field(pattern=r"^[0-9]{10}$")
    accession_number: str = Field(pattern=r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")
    form_type: FormType
    filing_date: date
    fiscal_year: int | None
    period_end: date | None
    section: str = Field(min_length=1, max_length=100)
    source_url: str
    text: str = Field(min_length=1, max_length=50000)
    content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    kind: str = "text"


class Evidence(BaseModel):
    evidence_id: str
    chunk_id: str
    ticker: str
    company_cik: str
    accession_number: str
    form_type: FormType
    filing_date: date
    fiscal_year: int | None = None
    period_end: date | None = None
    section: str
    source_url: str
    text: str
    rank: int
    distance: float | None = None
    keyword_score: float | None = None
    rrf_score: float | None = None


class SearchResponse(BaseModel):
    query: str
    retrieval_mode: RetrievalMode
    filters: dict
    status: Literal["completed", "insufficient_evidence", "clarification_required"]
    message: str | None = None
    evidence: list[Evidence]


class IndexSummary(BaseModel):
    filing_id: str
    total_chunks: int
    newly_indexed_chunks: int
    updated_chunks: int
    skipped_chunks: int
    failed_chunks: int
    status: Literal["completed", "partial", "failed"]
    collection_name: str
    embedding_model: str
    error_codes: list[str] = Field(default_factory=list)


class IndexStatus(BaseModel):
    collection_name: str
    embedding_provider: str
    embedding_model: str
    embedding_dimension: int | None
    total_indexed_chunks: int
    indexed_companies: list[str]
    indexed_filings: list[str]


class DraftClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=1200)
    evidence_ids: list[str] = Field(max_length=6)
    kind: Literal["fact", "interpretation"]


class DraftAnswer(BaseModel):
    """The model may propose claims, but the application assembles the public answer."""
    model_config = ConfigDict(extra="forbid")
    status: Literal["completed", "partial", "insufficient_evidence"]
    claims: list[DraftClaim] = Field(max_length=8)
    limitations: list[str] = Field(max_length=5)


class Citation(BaseModel):
    evidence_id: str
    ticker: str
    accession_number: str
    section: str
    fiscal_year: int | None
    period_end: date | None
    source_url: str
    supporting_excerpt: str


class RagResponse(BaseModel):
    question: str
    ticker: str | None
    answer: str
    key_findings: list[str]
    claims: list[DraftClaim]
    evidence_references: list[str]
    citations: list[Citation]
    financial_evidence: list[FactResult | CalculationResult] = Field(default_factory=list)
    limitations: list[str]
    status: Literal["completed", "partial", "insufficient_evidence", "clarification_required"]
    model_id: str | None
    generated_at: datetime
