"""Local administration commands for the Phase 2/3 pipeline."""
import argparse
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import AppError
from app.database.session import SessionLocal
from app.models import IngestionJob
from app.models.enums import FormType, IngestionStatus
from app.services.companies import get_company, seed_companies, supported_company
from app.services.dependencies import get_ingestion_service


def main() -> int:
    parser = argparse.ArgumentParser(description="FinSight local SEC utilities")
    subparsers = parser.add_subparsers(dest="command", required=True)
    seed = subparsers.add_parser("seed")
    seed.add_argument("--offline", action="store_true", help="Use the documented five supported identifiers")
    facts = subparsers.add_parser("facts")
    facts.add_argument("ticker")
    ingest = subparsers.add_parser("ingest")
    ingest.add_argument("ticker")
    ingest.add_argument("--form", choices=[item.value for item in FormType], default="10-K")
    ingest.add_argument("--accession")
    args = parser.parse_args()
    service = get_ingestion_service()
    try:
        if args.command == "seed":
            mapping = None
            if not args.offline:
                try:
                    mapping = service.sec.ticker_mapping()
                    print("Validated identifiers against the SEC mapping")
                except AppError as error:
                    if error.code not in {"SEC_ACCESS_DENIED", "SEC_TIMEOUT", "SEC_CONNECTION_FAILED", "SEC_RATE_LIMITED", "SEC_UNAVAILABLE", "SEC_USER_AGENT_REQUIRED"}:
                        raise
                    print(f"SEC mapping unavailable ({error.code}); using documented supported identifiers")
            with SessionLocal() as db:
                print(f"Companies created: {seed_companies(db, mapping)}")
        elif args.command == "facts":
            identity = supported_company(args.ticker)
            service.sec.company_facts(identity.cik)
            print(f"XBRL snapshot saved for {identity.ticker}")
        else:
            if service.settings.app_env.lower() != "development" or not service.settings.ingestion_enabled:
                raise AppError(403, "INGESTION_DISABLED", "Enable ingestion in local development")
            with SessionLocal() as db:
                company = get_company(db, args.ticker)
                results = service.sec.discover(company.cik, FormType(args.form), 1, args.accession)
                if not results:
                    raise AppError(404, "FILING_NOT_FOUND", "No matching filing was found")
                job = service.queue(db, company, results[0])
                job_id = job.id
            service.run(job_id)
            with SessionLocal() as db:
                job = db.get(IngestionJob, job_id)
                print(f"Job {job.id}: {job.status.value}; attempts: {job.attempts}")
                if job.status == IngestionStatus.COMPLETED:
                    filing = job.filing
                    chunks_path = service.paths(filing.company_cik, filing.accession_number)[2]
                    print(f"Filing {filing.accession_number}; chunks: {len(service.storage.read_json(chunks_path))}")
                elif job.error_code:
                    print(f"Error: {job.error_code}")
                return 0 if job.status == IngestionStatus.COMPLETED else 1
        return 0
    except AppError as error:
        print(f"{error.code}: {error.message}")
        return 1
    except SQLAlchemyError as error:
        original = getattr(error, "orig", None)
        args = getattr(original, "args", ())
        code = args[0] if args and isinstance(args[0], int) else "unknown"
        print(f"Database error: {type(error).__name__}, driver code {code}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
