"""Explicit local vector-index administration."""
import argparse

from app.config import get_settings
from app.core.exceptions import AppError
from app.database.session import SessionLocal
from app.rag.embeddings import create_embeddings
from app.rag.indexer import DocumentIndexer
from app.rag.vector_store import VectorStore
from app.services.storage import LocalStorage


def main() -> int:
    parser = argparse.ArgumentParser(description="FinSight vector indexing")
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index")
    selector = index.add_mutually_exclusive_group(required=True)
    selector.add_argument("--filing-id")
    selector.add_argument("--ticker")
    commands.add_parser("status")
    args = parser.parse_args()
    settings = get_settings()
    try:
        if not settings.ai_enabled or settings.app_env.lower() != "development":
            raise AppError(403, "AI_DISABLED", "Enable AI for local development")
        provider = create_embeddings(settings)
        store = VectorStore(settings, provider)
        if args.command == "status":
            print(store.status().model_dump_json(indent=2))
            return 0
        indexer = DocumentIndexer(settings, LocalStorage(settings.storage_root), provider, store)
        with SessionLocal() as db:
            results = [indexer.index_filing(db, args.filing_id)] if args.filing_id else indexer.index_company(db, args.ticker)
            for result in results:
                print(result.model_dump_json(indent=2))
        return 0 if results and all(result.status == "completed" for result in results) else 1
    except AppError as error:
        print(f"{error.code}: {error.message}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
