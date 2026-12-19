from dataclasses import dataclass
from functools import lru_cache
from ipaddress import ip_address

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.rag.embeddings import create_embeddings
from app.rag.hybrid_search import HybridSearch
from app.rag.indexer import DocumentIndexer
from app.rag.vector_store import VectorStore
from app.services.rag_service import RagService
from app.services.storage import LocalStorage


@dataclass
class AIService:
    store: VectorStore
    indexer: DocumentIndexer
    search: HybridSearch
    rag: RagService


def require_local_ai(request: Request, settings: Settings = Depends(get_settings)):
    try:
        local = request.client is not None and ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    if not (settings.ai_enabled and settings.app_env.lower() == "development" and local):
        raise AppError(403, "AI_DISABLED", "AI endpoints are enabled only for local development")


@lru_cache
def get_ai_service() -> AIService:
    settings = get_settings()
    embeddings = create_embeddings(settings)
    store = VectorStore(settings, embeddings)
    indexer = DocumentIndexer(settings, LocalStorage(settings.storage_root), embeddings, store)
    search = HybridSearch(settings, store, embeddings)
    return AIService(store, indexer, search, RagService(settings, search))
