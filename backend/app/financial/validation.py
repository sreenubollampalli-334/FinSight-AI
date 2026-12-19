from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import re

from app.schemas.financial import FinancialFact, ReportingPeriod


def decimal_value(value) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, float)):
        raise ValueError("Financial value must be numeric")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation:
        raise ValueError("Invalid financial value") from None
    if not result.is_finite():
        raise ValueError("Financial value must be finite")
    return result


def currency_for_unit(unit: str, per_share: bool) -> str | None:
    pattern = r"([A-Z]{3})/shares" if per_share else r"([A-Z]{3})"
    match = re.fullmatch(pattern, unit)
    return match.group(1) if match else None


def valid_duration(start: date, end: date, fiscal_period: str) -> bool:
    days = (end - start).days + 1
    return 350 <= days <= 380 if fiscal_period == "FY" else 70 <= days <= 110


def matches_period(fact: FinancialFact, period: ReportingPeriod, duration: bool) -> bool:
    return (
        fact.fiscal_year == period.fiscal_year
        and fact.fiscal_period == period.fiscal_period
        and fact.period_end == period.period_end
        and (fact.period_start == period.period_start if duration else fact.period_start is None)
    )


def preceding_period(previous: FinancialFact, current: ReportingPeriod, duration: bool) -> bool:
    return (
        previous.fiscal_year == current.fiscal_year - 1
        and previous.fiscal_period == current.fiscal_period == "FY"
        and previous.period_end + timedelta(days=1) == current.period_start
        and (previous.period_start is not None and valid_duration(previous.period_start, previous.period_end, "FY")
             if duration else previous.period_start is None)
    )
