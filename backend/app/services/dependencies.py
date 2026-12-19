from functools import lru_cache

from app.config import get_settings
from app.services.ingestion import IngestionService
from app.services.sec import SecClient
from app.services.storage import LocalStorage


@lru_cache
def get_ingestion_service() -> IngestionService:
    settings = get_settings()
    storage = LocalStorage(settings.storage_root)
    return IngestionService(settings, storage, SecClient(settings, storage))
