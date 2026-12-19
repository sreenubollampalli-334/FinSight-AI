from threading import Lock

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.exceptions import AppError
from app.models import Filing
from app.models.enums import FilingStatus
from app.schemas.rag import IndexSummary, StoredChunk
from app.services.companies import get_company
from app.services.ingestion import IngestionService
from app.services.sec import validate_sec_url
from app.services.storage import LocalStorage, sha256
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorRecord, VectorStore


class DocumentIndexer:
    def __init__(self, settings: Settings, storage: LocalStorage, provider: EmbeddingProvider, store: VectorStore):
        self.settings = settings
        self.storage = storage
        self.provider = provider
        self.store = store
        self._index_lock = Lock()

    def _record(self, value: dict, filing: Filing) -> VectorRecord:
        chunk = StoredChunk.model_validate(value)
        if (
            chunk.ticker != filing.company.ticker or chunk.company_cik != filing.company_cik
            or chunk.accession_number != filing.accession_number or chunk.form_type != filing.form_type
            or chunk.filing_date != filing.filing_date or chunk.fiscal_year != filing.fiscal_year
            or chunk.period_end != filing.period_end or chunk.source_url != filing.source_url
            or chunk.content_hash != sha256(chunk.text.encode("utf-8"))
        ):
            raise AppError(422, "CHUNK_METADATA_INVALID", "Chunk data does not match the persisted filing")
        validate_sec_url(chunk.source_url)
        metadata = chunk.model_dump(mode="json", exclude={"chunk_id", "text"}, exclude_none=True)
        metadata.update(embedding_provider=self.provider.provider_id, embedding_model=self.provider.model_id)
        return VectorRecord(chunk.chunk_id, chunk.text, metadata)

    def index_filing(self, db: Session, filing_id: str) -> IndexSummary:
        with self._index_lock:
            filing = db.get(Filing, filing_id)
            if filing is None:
                raise AppError(404, "DOCUMENT_NOT_FOUND", "Filing was not found")
            if filing.status != FilingStatus.COMPLETED:
                raise AppError(409, "DOCUMENT_NOT_READY", "Only completed filings can be indexed")
            path = IngestionService.paths(filing.company_cik, filing.accession_number)[2]
            try:
                chunks = self.storage.read_json(path)
            except (OSError, ValueError):
                raise AppError(422, "CHUNKS_UNAVAILABLE", "Stored filing chunks are missing or invalid") from None
            if not isinstance(chunks, list) or not chunks:
                raise AppError(422, "CHUNKS_UNAVAILABLE", "Stored filing has no valid chunks")
            summary = IndexSummary(
                filing_id=filing.id, total_chunks=len(chunks), newly_indexed_chunks=0, updated_chunks=0,
                skipped_chunks=0, failed_chunks=0, status="completed",
                collection_name=self.store.name, embedding_model=self.provider.model_id,
            )
            records = {}
            for value in chunks:
                try:
                    record = self._record(value, filing)
                    if record.chunk_id in records:
                        raise AppError(422, "CHUNK_DUPLICATE", "Stored chunks contain duplicate identifiers")
                    records[record.chunk_id] = record
                except (ValidationError, AppError):
                    summary.failed_chunks += 1
                    summary.error_codes.append("CHUNK_VALIDATION_FAILED")
            existing = {
                record.chunk_id: record for record in self.store.records(
                    {"accession_number": filing.accession_number}
                )
            }
            if set(existing) - set(records):
                raise AppError(409, "INDEX_SOURCE_CHANGED", "Filing chunk IDs changed; index into a separate collection")
            pending = []
            for chunk_id, record in records.items():
                old = existing.get(chunk_id)
                if old is not None and old.metadata.get("content_hash") == record.metadata["content_hash"] and old.text == record.text:
                    if old.metadata == record.metadata:
                        summary.skipped_chunks += 1
                    elif set(old.metadata) <= set(record.metadata):
                        try:
                            self.store.update_metadata(record)
                            if self.store.records(ids=[chunk_id]) == [record]:
                                summary.updated_chunks += 1
                            else:
                                summary.failed_chunks += 1
                                summary.error_codes.append("INDEX_VERIFICATION_FAILED")
                        except Exception:
                            summary.failed_chunks += 1
                            summary.error_codes.append("INDEX_METADATA_UPDATE_FAILED")
                    else:
                        summary.failed_chunks += 1
                        summary.error_codes.append("INDEX_METADATA_CHANGED")
                else:
                    pending.append(record)
            for offset in range(0, len(pending), self.settings.embedding_batch_size):
                batch = pending[offset:offset + self.settings.embedding_batch_size]
                try:
                    vectors = self.provider.embed_documents([record.text for record in batch])
                    self.store.upsert(batch, vectors)
                    verified = {record.chunk_id: record for record in self.store.records(ids=[record.chunk_id for record in batch])}
                    for record in batch:
                        if verified.get(record.chunk_id) != record:
                            summary.failed_chunks += 1
                            summary.error_codes.append("INDEX_VERIFICATION_FAILED")
                        elif record.chunk_id in existing:
                            summary.updated_chunks += 1
                        else:
                            summary.newly_indexed_chunks += 1
                except AppError as error:
                    summary.failed_chunks += len(pending) - offset
                    summary.error_codes.append(error.code)
                    break
                except Exception:
                    summary.failed_chunks += len(pending) - offset
                    summary.error_codes.append("INDEX_WRITE_FAILED")
                    break
            if summary.failed_chunks:
                summary.status = "partial" if summary.total_chunks > summary.failed_chunks else "failed"
            summary.error_codes = sorted(set(summary.error_codes))
            return summary

    def index_company(self, db: Session, ticker: str) -> list[IndexSummary]:
        company = get_company(db, ticker)
        filings = db.scalars(select(Filing).where(
            Filing.company_cik == company.cik, Filing.status == FilingStatus.COMPLETED,
        ).order_by(Filing.filing_date.desc())).all()
        if not filings:
            raise AppError(404, "DOCUMENT_NOT_FOUND", "No completed filings found for this company")
        return [self.index_filing(db, filing.id) for filing in filings]
