from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.financial.metrics import CalculatedMetric, FinancialMetric

FiscalYear = Annotated[int, Field(ge=1900, le=2100)]
FiscalPeriod = Literal["FY", "Q1", "Q2", "Q3"]
FactStatus = Literal["completed", "insufficient_data", "ambiguous_data"]
CalculationStatus = Literal["completed", "insufficient_data", "invalid_inputs", "incompatible_periods"]
Ticker = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.-]+$")]
ComparisonMetric = FinancialMetric | CalculatedMetric


class ReportingPeriod(BaseModel):
    fiscal_year: FiscalYear
    fiscal_period: FiscalPeriod
    period_start: date
    period_end: date


class FinancialCitation(BaseModel):
    ticker: str
    company_cik: str
    accession_number: str
    filing_date: date
    form_type: str
    taxonomy: str
    xbrl_tag: str
    period_start: date | None
    period_end: date
    source_url: str
    xbrl_source_url: str


class FinancialFact(FinancialCitation):
    metric: FinancialMetric
    value: Decimal
    unit: str
    currency: str
    fiscal_year: FiscalYear
    fiscal_period: FiscalPeriod
    filing_fiscal_year: FiscalYear
    filing_fiscal_period: str

    def citation(self) -> FinancialCitation:
        return FinancialCitation.model_validate(self.model_dump(include=set(FinancialCitation.model_fields)))


class FactResult(BaseModel):
    metric: FinancialMetric
    status: FactStatus
    fact: FinancialFact | None = None
    warnings: list[str] = Field(default_factory=list)


class FinancialMetricsResponse(BaseModel):
    ticker: str
    company_cik: str
    fiscal_year: FiscalYear
    fiscal_period: FiscalPeriod
    as_of: date
    reporting_period: ReportingPeriod | None = None
    metrics: list[FactResult]
    limitations: list[str] = Field(default_factory=list)


class CalculationResult(BaseModel):
    metric: CalculatedMetric
    ticker: str
    value: Decimal | None = None
    unit: str | None = None
    formula: str
    reporting_period: ReportingPeriod | None
    input_facts: dict[str, FinancialFact] = Field(default_factory=dict)
    source_citations: list[FinancialCitation] = Field(default_factory=list)
    status: CalculationStatus
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class RatiosResponse(BaseModel):
    ticker: str
    company_cik: str
    fiscal_year: FiscalYear
    as_of: date
    reporting_period: ReportingPeriod | None
    ratios: list[CalculationResult]
    limitations: list[str] = Field(default_factory=list)


DEFAULT_COMPARISON_METRICS = [
    FinancialMetric.REVENUE, CalculatedMetric.REVENUE_GROWTH, FinancialMetric.NET_INCOME,
    CalculatedMetric.NET_PROFIT_MARGIN, CalculatedMetric.GROSS_MARGIN, CalculatedMetric.OPERATING_MARGIN,
    CalculatedMetric.CURRENT_RATIO, CalculatedMetric.DEBT_TO_EQUITY, CalculatedMetric.FREE_CASH_FLOW,
]


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "tickers": ["AAPL", "MSFT"], "fiscal_year": 2026,
        "metrics": ["revenue", "net_profit_margin", "free_cash_flow"],
    }]})
    tickers: list[Ticker] = Field(min_length=2, max_length=2)
    fiscal_year: FiscalYear
    metrics: list[ComparisonMetric] = Field(default_factory=lambda: DEFAULT_COMPARISON_METRICS.copy(), min_length=1, max_length=20)
    as_of: date | None = None

    @model_validator(mode="after")
    def unique_metrics(self):
        if len(set(self.metrics)) != len(self.metrics):
            raise ValueError("Duplicate comparison metric")
        return self


class ComparisonValue(BaseModel):
    ticker: str
    reporting_period: ReportingPeriod | None
    value: Decimal | None
    unit: str | None
    status: str
    evidence: FactResult | CalculationResult


class ComparisonEntry(BaseModel):
    metric: ComparisonMetric
    first: ComparisonValue
    second: ComparisonValue
    difference: Decimal | None = None
    unit: str | None = None
    period_aligned: bool | None = None
    status: Literal["completed", "insufficient_data", "incompatible_units"]
    limitations: list[str] = Field(default_factory=list)


class ComparisonResponse(BaseModel):
    tickers: list[str]
    fiscal_year: FiscalYear
    as_of: date
    comparisons: list[ComparisonEntry]
    limitations: list[str] = Field(default_factory=list)


class TrendPoint(BaseModel):
    fiscal_year: FiscalYear
    reporting_period: ReportingPeriod | None
    value: Decimal | None
    unit: str | None
    status: FactStatus
    fact: FinancialFact | None
    year_over_year_growth: "TrendGrowth | None" = None
    warnings: list[str] = Field(default_factory=list)


class TrendGrowth(BaseModel):
    value: Decimal | None
    unit: str = "%"
    formula: str = "(current - previous) / previous * 100"
    status: CalculationStatus
    input_facts: dict[str, FinancialFact]
    source_citations: list[FinancialCitation]
    warnings: list[str] = Field(default_factory=list)


class TrendResponse(BaseModel):
    ticker: str
    company_cik: str
    metric: FinancialMetric
    start_year: FiscalYear
    end_year: FiscalYear
    as_of: date
    points: list[TrendPoint]
    limitations: list[str] = Field(default_factory=list)
