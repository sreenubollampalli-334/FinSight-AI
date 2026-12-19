from dataclasses import replace
from datetime import date, datetime, timezone
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.financial.calculations import calculate, required_facts, trend_growth
from app.financial.fact_resolver import FactResolver
from app.financial.metrics import CalculatedMetric, FinancialMetric
from app.financial.xbrl_parser import FilingSource, parse_company_facts, parse_submissions
from app.models import Filing
from app.schemas.financial import (
    CompareRequest, FinancialMetricsResponse, FiscalPeriod, RatiosResponse, TrendPoint, TrendResponse,
)
from app.services.companies import supported_company
from app.services.dependencies import get_ingestion_service
from app.services.sec import SecClient, filing_url
from app.services.storage import LocalStorage


DATA_LIMITATIONS = [
    "Only facts with verified SEC filing metadata and exact reporting periods are used.",
    "Latest matching filing values are selected subject to the as-of filing date; historical snapshot availability varies.",
]


class FinancialService:
    def __init__(self, storage: LocalStorage, sec: SecClient):
        self.storage = storage
        self.sec = sec

    @staticmethod
    def cutoff(as_of: date | None) -> date:
        if as_of and as_of > date.today():
            raise AppError(422, "INVALID_AS_OF_DATE", "As-of date cannot be in the future")
        return as_of or date.today()

    def _latest_snapshot(self, cik: str) -> tuple[bytes, date]:
        today = datetime.now(timezone.utc).date()
        folder = self.storage.resolve(f"facts/{cik}")
        candidates = []
        for path in folder.glob("*.json"):
            try:
                snapshot_date = date.fromisoformat(path.stem)
                if snapshot_date <= today:
                    candidates.append((snapshot_date, path.name))
            except ValueError:
                continue
        if not candidates:
            self.sec.company_facts(cik)
            try:
                return self.storage.read_bytes(f"facts/{cik}/{today.isoformat()}.json"), today
            except OSError:
                raise AppError(502, "XBRL_SNAPSHOT_UNAVAILABLE", "SEC facts snapshot was not saved") from None
        snapshot_date, filename = max(candidates)
        try:
            return self.storage.read_bytes(f"facts/{cik}/{filename}"), snapshot_date
        except OSError:
            raise AppError(502, "XBRL_SNAPSHOT_UNAVAILABLE", "SEC facts snapshot could not be read") from None

    def _sources(self, cik: str, db: Session | None) -> dict[str, FilingSource]:
        cache = f"cache/submissions/{cik}.json"
        if self.storage.exists(cache):
            try:
                data = self.storage.read_json(cache)
            except (ValueError, OSError):
                data = self.sec.submissions(cik)
        else:
            data = self.sec.submissions(cik)
        sources = parse_submissions(data, cik)
        if db is not None:
            for filing in db.scalars(select(Filing).where(Filing.company_cik == cik)):
                if filing.period_end is None or filing.primary_document is None:
                    continue
                try:
                    url = filing_url(cik, filing.accession_number, filing.primary_document)
                except AppError:
                    continue
                if url != filing.source_url or filing.filing_date < filing.period_end:
                    continue
                existing = sources.get(filing.accession_number)
                source = FilingSource(filing.accession_number, filing.form_type.value, filing.filing_date,
                                      filing.period_end, url, filing.fiscal_year)
                if existing is None or replace(source, fiscal_year=None) == existing:
                    sources[filing.accession_number] = source
                else:
                    # A conflicting persisted record is not a reliable source for financial assertions.
                    sources.pop(filing.accession_number)
        return sources

    def resolver(self, ticker: str, year: int, fiscal_period: FiscalPeriod = "FY",
                 as_of: date | None = None, db: Session | None = None) -> FactResolver:
        company = supported_company(ticker)
        cutoff = self.cutoff(as_of)
        raw, snapshot_date = self._latest_snapshot(company.cik)
        sources = self._sources(company.cik, db)
        resolver = FactResolver(company, parse_company_facts(raw, company.cik), sources, cutoff)
        if (resolver.period(year, fiscal_period)[1] == "insufficient_data" and
                snapshot_date < cutoff and snapshot_date.year <= year <= cutoff.year + 1):
            self.sec.company_facts(company.cik)
            self.sec.submissions(company.cik)
            raw, _ = self._latest_snapshot(company.cik)
            resolver = FactResolver(company, parse_company_facts(raw, company.cik), self._sources(company.cik, db), cutoff)
        return resolver

    def metrics(self, ticker: str, year: int, metrics: list[FinancialMetric] | None = None,
                fiscal_period: FiscalPeriod = "FY", as_of: date | None = None,
                db: Session | None = None) -> FinancialMetricsResponse:
        resolver = self.resolver(ticker, year, fiscal_period, as_of, db)
        period, _ = resolver.period(year, fiscal_period)
        selected = list(dict.fromkeys(metrics or list(FinancialMetric)))
        return FinancialMetricsResponse(
            ticker=resolver.company.ticker, company_cik=resolver.company.cik, fiscal_year=year,
            fiscal_period=fiscal_period, as_of=resolver.as_of, reporting_period=period,
            metrics=[resolver.resolve(metric, year, fiscal_period) for metric in selected],
            limitations=DATA_LIMITATIONS.copy(),
        )

    @staticmethod
    def calculate_from_resolver(resolver: FactResolver, metric: CalculatedMetric, year: int):
        period, _ = resolver.period(year, "FY")
        results = {(name, offset): resolver.resolve(name, year + offset)
                   for name, offset in required_facts(metric)}
        available = {key: result.fact for key, result in results.items()}
        calculated = calculate(metric, resolver.company.ticker, period, available)
        if calculated.status == "insufficient_data":
            for (name, offset), result in results.items():
                if result.status == "ambiguous_data":
                    calculated.warnings.append(f"Ambiguous {name.value} fact for fiscal year {year + offset}.")
        return calculated

    def ratios(self, ticker: str, year: int, as_of: date | None = None,
               db: Session | None = None) -> RatiosResponse:
        resolver = self.resolver(ticker, year, as_of=as_of, db=db)
        period, _ = resolver.period(year, "FY")
        return RatiosResponse(
            ticker=resolver.company.ticker, company_cik=resolver.company.cik, fiscal_year=year, as_of=resolver.as_of,
            reporting_period=period,
            ratios=[self.calculate_from_resolver(resolver, metric, year) for metric in CalculatedMetric],
            limitations=DATA_LIMITATIONS.copy(),
        )

    def calculation(self, ticker: str, year: int, metric: CalculatedMetric,
                    as_of: date | None = None, db: Session | None = None):
        return self.calculate_from_resolver(self.resolver(ticker, year, as_of=as_of, db=db), metric, year)

    def compare(self, request: CompareRequest, db: Session | None = None):
        from app.financial.comparisons import compare_resolvers

        identities = [supported_company(ticker) for ticker in request.tickers]
        if identities[0].cik == identities[1].cik:
            raise AppError(422, "DUPLICATE_COMPANY", "Select two distinct supported companies")
        first, second = [self.resolver(company.ticker, request.fiscal_year, as_of=request.as_of, db=db)
                         for company in identities]
        return compare_resolvers(self, first, second, request)

    def trend(self, ticker: str, metric: FinancialMetric, start_year: int, end_year: int,
              as_of: date | None = None, db: Session | None = None) -> TrendResponse:
        if start_year > end_year or end_year - start_year >= 20:
            raise AppError(422, "INVALID_YEAR_RANGE", "Select an ordered range of at most 20 fiscal years")
        resolver = self.resolver(ticker, end_year, as_of=as_of, db=db)
        points = []
        previous = resolver.resolve(metric, start_year - 1).fact
        for year in range(start_year, end_year + 1):
            period, _ = resolver.period(year, "FY")
            result = resolver.resolve(metric, year)
            fact = result.fact
            growth = trend_growth(fact, previous, period) if fact and period else None
            points.append(TrendPoint(
                fiscal_year=year, reporting_period=period, value=fact.value if fact else None,
                unit=fact.unit if fact else None, status=result.status, fact=fact,
                year_over_year_growth=growth, warnings=result.warnings,
            ))
            previous = fact
        return TrendResponse(ticker=resolver.company.ticker, company_cik=resolver.company.cik, metric=metric,
            start_year=start_year, end_year=end_year, as_of=resolver.as_of, points=points,
            limitations=DATA_LIMITATIONS.copy())


@lru_cache
def get_financial_service() -> FinancialService:
    ingestion = get_ingestion_service()
    return FinancialService(ingestion.storage, ingestion.sec)
