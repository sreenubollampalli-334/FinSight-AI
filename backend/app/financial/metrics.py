from dataclasses import dataclass
from enum import Enum


class FinancialMetric(str, Enum):
    REVENUE = "revenue"
    NET_INCOME = "net_income"
    GROSS_PROFIT = "gross_profit"
    OPERATING_INCOME = "operating_income"
    TOTAL_ASSETS = "total_assets"
    TOTAL_LIABILITIES = "total_liabilities"
    CURRENT_ASSETS = "current_assets"
    CURRENT_LIABILITIES = "current_liabilities"
    STOCKHOLDERS_EQUITY = "stockholders_equity"
    CASH_AND_CASH_EQUIVALENTS = "cash_and_cash_equivalents"
    OPERATING_CASH_FLOW = "operating_cash_flow"
    CAPITAL_EXPENDITURE = "capital_expenditure"
    SHORT_TERM_DEBT = "short_term_debt"
    LONG_TERM_DEBT = "long_term_debt"
    CURRENT_PORTION_LONG_TERM_DEBT = "current_portion_long_term_debt"
    LONG_TERM_DEBT_NONCURRENT = "long_term_debt_noncurrent"
    TOTAL_CURRENT_DEBT = "total_current_debt"
    COMMERCIAL_PAPER = "commercial_paper"
    EARNINGS_PER_SHARE = "earnings_per_share"
    DILUTED_EARNINGS_PER_SHARE = "diluted_earnings_per_share"


class CalculatedMetric(str, Enum):
    REVENUE_GROWTH = "revenue_growth"
    NET_PROFIT_MARGIN = "net_profit_margin"
    GROSS_MARGIN = "gross_margin"
    OPERATING_MARGIN = "operating_margin"
    CURRENT_RATIO = "current_ratio"
    DEBT_TO_EQUITY = "debt_to_equity_ratio"
    FREE_CASH_FLOW = "free_cash_flow"
    RETURN_ON_ASSETS = "return_on_assets"
    RETURN_ON_EQUITY = "return_on_equity"


@dataclass(frozen=True)
class MetricDefinition:
    tags: tuple[str, ...]
    duration: bool
    per_share: bool = False


METRICS = {
    FinancialMetric.REVENUE: MetricDefinition(("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"), True),
    FinancialMetric.NET_INCOME: MetricDefinition(("NetIncomeLoss",), True),
    FinancialMetric.GROSS_PROFIT: MetricDefinition(("GrossProfit",), True),
    FinancialMetric.OPERATING_INCOME: MetricDefinition(("OperatingIncomeLoss",), True),
    FinancialMetric.TOTAL_ASSETS: MetricDefinition(("Assets",), False),
    FinancialMetric.TOTAL_LIABILITIES: MetricDefinition(("Liabilities",), False),
    FinancialMetric.CURRENT_ASSETS: MetricDefinition(("AssetsCurrent",), False),
    FinancialMetric.CURRENT_LIABILITIES: MetricDefinition(("LiabilitiesCurrent",), False),
    FinancialMetric.STOCKHOLDERS_EQUITY: MetricDefinition(("StockholdersEquity",), False),
    FinancialMetric.CASH_AND_CASH_EQUIVALENTS: MetricDefinition(("CashAndCashEquivalentsAtCarryingValue",), False),
    FinancialMetric.OPERATING_CASH_FLOW: MetricDefinition(("NetCashProvidedByUsedInOperatingActivities",), True),
    FinancialMetric.CAPITAL_EXPENDITURE: MetricDefinition(("PaymentsToAcquirePropertyPlantAndEquipment",), True),
    FinancialMetric.SHORT_TERM_DEBT: MetricDefinition(("ShortTermBorrowings", "ShortTermDebtCurrent", "ShortTermDebt"), False),
    FinancialMetric.LONG_TERM_DEBT: MetricDefinition(("LongTermDebt",), False),
    FinancialMetric.CURRENT_PORTION_LONG_TERM_DEBT: MetricDefinition(("LongTermDebtCurrent",), False),
    FinancialMetric.LONG_TERM_DEBT_NONCURRENT: MetricDefinition(("LongTermDebtNoncurrent",), False),
    FinancialMetric.TOTAL_CURRENT_DEBT: MetricDefinition(("DebtCurrent",), False),
    FinancialMetric.COMMERCIAL_PAPER: MetricDefinition(("CommercialPaper",), False),
    FinancialMetric.EARNINGS_PER_SHARE: MetricDefinition(("EarningsPerShareBasic",), True, True),
    FinancialMetric.DILUTED_EARNINGS_PER_SHARE: MetricDefinition(("EarningsPerShareDiluted",), True, True),
}

ANCHOR_METRICS = (
    FinancialMetric.REVENUE, FinancialMetric.NET_INCOME,
    FinancialMetric.OPERATING_INCOME, FinancialMetric.OPERATING_CASH_FLOW,
)
