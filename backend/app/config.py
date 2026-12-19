from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "FinSight AI"
    app_env: str = "development"
    db_host: str = "localhost"
    db_port: int = Field(default=3306, ge=1, le=65535)
    db_name: str = "finsight_ai"
    db_user: str = "root"
    db_password: SecretStr = SecretStr("")
    jwt_secret: SecretStr = SecretStr("")
    groq_api_key: SecretStr = SecretStr("")
    google_api_key: SecretStr = SecretStr("")
    llm_provider: str = "groq"
    embedding_provider: str = "google"
    ai_enabled: bool = False
    groq_model: str = "openai/gpt-oss-120b"
    llm_temperature: float = Field(default=0.1, ge=0, le=1)
    llm_max_tokens: int = Field(default=1800, ge=256, le=4096)
    embedding_model: str = "models/gemini-embedding-001"
    embedding_batch_size: int = Field(default=8, ge=1, le=50)
    embedding_tokens_per_minute: int = Field(default=12000, ge=1000, le=1000000)
    huggingface_model_path: Path | None = None
    ai_timeout_seconds: float = Field(default=30, gt=0, le=120)
    ai_retry_limit: int = Field(default=1, ge=0, le=3)
    chroma_persist_directory: Path = BACKEND_DIR.parent / "storage" / "chroma" / "local"
    chroma_collection_name: str = Field(default="finsight-financial-v1", min_length=3, max_length=63, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*[a-zA-Z0-9]$")
    retrieval_top_k: int = Field(default=6, ge=1, le=12)
    retrieval_candidate_k: int = Field(default=20, ge=1, le=100)
    rrf_k: int = Field(default=60, ge=1, le=1000)
    rag_context_chars: int = Field(default=22000, ge=2000, le=50000)
    vector_store: str = "chroma"
    storage_provider: str = "local"
    sec_user_agent: str = ""
    sec_timeout_seconds: float = Field(default=20, gt=0, le=60)
    sec_max_response_bytes: int = Field(default=30_000_000, ge=1024, le=100_000_000)
    sec_requests_per_second: float = Field(default=4, gt=0, le=5)
    sec_retry_limit: int = Field(default=2, ge=0, le=3)
    sec_cache_seconds: int = Field(default=3600, ge=0)
    storage_root: Path = BACKEND_DIR.parent / "storage"
    chunk_size: int = Field(default=700, ge=100, le=2000)
    chunk_overlap: int = Field(default=100, ge=0, le=500)
    ingestion_enabled: bool = False
    max_retries: int = Field(default=2, ge=0, le=5)
    max_model_calls: int = Field(default=12, ge=1, le=40)
    max_tool_calls: int = Field(default=16, ge=1, le=40)
    max_research_seconds: float = Field(default=90, gt=0, le=300)
    max_retrieval_queries: int = Field(default=8, ge=1, le=20)
    max_evidence_passages: int = Field(default=18, ge=1, le=40)
    max_research_context_tokens: int = Field(default=16000, ge=2000, le=50000)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_issuer: str = "finsight"
    jwt_audience: str = "finsight-api"
    access_token_expire_minutes: int = Field(15, ge=1, le=60)
    refresh_token_expire_days: int = Field(7, ge=1, le=90)
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cors_origins: list[str] = Field(default=["http://localhost:5173"], validation_alias=AliasChoices("CORS_ALLOWED_ORIGINS", "cors_origins"))
    checkpoint_db_path: Path = BACKEND_DIR.parent / "storage" / "checkpoints" / "research.sqlite3"
    max_conversation_messages: int = Field(8, ge=1, le=20)
    max_conversation_context_tokens: int = Field(4000, ge=100, le=12000)
    max_conversation_summary_chars: int = Field(6000, ge=100, le=20000)
    max_retained_conversation_context: int = Field(12000, ge=100, le=50000)
    max_concurrent_research_jobs: int = Field(2, ge=1, le=8)
    max_pending_research_jobs: int = Field(16, ge=1, le=100)
    sse_heartbeat_seconds: float = Field(15, ge=1, le=60)
    max_request_bytes: int = Field(65536, ge=4096, le=1048576)
    auth_rate_limit: int = Field(20, ge=1, le=120)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @field_validator("storage_root", "chroma_persist_directory", "huggingface_model_path", "checkpoint_db_path")
    @classmethod
    def resolve_storage_root(cls, path: Path | None) -> Path | None:
        return (BACKEND_DIR.parent / path).resolve() if path is not None else None

    @field_validator("retrieval_candidate_k")
    @classmethod
    def validate_candidate_limit(cls, value: int, info) -> int:
        if value < info.data.get("retrieval_top_k", 6):
            raise ValueError("Retrieval candidate limit must be at least the top-k limit")
        return value

    @field_validator("chunk_overlap")
    @classmethod
    def validate_chunk_overlap(cls, value: int, info) -> int:
        if value >= info.data.get("chunk_size", 700):
            raise ValueError("Chunk overlap must be smaller than chunk size")
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, origins: list[str]) -> list[str]:
        if any("*" in origin for origin in origins):
            raise ValueError("CORS origins must be explicit")
        return origins

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        return value.upper()

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="mysql+pymysql",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query={"charset": "utf8mb4"},
        )


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValueError:
        raise RuntimeError("Invalid application environment configuration") from None
