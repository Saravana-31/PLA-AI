from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, model_validator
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
    supabase_service_role_key: SecretStr | None = Field(
        default=None,
        validation_alias="SUPABASE_SERVICE_ROLE_KEY",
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
    retrieval_top_k: int = Field(default=5, ge=1, le=20, validation_alias="RETRIEVAL_TOP_K")
    retrieval_similarity_threshold: float = Field(
        default=0.79,
        ge=0,
        le=1,
        validation_alias="RETRIEVAL_SIMILARITY_THRESHOLD",
    )
    rag_max_context_tokens: int = Field(
        default=6000,
        ge=500,
        le=16000,
        validation_alias="RAG_MAX_CONTEXT_TOKENS",
    )
    max_chat_message_chars: int = Field(
        default=8000,
        ge=1,
        le=8000,
        validation_alias="MAX_CHAT_MESSAGE_CHARS",
    )
    llm_provider: Literal["groq", "ollama"] = Field(
        default="groq",
        validation_alias="LLM_PROVIDER",
    )
    groq_api_key: SecretStr | None = Field(default=None, validation_alias="GROQ_API_KEY")
    groq_model: str | None = Field(default=None, validation_alias="GROQ_MODEL")
    ollama_base_url: AnyHttpUrl = Field(
        default="http://127.0.0.1:11434",
        validation_alias="OLLAMA_BASE_URL",
    )
    ollama_model: str | None = Field(default=None, validation_alias="OLLAMA_MODEL")
    llm_timeout_seconds: float = Field(
        default=60,
        gt=0,
        le=180,
        validation_alias="LLM_TIMEOUT_SECONDS",
    )
    conversation_history_messages: int = Field(
        default=8,
        ge=0,
        le=20,
        validation_alias="CONVERSATION_HISTORY_MESSAGES",
    )

    @model_validator(mode="after")
    def validate_document_pipeline_settings(self) -> "Settings":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("Chunk overlap must be smaller than chunk size.")
        if self.embedding_dimensions != 384:
            raise ValueError("The configured document migration requires 384-dimensional embeddings.")
        if self.groq_model is not None and not self.groq_model.strip():
            raise ValueError("GROQ_MODEL cannot be empty.")
        if self.ollama_model is not None and not self.ollama_model.strip():
            raise ValueError("OLLAMA_MODEL cannot be empty.")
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
