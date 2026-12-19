from dataclasses import dataclass
import os
from threading import RLock
from uuid import uuid4

from app.config import Settings
from app.core.exceptions import AppError
from app.rag.embeddings import EmbeddingProvider, validate_batch, validate_vector
from app.schemas.rag import IndexStatus

WINDOWS_BUFFER_SIZE = 5000


@dataclass(frozen=True)
class VectorRecord:
    chunk_id: str
    text: str
    metadata: dict


def chroma_where(filters: dict) -> dict | None:
    clauses = [{key: value} for key, value in filters.items() if value is not None]
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


class VectorStore:
    def __init__(self, settings: Settings, provider: EmbeddingProvider):
        if settings.vector_store.lower() != "chroma":
            raise AppError(503, "VECTOR_STORE_UNSUPPORTED", "Unsupported vector store")
        import chromadb
        from chromadb.config import Settings as ChromaSettings
        from chromadb.errors import NotFoundError

        self.name = settings.chroma_collection_name
        self.provider_id = provider.provider_id
        self.model_id = provider.model_id
        self.lock = RLock()
        settings.chroma_persist_directory.mkdir(parents=True, exist_ok=True)
        # The Python segment API avoids a native HNSW access violation on Windows.
        self.windows = os.name == "nt"
        options = {"chroma_api_impl": "chromadb.api.segment.SegmentAPI"} if self.windows else {}
        self.client = chromadb.PersistentClient(
            path=str(settings.chroma_persist_directory),
            settings=ChromaSettings(anonymized_telemetry=False, **options),
        )
        try:
            self.collection = self.client.get_collection(self.name, embedding_function=None)
        except NotFoundError:
            metadata = {"embedding_provider": self.provider_id, "embedding_model": self.model_id, "revision": "initial"}
            if self.windows:
                metadata.update({
                    "hnsw:space": "cosine", "hnsw:num_threads": 1,
                    "hnsw:batch_size": WINDOWS_BUFFER_SIZE, "hnsw:sync_threshold": WINDOWS_BUFFER_SIZE * 2,
                })
            self.collection = self.client.get_or_create_collection(
                self.name, embedding_function=None,
                metadata=metadata,
                configuration={"hnsw": {"space": "cosine"}},
            )
        self._check_compatibility()

    def _refresh_collection(self) -> None:
        self.collection = self.client.get_collection(self.name, embedding_function=None)
        self._check_compatibility()

    def _check_compatibility(self) -> None:
        metadata = self.collection.metadata or {}
        if metadata.get("embedding_provider") != self.provider_id or metadata.get("embedding_model") != self.model_id:
            raise AppError(409, "COLLECTION_MODEL_MISMATCH", "Use a separate collection for this embedding provider and model")
        if self.collection.count() and not self.dimension:
            raise AppError(409, "COLLECTION_DIMENSION_UNKNOWN", "Existing collection has no verified embedding dimension")

    @property
    def dimension(self) -> int | None:
        return (self.collection.metadata or {}).get("embedding_dimension")

    def _records(self, result: dict) -> list[VectorRecord]:
        return [
            VectorRecord(chunk_id, text, metadata)
            for chunk_id, text, metadata in zip(result["ids"], result["documents"], result["metadatas"])
        ]

    def records(self, filters: dict | None = None, ids: list[str] | None = None) -> list[VectorRecord]:
        with self.lock:
            where = chroma_where(filters or {})
            if ids is not None:
                if not ids:
                    return []
                return self._records(self.collection.get(ids=ids, where=where, include=["documents", "metadatas"]))
            records = []
            while True:
                page = self._records(self.collection.get(
                    where=where, limit=1000, offset=len(records), include=["documents", "metadatas"]
                ))
                records.extend(page)
                if len(page) < 1000:
                    break
            return records

    def upsert(self, records: list[VectorRecord], vectors: list[list[float]]) -> None:
        if not records:
            return
        with self.lock:
            self._refresh_collection()
            vectors = validate_batch(vectors, len(records), self.dimension)
            if self.windows:
                existing = self.records(ids=[record.chunk_id for record in records])
                if self.collection.count() + len(records) - len(existing) >= WINDOWS_BUFFER_SIZE:
                    raise AppError(409, "COLLECTION_CAPACITY", "Windows local collection is at its safe capacity; use a separate collection")
            metadata = dict(self.collection.metadata or {})
            metadata.pop("hnsw:space", None)
            if self.dimension is None:
                metadata["embedding_dimension"] = len(vectors[0])
                self.collection.modify(metadata=metadata)
            self.collection.upsert(
                ids=[record.chunk_id for record in records], documents=[record.text for record in records],
                metadatas=[record.metadata for record in records], embeddings=vectors,
            )
            self._mark_changed()

    def update_metadata(self, record: VectorRecord) -> None:
        with self.lock:
            self.collection.update(ids=[record.chunk_id], metadatas=[record.metadata])
            self._mark_changed()

    def _mark_changed(self) -> None:
        metadata = dict(self.collection.metadata or {})
        metadata.pop("hnsw:space", None)
        metadata["revision"] = str(uuid4())
        self.collection.modify(metadata=metadata)

    def revision(self) -> tuple[int, str]:
        with self.lock:
            self._refresh_collection()
            return self.collection.count(), (self.collection.metadata or {}).get("revision", "")

    def query(self, vector: list[float], filters: dict, limit: int) -> list[tuple[VectorRecord, float]]:
        with self.lock:
            self._refresh_collection()
            if not self.collection.count():
                return []
            vector = validate_vector(vector, self.dimension)
            response = self.collection.query(
                query_embeddings=[vector], n_results=min(limit, self.collection.count()),
                where=chroma_where(filters), include=["documents", "metadatas", "distances"],
            )
            return [
                (VectorRecord(chunk_id, text, metadata), float(distance))
                for chunk_id, text, metadata, distance in zip(
                    response["ids"][0], response["documents"][0], response["metadatas"][0], response["distances"][0]
                )
            ]

    def status(self) -> IndexStatus:
        with self.lock:
            self._refresh_collection()
            records = self.records()
            return IndexStatus(
                collection_name=self.name, embedding_provider=self.provider_id, embedding_model=self.model_id,
                embedding_dimension=self.dimension, total_indexed_chunks=len(records),
                indexed_companies=sorted({record.metadata["ticker"] for record in records}),
                indexed_filings=sorted({record.metadata["accession_number"] for record in records}),
            )
