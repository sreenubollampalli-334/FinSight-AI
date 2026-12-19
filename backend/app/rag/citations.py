import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import Filing
from app.models.enums import FilingStatus
from app.schemas.rag import Citation, DraftClaim, Evidence
from app.services.sec import validate_sec_url


def validate_citations(
    db: Session, claims: list[DraftClaim], evidence: list[Evidence],
) -> tuple[list[DraftClaim], list[Citation]]:
    passages = {item.evidence_id: item for item in evidence}
    accessions = {item.accession_number for item in evidence}
    filings = {
        filing.accession_number: filing
        for filing in db.scalars(select(Filing).where(
            Filing.accession_number.in_(accessions), Filing.status == FilingStatus.COMPLETED,
        ))
    } if accessions else {}
    trusted = {}
    for item in evidence:
        filing = filings.get(item.accession_number)
        if (
            filing is None or filing.company_cik != item.company_cik or filing.company.ticker != item.ticker
            or filing.source_url != item.source_url or filing.fiscal_year != item.fiscal_year
            or filing.period_end != item.period_end or filing.form_type != item.form_type
            or filing.filing_date != item.filing_date
        ):
            continue
        try:
            validate_sec_url(filing.source_url)
        except AppError:
            continue
        trusted[item.evidence_id] = Citation(
            evidence_id=item.evidence_id, ticker=filing.company.ticker, accession_number=filing.accession_number,
            section=item.section, fiscal_year=filing.fiscal_year, period_end=filing.period_end,
            source_url=filing.source_url, supporting_excerpt=item.text,
        )
    verified = []
    used = {}
    for claim in claims:
        ids = list(dict.fromkeys(claim.evidence_ids))
        # The structured references are the sole source of public citations.
        if (
            not ids or any(identifier not in passages or identifier not in trusted for identifier in ids)
            or re.search(r"[a-z][a-z0-9+.-]*://|www\.|\bE-[a-z0-9_-]+", claim.text, re.IGNORECASE)
        ):
            continue
        verified.append(claim.model_copy(update={"evidence_ids": ids}))
        for identifier in ids:
            used[identifier] = trusted[identifier]
    return verified, list(used.values())
