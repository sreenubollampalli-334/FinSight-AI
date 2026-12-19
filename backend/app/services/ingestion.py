from dataclasses import asdict
import logging
from threading import BoundedSemaphore

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.exceptions import AppError
from app.database.base import utc_now
from app.database.session import SessionLocal
from app.models import Company, Filing, IngestionJob
from app.models.enums import FilingStatus, IngestionStatus
from app.services.chunking import create_chunks
from app.services.document_parser import parse_filing
from app.services.sec import FilingMetadata, SecClient
from app.services.storage import LocalStorage, sha256

logger = logging.getLogger("finsight.ingestion")
_workers = BoundedSemaphore(2)


class IngestionService:
    def __init__(self, settings: Settings, storage: LocalStorage, sec: SecClient, session_factory=SessionLocal):
        self.settings = settings
        self.storage = storage
        self.sec = sec
        self.session_factory = session_factory

    @staticmethod
    def paths(cik: str, accession: str) -> tuple[str, str, str]:
        return (
            f"raw/{cik}/{accession}/filing.html",
            f"parsed/{cik}/{accession}/document.json",
            f"parsed/{cik}/{accession}/chunks.json",
        )

    def queue(self, db: Session, company: Company, metadata: FilingMetadata) -> IngestionJob:
        if company.cik != metadata.company_cik:
            raise AppError(409, "FILING_COMPANY_MISMATCH", "Filing belongs to another company")
        # Lock the company before checking its accession and job records so concurrent requests serialize.
        db.execute(select(Company).where(Company.cik == company.cik).with_for_update()).scalar_one()
        filing = db.scalar(select(Filing).where(
            Filing.accession_number == metadata.accession_number
        ).with_for_update())
        if filing is None:
            filing = Filing(**asdict(metadata))
            db.add(filing)
            db.flush()
        elif filing.company_cik != company.cik or filing.form_type != metadata.form_type:
            raise AppError(409, "FILING_CONFLICT", "Filing metadata conflicts with an existing record")
        active = db.scalar(select(IngestionJob).where(
            IngestionJob.filing_id == filing.id,
            IngestionJob.status.in_([IngestionStatus.QUEUED, IngestionStatus.RUNNING]),
        ).order_by(IngestionJob.created_at.desc()).limit(1).with_for_update())
        if active:
            db.commit()
            return active
        job = db.scalar(select(IngestionJob).where(
            IngestionJob.filing_id == filing.id
        ).order_by(IngestionJob.created_at.desc(), IngestionJob.id).limit(1).with_for_update())
        if (
            job and job.status == IngestionStatus.COMPLETED and filing.status == FilingStatus.COMPLETED
            and all(self.storage.exists(path) for path in self.paths(company.cik, metadata.accession_number))
        ):
            db.commit()
            return job
        filing.primary_document = metadata.primary_document
        filing.source_url = metadata.source_url
        filing.status = FilingStatus.PENDING
        if job is None:
            job = IngestionJob(filing_id=filing.id)
            db.add(job)
        else:
            job.status = IngestionStatus.QUEUED
            job.started_at = None
            job.completed_at = None
            job.error_code = None
            job.error_message = None
        db.commit()
        return job

    def run(self, job_id: str) -> None:
        with _workers:
            try:
                self._run(job_id)
            except Exception as exc:
                logger.error("ingestion_failed job_id=%s category=%s", job_id, type(exc).__name__)
                code = exc.code if isinstance(exc, AppError) else "INGESTION_FAILED"
                message = exc.message if isinstance(exc, AppError) else "Document processing failed"
                try:
                    with self.session_factory() as db:
                        self._lock_job_filing(db, job_id)
                        job = db.get(IngestionJob, job_id)
                        if job and job.status == IngestionStatus.RUNNING:
                            job.status = IngestionStatus.FAILED
                            job.error_code = code
                            job.error_message = message
                            job.completed_at = utc_now()
                            job.filing.status = FilingStatus.FAILED
                            db.commit()
                except Exception:
                    logger.error("ingestion_status_update_failed job_id=%s", job_id)

    @staticmethod
    def _lock_job_filing(db: Session, job_id: str) -> Filing | None:
        filing_id = db.scalar(select(IngestionJob.filing_id).where(IngestionJob.id == job_id))
        if filing_id is None:
            return None
        # Match queue()'s filing-before-job lock order.
        return db.scalar(select(Filing).where(Filing.id == filing_id).with_for_update())

    def _run(self, job_id: str) -> None:
        with self.session_factory() as db:
            filing = self._lock_job_filing(db, job_id)
            if filing is None:
                return
            claim = db.execute(update(IngestionJob).where(
                IngestionJob.id == job_id, IngestionJob.status == IngestionStatus.QUEUED
            ).values(status=IngestionStatus.RUNNING, started_at=utc_now(), attempts=IngestionJob.attempts + 1))
            if claim.rowcount != 1:
                return
            job = db.get(IngestionJob, job_id)
            filing.status = FilingStatus.PROCESSING
            metadata = FilingMetadata(
                filing.company_cik, filing.accession_number, filing.form_type, filing.filing_date,
                filing.period_end, filing.primary_document, filing.source_url, filing.fiscal_year,
            )
            ticker = filing.company.ticker
            previous_checksum = filing.checksum
            db.commit()

        raw_path, document_path, chunks_path = self.paths(metadata.company_cik, metadata.accession_number)
        raw = self.storage.read_bytes(raw_path) if previous_checksum and self.storage.exists(raw_path) else None
        if raw is None or sha256(raw) != previous_checksum:
            raw = self.sec.download_filing(metadata)
            self.storage.write_bytes(raw_path, raw)
        document = parse_filing(raw)
        chunks = create_chunks(document, metadata, ticker, self.settings.chunk_size, self.settings.chunk_overlap)
        if not chunks:
            raise AppError(422, "DOCUMENT_EMPTY", "No document chunks were produced")
        self.storage.write_json(document_path, {
            "company_cik": metadata.company_cik, "accession_number": metadata.accession_number,
            "source_url": metadata.source_url, "checksum": sha256(raw), **document.to_dict(),
        })
        self.storage.write_json(chunks_path, chunks)

        with self.session_factory() as db:
            filing = self._lock_job_filing(db, job_id)
            job = db.get(IngestionJob, job_id)
            if filing is None or job is None or job.status != IngestionStatus.RUNNING:
                return
            filing.raw_file_path = raw_path
            filing.checksum = sha256(raw)
            if document.fiscal_year is not None:
                filing.fiscal_year = document.fiscal_year
            filing.status = FilingStatus.COMPLETED
            job.status = IngestionStatus.COMPLETED
            job.completed_at = utc_now()
            db.commit()
