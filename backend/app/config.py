from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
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
    max_retries: int = Field(default=3, ge=0)
    max_model_calls: int = Field(default=10, ge=1)
    cors_origins: list[str] = ["http://localhost:5173"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @field_validator("storage_root")
    @classmethod
    def resolve_storage_root(cls, path: Path) -> Path:
        return (BACKEND_DIR.parent / path).resolve()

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
