from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import json
import re

from app.core.exceptions import AppError
from app.financial.metrics import METRICS, FinancialMetric
from app.financial.validation import currency_for_unit, decimal_value
from app.services.companies import normalize_cik
from app.services.sec import ACCESSION_PATTERN, filing_url

ANNUAL_FORMS = {"10-K", "10-K/A"}
QUARTERLY_FORMS = {"10-Q", "10-Q/A"}


@dataclass(frozen=True)
class FilingSource:
    accession: str
    form: str
    filed: date
    report_end: date
    url: str
    fiscal_year: int | None = None
    fiscal_period: str | None = None


@dataclass(frozen=True)
class XbrlFact:
    metric: FinancialMetric
    taxonomy: str
    tag: str
    value: Decimal
    unit: str
    currency: str
    year: int
    period: str
    form: str
    start: date | None
    end: date
    filed: date
    accession: str


@dataclass(frozen=True)
class ParsedSnapshot:
    facts: dict[FinancialMetric, list[XbrlFact]]
    dei_focus: dict[tuple[str, date, str], dict[str, set]]


def _dei_focus(taxonomy: dict) -> dict[tuple[str, date, str], dict[str, set]]:
    focus = {}
    converters = {
        "DocumentFiscalYearFocus": ("fiscal_year", int),
        "DocumentFiscalPeriodFocus": ("fiscal_period", str),
        "DocumentPeriodEndDate": ("report_end", date.fromisoformat),
    }
    for tag, (field, convert) in converters.items():
        concept = taxonomy.get(tag)
        if not isinstance(concept, dict) or not isinstance(concept.get("units"), dict):
            continue
        for rows in concept["units"].values():
            if not isinstance(rows, list):
                continue
            for row in rows:
                try:
                    accession, filed, form = row["accn"], date.fromisoformat(row["filed"]), row["form"]
                    raw = row["val"]
                    if field == "fiscal_year" and (isinstance(raw, bool) or not str(raw).isdigit()):
                        continue
                    value = convert(raw)
                    if field == "fiscal_year" and not 1900 <= value <= 2100:
                        continue
                    if field == "fiscal_period" and value not in {"FY", "Q1", "Q2", "Q3"}:
                        continue
                    if form in ANNUAL_FORMS | QUARTERLY_FORMS and re.fullmatch(ACCESSION_PATTERN, accession):
                        focus.setdefault((accession, filed, form), {}).setdefault(field, set()).add(value)
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
    return focus


def parse_company_facts(raw: bytes, cik: str) -> ParsedSnapshot:
    try:
        data = json.loads(raw, parse_float=Decimal)
        if normalize_cik(data["cik"]) != cik or not isinstance(data["facts"], dict):
            raise ValueError
        gaap = data["facts"]["us-gaap"]
        if not isinstance(gaap, dict):
            raise ValueError
    except (ValueError, KeyError, TypeError, UnicodeError, AttributeError):
        raise AppError(502, "XBRL_INVALID_RESPONSE", "Invalid SEC company facts or company identity") from None
    result = {}
    for metric, definition in METRICS.items():
        facts = []
        for tag in definition.tags:
            concept = gaap.get(tag)
            if not isinstance(concept, dict) or not isinstance(concept.get("units"), dict):
                continue
            for unit, values in concept["units"].items():
                currency = currency_for_unit(unit, definition.per_share)
                if not currency or not isinstance(values, list):
                    continue
                for row in values:
                    try:
                        year = row["fy"]
                        period = row["fp"]
                        form = row["form"]
                        if type(year) is not int or not 1900 <= year <= 2100:
                            continue
                        if not ((form in ANNUAL_FORMS and period == "FY") or
                                (form in QUARTERLY_FORMS and period in {"Q1", "Q2", "Q3"})):
                            continue
                        start = date.fromisoformat(row["start"]) if row.get("start") else None
                        end = date.fromisoformat(row["end"])
                        filed = date.fromisoformat(row["filed"])
                        accession = row["accn"]
                        if ((start is None) == definition.duration or (start is not None and start > end)
                                or filed < end or not re.fullmatch(ACCESSION_PATTERN, accession)):
                            continue
                        facts.append(XbrlFact(
                            metric, "us-gaap", tag, decimal_value(row["val"]), unit, currency,
                            year, period, form, start, end, filed, accession,
                        ))
                    except (KeyError, ValueError, TypeError, AttributeError):
                        continue
        result[metric] = list(dict.fromkeys(facts))
    dei = data["facts"].get("dei", {})
    return ParsedSnapshot(result, _dei_focus(dei) if isinstance(dei, dict) else {})


def parse_submissions(data: dict, cik: str) -> dict[str, FilingSource]:
    try:
        if normalize_cik(data["cik"]) != cik:
            raise ValueError
        recent = data["filings"]["recent"]
        columns = [recent[key] for key in ("accessionNumber", "form", "filingDate", "reportDate", "primaryDocument")]
        if not all(isinstance(column, list) for column in columns) or len({len(column) for column in columns}) != 1:
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        raise AppError(502, "SEC_INVALID_RESPONSE", "Invalid SEC filing metadata") from None
    sources = {}
    conflicts = set()
    for accession, form, filed, report, document in zip(*columns):
        try:
            if form not in ANNUAL_FORMS | QUARTERLY_FORMS:
                continue
            source = FilingSource(accession, form, date.fromisoformat(filed), date.fromisoformat(report),
                                  filing_url(cik, accession, document))
            if source.filed < source.report_end:
                continue
            if accession in sources and sources[accession] != source:
                conflicts.add(accession)
            sources[accession] = source
        except (ValueError, TypeError, AppError):
            continue
    return {accession: source for accession, source in sources.items() if accession not in conflicts}
