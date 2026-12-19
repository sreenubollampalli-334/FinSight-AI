from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorStore


def semantic_search(store: VectorStore, provider: EmbeddingProvider, query: str, filters: dict, limit: int):
    vector = provider.embed_query(query)
    return sorted(store.query(vector, filters, limit), key=lambda item: (item[1], item[0].chunk_id))
