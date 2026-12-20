from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.enums import FormType
from app.schemas.financial import ComparisonMetric, FiscalYear, Ticker
from app.schemas.rag import RetrievalMode

ResearchIntent = Literal[
    "qualitative_research", "financial_metric", "financial_calculation", "historical_trend",
    "company_comparison", "mixed_research", "clarification_required", "unsupported_question",
]
ReportStatus = Literal["completed", "partial", "insufficient_evidence", "clarification_required", "failed", "cancelled"]


class ResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "question": "Compare Apple's and Microsoft's revenue growth and net profit margin for fiscal year 2026",
        "tickers": ["AAPL", "MSFT"], "fiscal_year": 2026,
    }]})
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    conversation_id: UUID | None = None
    tickers: list[Ticker] = Field(default_factory=list, max_length=2)
    fiscal_year: FiscalYear | None = None
    start_year: FiscalYear | None = None
    end_year: FiscalYear | None = None
    as_of: date | None = None
    form_type: FormType | None = None
    period_end: date | None = None
    section: str | None = Field(default=None, min_length=1, max_length=100)
    accession_number: str | None = Field(default=None, pattern=r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")
    metrics: list[ComparisonMetric] = Field(default_factory=list, max_length=8)
    retrieval_mode: RetrievalMode = "hybrid"
    top_k: int | None = Field(default=None, ge=1, le=12)

    @model_validator(mode="after")
    def validate_range(self):
        from app.core.exceptions import AppError
        from app.services.companies import supported_company
        try:
            canonical = [supported_company(ticker).ticker for ticker in self.tickers]
        except AppError:
            raise ValueError("Unsupported company identifier") from None
        if len(set(canonical)) != len(canonical):
            raise ValueError("Select distinct supported companies")
        self.tickers = canonical
        if self.as_of and self.as_of > date.today():
            raise ValueError("As-of date cannot be in the future")
        if (self.start_year is None) != (self.end_year is None):
            raise ValueError("Both trend years are required")
        if self.start_year is not None and not 0 <= self.end_year - self.start_year < 20:
            raise ValueError("Specify an ordered trend range of at most twenty years")
        if self.fiscal_year is not None and self.start_year is not None:
            raise ValueError("Select a fiscal year or a trend range")
        return self


class ResearchPlan(BaseModel):
    intent: ResearchIntent
    companies: list[str] = Field(max_length=2)
    fiscal_years: list[int] = Field(max_length=20)
    metrics: list[ComparisonMetric] = Field(max_length=8)
    form_type: FormType = FormType.TEN_K
    document_evidence: bool = False
    financial_tools: bool = False
    objective: str
    message: str | None = None


class RetrievalTask(BaseModel):
    query_id: str
    ticker: str
    fiscal_year: int
    query: str = Field(max_length=2000)
    form_type: FormType = FormType.TEN_K
    section: str | None = None
    accession_number: str | None = None
    period_end: date | None = None


class ToolTask(BaseModel):
    tool: str
    arguments: dict
    result_id: str


class ToolResult(BaseModel):
    result_id: str
    tool: str
    arguments: dict
    kind: Literal["metric", "calculation", "comparison", "trend"]
    status: Literal["completed", "partial", "insufficient_data", "failed"]
    data: dict = Field(default_factory=dict)
    error_code: str | None = None


class ExecutionStats(BaseModel):
    model_call_count: int = 0
    llm_call_count: int = 0
    embedding_call_count: int = 0
    tool_call_count: int = 0
    retrieval_count: int = 0
    evidence_count: int = 0
    retry_count: int = 0
    supported_claim_count: int = 0
    rejected_claim_count: int = 0
    duration_ms: int = 0


class ExecutionEvent(BaseModel):
    sequence: int
    event_type: str
    agent_name: str | None = None
    timestamp: datetime
    message: str | None = None
    duration_ms: int | None = None
    statistics: ExecutionStats = Field(default_factory=ExecutionStats)
    error_code: str | None = None
    final_status: ReportStatus | None = None


class ResearchJobResponse(BaseModel):
    research_id: str
    status: str
    question: str
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    conversation_id: str | None = None
    execution_progress: int
    report_available: bool
    saved: bool = False


class ResearchEventsResponse(BaseModel):
    research_id: str
    events: list[ExecutionEvent]
