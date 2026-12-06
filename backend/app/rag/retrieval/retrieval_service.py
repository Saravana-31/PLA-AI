from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.embeddings.embedding_service import EmbeddingInputTooLong, EmbeddingService
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService


class RetrievalError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        self.status_code = status_code
        super().__init__(message)


class RetrievedChunk(BaseModel):
    model_config = ConfigDict(extra="ignore")

    chunk_id: UUID
    document_id: UUID
    document_title: str = Field(min_length=1, max_length=512)
    content: str = Field(min_length=1)
    similarity: float = Field(ge=-1, le=1)
    page_number: int | None = Field(default=None, ge=1)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalService:
    def __init__(
        self,
        settings: Settings,
        model_manager: EmbeddingModelManager,
        rest: SupabaseRestService | None = None,
    ) -> None:
        self._settings = settings
        self._embedding = EmbeddingService(settings, model_manager)
        self._rest = rest or SupabaseRestService(settings)

    async def retrieve(
        self,
        user: VerifiedUser,
        access_token: str,
        query: str,
    ) -> list[RetrievedChunk]:
        if not query.strip():
            raise ValueError("A non-empty query is required.")
        try:
            vector = await run_in_threadpool(self._embedding.embed_query, query)
        except EmbeddingInputTooLong as error:
            raise RetrievalError(str(error), 422) from error
        except (RuntimeError, ValueError) as error:
            raise RetrievalError("Query embedding could not be generated.", 503) from error

        vector_literal = "[" + ",".join(str(value) for value in vector) + "]"
        try:
            records = await self._rest.request(
                "POST",
                "/rest/v1/rpc/search_document_chunks",
                user,
                access_token,
                json={
                    "p_query_embedding": vector_literal,
                    "p_match_count": self._settings.retrieval_top_k,
                    "p_similarity_threshold": self._settings.retrieval_similarity_threshold,
                },
            )
        except SupabaseRestError as error:
            raise RetrievalError("Document search is temporarily unavailable.", error.status_code) from error

        if not isinstance(records, list):
            raise RetrievalError("Document search returned an invalid response.")
        chunks: list[RetrievedChunk] = []
        for record in records:
            if not isinstance(record, dict):
                raise RetrievalError("Document search returned invalid chunk data.")
            try:
                chunk = RetrievedChunk.model_validate(record)
            except ValueError as error:
                raise RetrievalError("Document search returned invalid chunk data.") from error
            if chunk.content.strip():
                chunks.append(chunk)
        return chunks
