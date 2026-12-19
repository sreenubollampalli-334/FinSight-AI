from dataclasses import dataclass
import re

from app.core.exceptions import AppError
from app.schemas.rag import RetrievalFilters
from app.services.companies import supported_company

COMPANY_PATTERNS = {
    "AAPL": r"\b(?:apple|aapl)\b",
    "MSFT": r"\b(?:microsoft|msft)\b",
    "NVDA": r"\b(?:nvidia|nvda)\b",
    "AMZN": r"\b(?:amazon|amzn)\b",
    "GOOGL": r"\b(?:alphabet|google|googl?)\b",
}
SECTIONS = {
    "risk factors": "Risk factors",
    "business overview": "Business overview",
    "business operations": "Business overview",
    "management discussion and analysis": "Management discussion and analysis",
    "md&a": "Management discussion and analysis",
    "financial statements": "Financial statements",
    "general": "General",
}


@dataclass(frozen=True)
class ProcessedQuery:
    filters: dict
    clarification: str | None = None


def process_query(query: str, request: RetrievalFilters) -> ProcessedQuery:
    filters = request.model_dump(mode="json", exclude_none=True, include=set(RetrievalFilters.model_fields))
    ticker = filters.get("ticker")
    cik = filters.get("company_cik")
    if ticker or cik:
        company = supported_company(ticker or cik)
        if cik and supported_company(cik).cik != company.cik:
            raise AppError(422, "COMPANY_FILTER_CONFLICT", "Ticker and CIK refer to different companies")
        filters.update(ticker=company.ticker, company_cik=company.cik)
    else:
        companies = [ticker for ticker, pattern in COMPANY_PATTERNS.items() if re.search(pattern, query, re.IGNORECASE)]
        if len(companies) > 1:
            return ProcessedQuery(filters, "Select one company for this research question.")
        if companies:
            company = supported_company(companies[0])
            filters.update(ticker=company.ticker, company_cik=company.cik)
        elif "accession_number" not in filters:
            return ProcessedQuery(filters, "Specify a supported company ticker or company name.")

    if "fiscal_year" not in filters and "period_end" not in filters and "accession_number" not in filters:
        fiscal = re.findall(r"\b(?:fy\s*|fiscal(?:\s+year)?\s+)(20\d{2}|19\d{2})\b", query, re.IGNORECASE)
        filing_year = re.findall(r"\b(20\d{2}|19\d{2})\s+(?:annual|quarterly|10-k|10-q)\b", query, re.IGNORECASE)
        years = set(re.findall(r"\b(?:19|20)\d{2}\b", query))
        verified = set(fiscal + filing_year)
        if len(verified) == 1 and len(years) == 1:
            filters["fiscal_year"] = int(next(iter(verified)))
        elif years:
            return ProcessedQuery(filters, "Specify a single fiscal year or reporting period.")

    if "form_type" not in filters:
        annual = bool(re.search(r"\b10-k\b|\bannual (?:report|filing)\b", query, re.IGNORECASE))
        quarterly = bool(re.search(r"\b10-q\b|\bquarterly (?:report|filing)\b", query, re.IGNORECASE))
        if annual and quarterly:
            return ProcessedQuery(filters, "Specify either an annual 10-K or quarterly 10-Q.")
        if annual or quarterly:
            filters["form_type"] = "10-K" if annual else "10-Q"

    if "section" in filters:
        filters["section"] = SECTIONS.get(filters["section"].strip().casefold(), filters["section"].strip())
    else:
        found = {label for phrase, label in SECTIONS.items() if phrase != "general" and re.search(
            rf"(?<!\w){re.escape(phrase)}(?!\w)", query, re.IGNORECASE
        )}
        if len(found) == 1:
            filters["section"] = next(iter(found))
    return ProcessedQuery(filters)
