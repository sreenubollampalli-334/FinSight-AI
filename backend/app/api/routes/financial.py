from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.financial.metrics import FinancialMetric
from app.rag.dependencies import require_local_ai
from app.schemas.financial import (
    CompareRequest, ComparisonResponse, FinancialMetricsResponse, FiscalPeriod, FiscalYear, RatiosResponse, TrendResponse,
)
from app.services.financial_service import FinancialService, get_financial_service

router = APIRouter(prefix="/api/financial", tags=["financial tools"], dependencies=[Depends(require_local_ai)])


@router.get("/{ticker}/metrics", response_model=FinancialMetricsResponse)
def financial_metrics(ticker: str, fiscal_year: FiscalYear, fiscal_period: FiscalPeriod = "FY",
                      metric: list[FinancialMetric] | None = Query(None, max_length=20),
                      as_of: date | None = None, db: Session = Depends(get_db),
                      service: FinancialService = Depends(get_financial_service)):
    return service.metrics(ticker, fiscal_year, metric, fiscal_period, as_of, db)


@router.get("/{ticker}/ratios", response_model=RatiosResponse)
def financial_ratios(ticker: str, fiscal_year: FiscalYear, as_of: date | None = None,
                     db: Session = Depends(get_db), service: FinancialService = Depends(get_financial_service)):
    return service.ratios(ticker, fiscal_year, as_of, db)


@router.get("/{ticker}/trends", response_model=TrendResponse)
def financial_trend(ticker: str, metric: FinancialMetric, start_year: FiscalYear, end_year: FiscalYear,
                    as_of: date | None = None, db: Session = Depends(get_db),
                    service: FinancialService = Depends(get_financial_service)):
    return service.trend(ticker, metric, start_year, end_year, as_of, db)


@router.post("/compare", response_model=ComparisonResponse)
def financial_comparison(request: CompareRequest, db: Session = Depends(get_db),
                         service: FinancialService = Depends(get_financial_service)):
    return service.compare(request, db)
