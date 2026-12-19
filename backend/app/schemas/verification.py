from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ClaimType = Literal["reported_fact", "calculated_metric", "comparison", "qualitative_analysis", "interpretation"]
VerificationStatus = Literal["supported", "partially_supported", "unsupported", "conflicting_evidence", "insufficient_evidence"]


class NumericValue(BaseModel):
    ticker: str
    fiscal_year: int
    period_end: date
    value: Decimal
    unit: str
    currency: str | None = None


class ResearchClaim(BaseModel):
    claim_id: str
    text: str = Field(min_length=1, max_length=1500)
    claim_type: ClaimType
    company_ticker: str
    fiscal_year: int
    period_end: date | None = None
    evidence_ids: list[str] = Field(default_factory=list, max_length=8)
    tool_result_ids: list[str] = Field(default_factory=list, max_length=4)
    numeric_values: list[NumericValue] = Field(default_factory=list, max_length=4)
    metric: str | None = None
    difference: Decimal | None = None
    difference_unit: str | None = None
    citation_ids: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus | None = None


class QualitativeDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    fiscal_year: int
    text: str = Field(min_length=1, max_length=900)
    kind: Literal["reported_fact", "qualitative_analysis", "interpretation"]
    evidence_ids: list[str] = Field(min_length=1, max_length=5)


class QualitativeDrafts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claims: list[QualitativeDraft] = Field(max_length=6)


class QualitativeVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_id: str
    status: VerificationStatus
    reason: Literal["direct_support", "partial_support", "not_supported", "contradiction", "missing_context"]


class QualitativeVerdicts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdicts: list[QualitativeVerdict] = Field(max_length=12)


class VerificationResult(BaseModel):
    claim_id: str
    status: VerificationStatus
    reason: str
    deterministic_checks_passed: bool
    qualitative_model_used: bool = False
    retryable: bool = False


class ResearchCitation(BaseModel):
    citation_id: str
    ticker: str
    fiscal_year: int
    period_end: date
    accession_number: str
    filing_date: date
    source_url: str
    section: str | None = None
    evidence_id: str | None = None
    xbrl_tag: str | None = None
    xbrl_source_url: str | None = None
    supporting_excerpt: str | None = None
