import re

from app.financial.metrics import CalculatedMetric, FinancialMetric


ALIASES = {
    "revenue growth": CalculatedMetric.REVENUE_GROWTH,
    "net profit margin": CalculatedMetric.NET_PROFIT_MARGIN,
    "net margin": CalculatedMetric.NET_PROFIT_MARGIN,
    "gross profit margin": CalculatedMetric.GROSS_MARGIN,
    "gross margin": CalculatedMetric.GROSS_MARGIN,
    "operating margin": CalculatedMetric.OPERATING_MARGIN,
    "current ratio": CalculatedMetric.CURRENT_RATIO,
    "debt to equity ratio": CalculatedMetric.DEBT_TO_EQUITY,
    "debt to equity": CalculatedMetric.DEBT_TO_EQUITY,
    "free cash flow": CalculatedMetric.FREE_CASH_FLOW,
    "return on assets": CalculatedMetric.RETURN_ON_ASSETS,
    "return on equity": CalculatedMetric.RETURN_ON_EQUITY,
    "roa": CalculatedMetric.RETURN_ON_ASSETS,
    "roe": CalculatedMetric.RETURN_ON_EQUITY,
    "revenue": FinancialMetric.REVENUE,
    "net sales": FinancialMetric.REVENUE,
    "net income": FinancialMetric.NET_INCOME,
    "gross profit": FinancialMetric.GROSS_PROFIT,
    "operating income": FinancialMetric.OPERATING_INCOME,
    "total assets": FinancialMetric.TOTAL_ASSETS,
    "total liabilities": FinancialMetric.TOTAL_LIABILITIES,
    "current assets": FinancialMetric.CURRENT_ASSETS,
    "current liabilities": FinancialMetric.CURRENT_LIABILITIES,
    "stockholders equity": FinancialMetric.STOCKHOLDERS_EQUITY,
    "shareholders equity": FinancialMetric.STOCKHOLDERS_EQUITY,
    "cash and cash equivalents": FinancialMetric.CASH_AND_CASH_EQUIVALENTS,
    "operating cash flow": FinancialMetric.OPERATING_CASH_FLOW,
    "capital expenditure": FinancialMetric.CAPITAL_EXPENDITURE,
    "capex": FinancialMetric.CAPITAL_EXPENDITURE,
    "short term debt": FinancialMetric.SHORT_TERM_DEBT,
    "long term debt": FinancialMetric.LONG_TERM_DEBT,
    "earnings per share": FinancialMetric.EARNINGS_PER_SHARE,
    "diluted earnings per share": FinancialMetric.DILUTED_EARNINGS_PER_SHARE,
    "diluted eps": FinancialMetric.DILUTED_EARNINGS_PER_SHARE,
    "eps": FinancialMetric.EARNINGS_PER_SHARE,
}
PATTERN = re.compile(r"\b(" + "|".join(re.escape(phrase) for phrase in sorted(ALIASES, key=len, reverse=True)) + r")\b")


def numerical_metrics(question: str) -> list[FinancialMetric | CalculatedMetric]:
    normalized = " ".join(re.sub(r"[-_'’]", " ", question.casefold()).split())
    found = list(dict.fromkeys(ALIASES[match.group()] for match in PATTERN.finditer(normalized)))
    if not found:
        return []
    # Questions asking for explanatory factors or an interpretation remain text research.
    intent = re.search(r"\b(what (?:is|was|were)|how much|calculate|compute|amount|figure|value|show|report)\b", normalized)
    if re.search(r"\b(why|explain|describe|risks?|strategy)\b", normalized) and not intent:
        return []
    if any(isinstance(metric, CalculatedMetric) for metric in found) or intent:
        return found
    return []
