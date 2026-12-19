from dataclasses import dataclass
from decimal import Decimal, localcontext
from typing import Callable

from app.financial.metrics import CalculatedMetric as Ratio, FinancialMetric as Metric, METRICS
from app.financial.validation import matches_period, preceding_period
from app.schemas.financial import CalculationResult, FinancialFact, ReportingPeriod, TrendGrowth


@dataclass(frozen=True)
class Formula:
    expression: str
    unit: str
    inputs: dict[str, tuple[Metric, int]]
    operation: Callable[[dict[str, Decimal]], Decimal]
    denominator: Callable[[dict[str, Decimal]], Decimal] | None = None


def _percentage(numerator: str, denominator: str) -> Callable:
    return lambda values: values[numerator] / values[denominator] * 100


FORMULAS = {
    Ratio.REVENUE_GROWTH: Formula("(current_revenue - previous_revenue) / previous_revenue * 100", "%",
        {"current_revenue": (Metric.REVENUE, 0), "previous_revenue": (Metric.REVENUE, -1)},
        lambda v: (v["current_revenue"] - v["previous_revenue"]) / v["previous_revenue"] * 100,
        lambda v: v["previous_revenue"]),
    Ratio.NET_PROFIT_MARGIN: Formula("net_income / revenue * 100", "%",
        {"net_income": (Metric.NET_INCOME, 0), "revenue": (Metric.REVENUE, 0)},
        _percentage("net_income", "revenue"), lambda v: v["revenue"]),
    Ratio.GROSS_MARGIN: Formula("gross_profit / revenue * 100", "%",
        {"gross_profit": (Metric.GROSS_PROFIT, 0), "revenue": (Metric.REVENUE, 0)},
        _percentage("gross_profit", "revenue"), lambda v: v["revenue"]),
    Ratio.OPERATING_MARGIN: Formula("operating_income / revenue * 100", "%",
        {"operating_income": (Metric.OPERATING_INCOME, 0), "revenue": (Metric.REVENUE, 0)},
        _percentage("operating_income", "revenue"), lambda v: v["revenue"]),
    Ratio.CURRENT_RATIO: Formula("current_assets / current_liabilities", "ratio",
        {"current_assets": (Metric.CURRENT_ASSETS, 0), "current_liabilities": (Metric.CURRENT_LIABILITIES, 0)},
        lambda v: v["current_assets"] / v["current_liabilities"], lambda v: v["current_liabilities"]),
    Ratio.FREE_CASH_FLOW: Formula("operating_cash_flow - abs(capital_expenditure)", "currency",
        {"operating_cash_flow": (Metric.OPERATING_CASH_FLOW, 0), "capital_expenditure": (Metric.CAPITAL_EXPENDITURE, 0)},
        lambda v: v["operating_cash_flow"] - abs(v["capital_expenditure"])),
    Ratio.RETURN_ON_ASSETS: Formula("net_income / ((beginning_assets + ending_assets) / 2) * 100", "%",
        {"net_income": (Metric.NET_INCOME, 0), "beginning_assets": (Metric.TOTAL_ASSETS, -1), "ending_assets": (Metric.TOTAL_ASSETS, 0)},
        lambda v: v["net_income"] / ((v["beginning_assets"] + v["ending_assets"]) / 2) * 100,
        lambda v: (v["beginning_assets"] + v["ending_assets"]) / 2),
    Ratio.RETURN_ON_EQUITY: Formula("net_income / ((beginning_equity + ending_equity) / 2) * 100", "%",
        {"net_income": (Metric.NET_INCOME, 0), "beginning_equity": (Metric.STOCKHOLDERS_EQUITY, -1), "ending_equity": (Metric.STOCKHOLDERS_EQUITY, 0)},
        lambda v: v["net_income"] / ((v["beginning_equity"] + v["ending_equity"]) / 2) * 100,
        lambda v: (v["beginning_equity"] + v["ending_equity"]) / 2),
}

DEBT_OPTIONS = (
    (Metric.SHORT_TERM_DEBT, Metric.LONG_TERM_DEBT),
    (Metric.TOTAL_CURRENT_DEBT, Metric.LONG_TERM_DEBT_NONCURRENT),
    (Metric.SHORT_TERM_DEBT, Metric.CURRENT_PORTION_LONG_TERM_DEBT, Metric.LONG_TERM_DEBT_NONCURRENT),
)


def _debt_formula(available: dict[tuple[Metric, int], FinancialFact | None]) -> Formula | None:
    for option in DEBT_OPTIONS:
        facts = [available.get((metric, 0)) for metric in option]
        if all(facts) and len({fact.accession_number for fact in facts}) == 1:
            names = [metric.value for metric in option]
            inputs = {metric.value: (metric, 0) for metric in option}
            inputs["stockholders_equity"] = (Metric.STOCKHOLDERS_EQUITY, 0)
            expression = "(" + " + ".join(names) + ") / stockholders_equity"
            return Formula(expression, "ratio", inputs,
                           lambda v: sum(v[name] for name in names) / v["stockholders_equity"],
                           lambda v: v["stockholders_equity"])
    return None


def _citations(facts: dict[str, FinancialFact]):
    return [fact.citation() for fact in facts.values()]


