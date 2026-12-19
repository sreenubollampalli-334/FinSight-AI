from decimal import localcontext

from app.financial.fact_resolver import FactResolver
from app.financial.metrics import FinancialMetric
from app.schemas.financial import (
    CompareRequest, ComparisonEntry, ComparisonResponse, ComparisonValue,
)


def compare_resolvers(service, first: FactResolver, second: FactResolver, request: CompareRequest) -> ComparisonResponse:
    year = request.fiscal_year
    comparisons = []
    for metric in request.metrics:
        values = []
        for resolver in (first, second):
            period, _ = resolver.period(year, "FY")
            if isinstance(metric, FinancialMetric):
                result = resolver.resolve(metric, year)
                value = result.fact.value if result.fact else None
                unit = result.fact.unit if result.fact else None
            else:
                result = service.calculate_from_resolver(resolver, metric, year)
                value, unit = result.value, result.unit
            values.append(ComparisonValue(ticker=resolver.company.ticker, reporting_period=period,
                value=value, unit=unit, status=result.status, evidence=result))
        left, right = values
        entry = ComparisonEntry(metric=metric, first=left, second=right, status="insufficient_data")
        if left.reporting_period and right.reporting_period:
            entry.period_aligned = left.reporting_period == right.reporting_period
            if not entry.period_aligned:
                entry.limitations.append(
                    "The fiscal years have different reporting dates; differences compare each company's fiscal year, not identical calendar periods."
                )
        if left.value is None or right.value is None:
            entry.limitations.append("One or both companies lack a verified value.")
        elif left.unit != right.unit:
            entry.status = "incompatible_units"
            entry.limitations.append("Units or currencies differ; no currency conversion or difference was calculated.")
        else:
            with localcontext() as context:
                context.prec = 50
                entry.difference = left.value - right.value
            entry.unit = left.unit
            entry.status = "completed"
            if left.unit == "%":
                entry.unit = "percentage_points"
            if left.unit in {"%", "ratio"}:
                left_currencies = {fact.currency for fact in left.evidence.input_facts.values()}
                right_currencies = {fact.currency for fact in right.evidence.input_facts.values()}
                if left_currencies != right_currencies:
                    entry.limitations.append("Underlying reporting currencies differ; the dimensionless ratios are compared without currency conversion.")
        comparisons.append(entry)
    return ComparisonResponse(tickers=[first.company.ticker, second.company.ticker], fiscal_year=year,
        as_of=first.as_of, comparisons=comparisons,
        limitations=["Differences are first company minus second company. Each company retains its own fiscal calendar."])
