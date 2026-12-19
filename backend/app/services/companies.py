from dataclasses import dataclass
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import Company


@dataclass(frozen=True)
class CompanyIdentity:
    ticker: str
    cik: str
    name: str


SUPPORTED_COMPANIES = (
    CompanyIdentity("AAPL", "0000320193", "Apple Inc."),
    CompanyIdentity("MSFT", "0000789019", "Microsoft Corporation"),
    CompanyIdentity("NVDA", "0001045810", "NVIDIA Corporation"),
    CompanyIdentity("AMZN", "0001018724", "Amazon.com, Inc."),
    CompanyIdentity("GOOGL", "0001652044", "Alphabet Inc."),
)


def normalize_cik(value: str | int) -> str:
    text = str(value).strip()
    if not re.fullmatch(r"[0-9]{1,10}", text) or int(text) == 0:
        raise ValueError("Invalid SEC CIK")
    return text.zfill(10)


def canonical_ticker(ticker: str) -> str:
    normalized = ticker.strip().upper()
    return "GOOGL" if normalized == "GOOG" else normalized


def supported_company(ticker: str) -> CompanyIdentity:
    canonical = canonical_ticker(ticker)
    cik = normalize_cik(canonical) if re.fullmatch(r"[0-9]{1,10}", canonical) and int(canonical) else None
    for company in SUPPORTED_COMPANIES:
        if company.ticker == canonical or (cik is not None and company.cik == cik):
            return company
    raise AppError(404, "COMPANY_NOT_FOUND", "Company is not supported")


def get_company(db: Session, ticker: str) -> Company:
    identity = supported_company(ticker)
    company = db.get(Company, identity.cik)
    if company is None:
        raise AppError(404, "COMPANY_NOT_FOUND", "Company has not been seeded")
    return company


def seed_companies(db: Session, official_mapping: dict[str, str] | None = None) -> int:
    created = 0
    for identity in SUPPORTED_COMPANIES:
        if official_mapping is not None and official_mapping.get(identity.ticker) != identity.cik:
            raise AppError(502, "SEC_COMPANY_MISMATCH", "SEC ticker mapping does not match supported company")
        if official_mapping is not None and identity.ticker == "GOOGL" and official_mapping.get("GOOG") != identity.cik:
            raise AppError(502, "SEC_COMPANY_MISMATCH", "SEC Alphabet alias does not match")
        existing = db.get(Company, identity.cik)
        ticker_owner = db.scalar(select(Company).where(Company.ticker == identity.ticker))
        if ticker_owner is not None and ticker_owner.cik != identity.cik:
            raise AppError(409, "COMPANY_CONFLICT", "Ticker belongs to another company")
        if existing is None:
            db.add(Company(cik=identity.cik, ticker=identity.ticker, name=identity.name))
            created += 1
        elif existing.ticker != identity.ticker:
            existing.ticker = identity.ticker
    db.commit()
    return created