def required_facts(metric: Ratio) -> set[tuple[Metric, int]]:
    if metric == Ratio.DEBT_TO_EQUITY:
        return {(item, 0) for option in DEBT_OPTIONS for item in option} | {
            (Metric.STOCKHOLDERS_EQUITY, 0), (Metric.COMMERCIAL_PAPER, 0),
        }
    return set(FORMULAS[metric].inputs.values())


def calculate(metric: Ratio, ticker: str, period: ReportingPeriod | None,
              available: dict[tuple[Metric, int], FinancialFact | None]) -> CalculationResult:
    formula = _debt_formula(available) if metric == Ratio.DEBT_TO_EQUITY else FORMULAS[metric]
    if formula is None:
        present = {key.value: value for (key, offset), value in available.items()
                   if value is not None and offset == 0 and (key, offset) in required_facts(metric)}
        return CalculationResult(metric=metric, ticker=ticker, reporting_period=period, unit="ratio",
            formula="total_interest_bearing_debt / stockholders_equity", input_facts=present,
            source_citations=_citations(present), status="insufficient_data",
            warnings=["A complete, non-overlapping debt breakdown from one filing is unavailable."],
            limitations=["Commercial paper alone does not establish total short-term debt; missing components are not zero."])
    facts = {name: available[key] for name, key in formula.inputs.items() if available.get(key) is not None}
    result = CalculationResult(metric=metric, ticker=ticker, reporting_period=period,
        formula=formula.expression, unit=None if formula.unit == "currency" else formula.unit,
        input_facts=facts, source_citations=_citations(facts), status="insufficient_data")
    if period is None or len(facts) != len(formula.inputs):
        absent = [name for name in formula.inputs if name not in facts]
        result.limitations = [f"Missing required input: {name}." for name in absent] or ["Reporting period is unavailable."]
        return result
    if any(fact.ticker != ticker or fact.company_cik != next(iter(facts.values())).company_cik
           or fact.metric != formula.inputs[name][0] or not fact.value.is_finite()
           for name, fact in facts.items()):
        result.status = "invalid_inputs"
        result.warnings = ["Inputs do not match the required company, concept or finite numeric value."]
        return result
    if len({(fact.currency, fact.unit) for fact in facts.values()}) != 1 or any(fact.unit != fact.currency for fact in facts.values()):
        result.status = "invalid_inputs"
        result.warnings = ["Incompatible monetary currencies or units."]
        return result
    if formula.unit == "currency":
        result.unit = next(iter(facts.values())).currency
    for name, fact in facts.items():
        required_metric, offset = formula.inputs[name]
        duration = METRICS[required_metric].duration
        if not (matches_period(fact, period, duration) if offset == 0 else preceding_period(fact, period, duration)):
            result.status = "incompatible_periods"
            result.warnings = ["Inputs do not cover the required current and adjacent prior reporting periods."]
            return result
    if len({fact.accession_number for name, fact in facts.items() if formula.inputs[name][1] == 0}) > 1:
        result.warnings.append("Current-period inputs come from different filings; each source is retained.")
    values = {name: fact.value for name, fact in facts.items()}
    with localcontext() as context:
        context.prec = 50
        if formula.denominator is not None:
            denominator = formula.denominator(values)
            if denominator == 0:
                result.status = "invalid_inputs"
                result.warnings.append("Division by zero.")
                return result
            if denominator < 0:
                result.warnings.append("Negative denominator: the ratio may be economically misleading.")
        if metric == Ratio.DEBT_TO_EQUITY and any(value < 0 for name, value in values.items() if name != "stockholders_equity"):
            result.status = "invalid_inputs"
            result.warnings.append("A debt balance is negative.")
            return result
        result.value = formula.operation(values)
    if metric == Ratio.FREE_CASH_FLOW and values["capital_expenditure"] < 0:
        result.warnings.append("Negative reported capital expenditure was normalized to a positive outflow magnitude.")
    if metric == Ratio.RETURN_ON_EQUITY and min(values["beginning_equity"], values["ending_equity"]) < 0:
        result.warnings.append("Beginning or ending equity is negative; interpretation requires caution.")
    result.status = "completed"
    return result


def trend_growth(current: FinancialFact, previous: FinancialFact | None, period: ReportingPeriod) -> TrendGrowth:
    facts = {"current": current}
    if previous is None:
        return TrendGrowth(value=None, status="insufficient_data", input_facts=facts, source_citations=_citations(facts),
                           warnings=["The immediately preceding annual fact is unavailable."])
    facts["previous"] = previous
    result = TrendGrowth(value=None, status="invalid_inputs", input_facts=facts, source_citations=_citations(facts))
    if (current.company_cik != previous.company_cik or current.metric != previous.metric
            or current.unit != previous.unit or current.currency != previous.currency
            or not current.value.is_finite() or not previous.value.is_finite()):
        result.warnings = ["Incompatible metric, company, currency or unit."]
        return result
    duration = METRICS[current.metric].duration
    if not matches_period(current, period, duration) or not preceding_period(previous, period, duration):
        result.status = "incompatible_periods"
        result.warnings = ["The two facts are not adjacent compatible annual periods."]
        return result
    if previous.value == 0:
        result.warnings = ["Division by zero."]
        return result
    if previous.value < 0:
        result.warnings = ["Negative prior value: percentage growth may be economically misleading."]
    with localcontext() as context:
        context.prec = 50
        result.value = (current.value - previous.value) / previous.value * 100
    result.status = "completed"
    return result
