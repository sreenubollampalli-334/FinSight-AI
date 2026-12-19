from datetime import date

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict

from app.financial.metrics import CalculatedMetric, FinancialMetric
from app.schemas.financial import CompareRequest, FiscalPeriod, FiscalYear, Ticker
from app.services.financial_service import FinancialService, get_financial_service


class AnnualToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: Ticker
    fiscal_year: FiscalYear
    as_of: date | None = None


class MetricToolInput(AnnualToolInput):
    metric: FinancialMetric
    fiscal_period: FiscalPeriod = "FY"


class TrendToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: Ticker
    metric: FinancialMetric
    start_year: FiscalYear
    end_year: FiscalYear
    as_of: date | None = None


def build_financial_tools(service: FinancialService | None = None) -> list[StructuredTool]:
    def financial():
        return service or get_financial_service()

    def get_metric(ticker: str, fiscal_year: int, metric: FinancialMetric,
                   fiscal_period: FiscalPeriod = "FY", as_of: date | None = None):
        return financial().metrics(ticker, fiscal_year, [metric], fiscal_period, as_of).model_dump(mode="json")

    def compare(tickers: list[str], fiscal_year: int, metrics=None, as_of: date | None = None):
        arguments = {"tickers": tickers, "fiscal_year": fiscal_year, "as_of": as_of}
        if metrics is not None:
            arguments["metrics"] = metrics
        return financial().compare(CompareRequest(**arguments)).model_dump(mode="json")

    def trend(ticker: str, metric: FinancialMetric, start_year: int, end_year: int, as_of: date | None = None):
        return financial().trend(ticker, metric, start_year, end_year, as_of).model_dump(mode="json")

    def make_ratio_tool(metric: CalculatedMetric, name: str):
        def invoke(ticker: str, fiscal_year: int, as_of: date | None = None):
            return financial().calculation(ticker, fiscal_year, metric, as_of).model_dump(mode="json")
        return StructuredTool.from_function(
            func=invoke, name=name, args_schema=AnnualToolInput,
            description=f"Calculate annual {metric.value} with Decimal arithmetic from SEC facts. "
                        "Requires supported ticker and fiscal year; optional as-of filing date. Returns value, formula, "
                        "original inputs and citations or an explicit missing/incompatible status. No estimates or advice.",
        )

    tools = [
        StructuredTool.from_function(func=get_metric, name="get_financial_metric", args_schema=MetricToolInput,
            description="Resolve one registered SEC XBRL metric for a supported ticker and fiscal year (FY or Q1-Q3). "
                        "Returns original value, unit, filing/reporting dates, accession, taxonomy and tag; missing facts remain missing."),
        StructuredTool.from_function(func=compare, name="compare_companies", args_schema=CompareRequest,
            description="Compare two distinct supported companies for one annual fiscal year and selected registered metrics or ratios. "
                        "Returns values, sources, first-minus-second differences and fiscal-calendar limitations. No currency conversion."),
        StructuredTool.from_function(func=trend, name="get_financial_trend", args_schema=TrendToolInput,
            description="Retrieve one registered metric over an annual fiscal-year range of at most 20 years. "
                        "Returns sourced values and valid year-over-year growth, retaining missing years."),
    ]
    for metric in CalculatedMetric:
        name = "calculate_debt_to_equity" if metric == CalculatedMetric.DEBT_TO_EQUITY else f"calculate_{metric.value}"
        tools.append(make_ratio_tool(metric, name))
    return tools
