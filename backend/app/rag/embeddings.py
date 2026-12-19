import math
from numbers import Real
from threading import Lock
from time import monotonic, sleep
from typing import Protocol

from app.config import Settings
from app.core.exceptions import AppError
from app.llm.base import provider_call


class EmbeddingProvider(Protocol):
    provider_id: str
    model_id: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def validate_vector(vector, dimension: int | None = None) -> list[float]:
    if not isinstance(vector, (list, tuple)) or not vector:
        raise AppError(502, "EMBEDDING_INVALID", "Embedding provider returned an empty or invalid vector")
    if dimension is not None and len(vector) != dimension:
        raise AppError(409, "EMBEDDING_DIMENSION_MISMATCH", "Embedding dimension differs from the collection")
    if any(isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) for value in vector):
        raise AppError(502, "EMBEDDING_INVALID", "Embedding provider returned a non-finite or invalid vector")
    if not any(vector):
        raise AppError(502, "EMBEDDING_INVALID", "Embedding provider returned a zero vector")
    return [float(value) for value in vector]


def validate_batch(vectors, count: int, dimension: int | None = None) -> list[list[float]]:
    if not isinstance(vectors, (list, tuple)) or len(vectors) != count:
        raise AppError(502, "EMBEDDING_INVALID", "Embedding count does not match requested documents")
    if not vectors:
        return []
    first = validate_vector(vectors[0], dimension)
    return [first] + [validate_vector(vector, len(first)) for vector in vectors[1:]]


class GoogleEmbeddings:
    provider_id = "google"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model_id = settings.embedding_model
        self._client = None
        self._rate_lock = Lock()
        self._next_request = 0.0

    def _pace(self, texts: list[str]) -> None:
        # Conservative character-based estimate to spread document batches across free-tier quota.
        estimated_tokens = sum(max(1, len(text) // 3) for text in texts)
        with self._rate_lock:
            delay = self._next_request - monotonic()
            if delay > 0:
                sleep(delay)
            self._next_request = monotonic() + max(0.75, estimated_tokens * 60 / self.settings.embedding_tokens_per_minute)

    def _get_client(self):
        if not self.settings.google_api_key.get_secret_value().strip():
            raise AppError(503, "GOOGLE_KEY_REQUIRED", "Configure GOOGLE_API_KEY to embed text")
        if self._client is None:
            from google.genai import types
            from langchain_google_genai import GoogleGenerativeAIEmbeddings
            self._client = GoogleGenerativeAIEmbeddings(
                model=self.model_id,
                google_api_key=self.settings.google_api_key,
                vertexai=False,
                client_args={"http_options": types.HttpOptions(
                    timeout=int(self.settings.ai_timeout_seconds * 1000),
                    retry_options=types.HttpRetryOptions(attempts=1),
                )},
            )
        return self._client

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        results = []
        for start in range(0, len(texts), self.settings.embedding_batch_size):
            batch = texts[start:start + self.settings.embedding_batch_size]
            self._pace(batch)
            vectors = provider_call(
                lambda: self._get_client().embed_documents(batch, batch_size=len(batch), task_type="RETRIEVAL_DOCUMENT"),
                "GOOGLE", self.settings.ai_retry_limit,
            )
            results.extend(validate_batch(vectors, len(batch), len(results[0]) if results else None))
        return results

    def embed_query(self, text: str) -> list[float]:
        self._pace([text])
        return validate_vector(provider_call(
            lambda: self._get_client().embed_query(text, task_type="RETRIEVAL_QUERY"),
            "GOOGLE", self.settings.ai_retry_limit,
        ))


class HuggingFaceEmbeddings:
    provider_id = "huggingface"
    model_id = "sentence-transformers/all-MiniLM-L6-v2"

    def __init__(self, settings: Settings):
        self.settings = settings
        self._model = None
        if settings.embedding_model not in {self.model_id, "all-MiniLM-L6-v2"}:
            raise AppError(503, "EMBEDDING_MODEL_UNSUPPORTED", "Configure the all-MiniLM-L6-v2 embedding model")

    def _get_model(self):
        path = self.settings.huggingface_model_path
        if path is None or not path.is_dir():
            raise AppError(503, "LOCAL_MODEL_REQUIRED", "Configure an existing local Hugging Face model directory")
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError:
                raise AppError(503, "LOCAL_MODEL_DEPENDENCY", "Install the optional sentence-transformers dependency") from None
            self._model = SentenceTransformer(str(path), local_files_only=True)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        def encode():
            return self._get_model().encode(
                texts, batch_size=self.settings.embedding_batch_size, normalize_embeddings=True
            ).tolist()
        return validate_batch(provider_call(encode, "HUGGINGFACE", 0), len(texts), 384)

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def create_embeddings(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider.lower() == "google":
        return GoogleEmbeddings(settings)
    if settings.embedding_provider.lower() == "huggingface":
        return HuggingFaceEmbeddings(settings)
    raise AppError(503, "EMBEDDING_PROVIDER_UNSUPPORTED", "Unsupported embedding provider")
