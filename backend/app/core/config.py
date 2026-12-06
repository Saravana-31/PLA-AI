from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from pydantic import AnyHttpUrl, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    supabase_url: AnyHttpUrl | None = Field(default=None, validation_alias="SUPABASE_URL")
    supabase_publishable_key: str | None = Field(
        default=None,
        validation_alias="SUPABASE_PUBLISHABLE_KEY",
    )
    supabase_jwks_url: AnyHttpUrl | None = Field(default=None, validation_alias="SUPABASE_JWKS_URL")
    supabase_jwt_issuer: str | None = Field(default=None, validation_alias="SUPABASE_JWT_ISSUER")
    supabase_jwt_audience: str = Field(
        default="authenticated",
        validation_alias="SUPABASE_JWT_AUDIENCE",
    )
    cors_allowed_origins_raw: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        validation_alias="CORS_ALLOWED_ORIGINS",
    )
    jwks_cache_seconds: int = Field(default=3600, ge=60, le=86400)
    http_timeout_seconds: float = Field(default=5, gt=0, le=30)
    storage_timeout_seconds: float = Field(
        default=120,
        gt=0,
        le=300,
        validation_alias="STORAGE_TIMEOUT_SECONDS",
    )
    document_storage_bucket: str = Field(
        default="personal-documents",
        validation_alias="DOCUMENT_STORAGE_BUCKET",
    )
    max_upload_size_bytes: int = Field(
        default=15 * 1024 * 1024,
        ge=1,
        validation_alias="MAX_UPLOAD_SIZE_BYTES",
    )
    embedding_model_name: str = Field(
        default="intfloat/multilingual-e5-small",
        validation_alias="EMBEDDING_MODEL_NAME",
    )
    embedding_dimensions: int = Field(default=384, ge=1, validation_alias="EMBEDDING_DIMENSIONS")
    chunk_size_tokens: int = Field(default=500, ge=1, validation_alias="CHUNK_SIZE_TOKENS")
    chunk_overlap_tokens: int = Field(default=80, ge=0, validation_alias="CHUNK_OVERLAP_TOKENS")
    embedding_batch_size: int = Field(default=16, ge=1, validation_alias="EMBEDDING_BATCH_SIZE")

    @model_validator(mode="after")
    def validate_document_pipeline_settings(self) -> "Settings":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("Chunk overlap must be smaller than chunk size.")
        if self.embedding_dimensions != 384:
            raise ValueError("The configured document migration requires 384-dimensional embeddings.")
        return self

    @property
    def cors_allowed_origins(self) -> Sequence[str]:
        return tuple(origin.strip() for origin in self.cors_allowed_origins_raw.split(",") if origin.strip())

    @property
    def jwt_issuer(self) -> str | None:
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer.rstrip("/")
        if self.supabase_url:
            return f"{str(self.supabase_url).rstrip('/')}/auth/v1"
        return None

    @property
    def jwks_url(self) -> str | None:
        if self.supabase_jwks_url:
            return str(self.supabase_jwks_url)
        if self.supabase_url:
            return f"{str(self.supabase_url).rstrip('/')}/auth/v1/.well-known/jwks.json"
        return None


@lru_cache
def get_settings() -> Settings:
    return Settings()
