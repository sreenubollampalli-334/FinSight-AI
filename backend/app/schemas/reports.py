from datetime import date, datetime

from pydantic import BaseModel, Field

from app.schemas.financial import CalculationResult, ComparisonEntry, FinancialFact, TrendPoint
from app.schemas.research import ExecutionStats, ReportStatus, ResearchIntent
from app.schemas.verification import ResearchCitation, ResearchClaim, VerificationResult


class ReportPeriod(BaseModel):
    ticker: str
    fiscal_year: int
    period_end: date
    period_start: date | None = None


class ResearchReport(BaseModel):
    research_id: str
    question: str
    research_intent: ResearchIntent
    executive_summary: str
    companies: list[str]
    reporting_periods: list[ReportPeriod]
    key_findings: list[str]
    financial_metrics: list[FinancialFact] = Field(default_factory=list)
    financial_calculations: list[CalculationResult] = Field(default_factory=list)
    historical_trends: list[TrendPoint] = Field(default_factory=list)
    company_comparison: list[ComparisonEntry] = Field(default_factory=list)
    verified_claims: list[ResearchClaim]
    citations: list[ResearchCitation]
    verification_summary: list[VerificationResult]
    limitations: list[str]
    warnings: list[str]
    status: ReportStatus
    model_id: str | None = None
    generated_at: datetime
    execution_statistics: ExecutionStats
