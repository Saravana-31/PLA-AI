import logging
import time
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.embeddings.embedding_service import EmbeddingInputTooLong, EmbeddingService
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.retrieval.keyword_query import keyword_search_query
from app.rag.retrieval.reranker import CrossEncoderReranker
from app.rag.retrieval.rrf import reciprocal_rank_fusion
from app.schemas.conversation import RetrievalFilters
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

logger = logging.getLogger(__name__)
SEMANTIC_SEARCH_PATH = "/rest/v1/rpc/search_document_chunks"
FILTERED_SEMANTIC_SEARCH_PATH = "/rest/v1/rpc/search_document_chunks_filtered"
KEYWORD_SEARCH_PATH = "/rest/v1/rpc/search_document_chunks_keyword"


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
    semantic_match: bool = True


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
        self._reranker = CrossEncoderReranker(
            settings.reranker_model_name,
            settings.reranker_candidate_count,
        )

    async def retrieve(
        self,
        user: VerifiedUser,
        access_token: str,
        query: str,
        filters: RetrievalFilters | None = None,
    ) -> list[RetrievedChunk]:
        if not query.strip():
            raise ValueError("A non-empty query is required.")
        started = time.perf_counter()
        try:
            vector = await run_in_threadpool(self._embedding.embed_query, query)
        except EmbeddingInputTooLong as error:
            raise RetrievalError(str(error), 422) from error
        except (RuntimeError, ValueError) as error:
            raise RetrievalError("Query embedding could not be generated.", 503) from error

        vector_literal = "[" + ",".join(str(value) for value in vector) + "]"
        filter_payload = self._filter_payload(filters)
        has_filters = bool(filter_payload)
        retrieval_mode = self._settings.effective_retrieval_mode
        semantic_chunks = await self._search(
            user,
            access_token,
            FILTERED_SEMANTIC_SEARCH_PATH if has_filters else SEMANTIC_SEARCH_PATH,
            {
                "p_query_embedding": vector_literal,
                "p_match_count": (
                    self._settings.semantic_candidate_count
                    if retrieval_mode != "semantic_only"
                    else self._settings.retrieval_top_k
                ),
                "p_similarity_threshold": self._settings.retrieval_similarity_threshold,
                **filter_payload,
            },
            semantic_match=True,
        )
        if retrieval_mode == "semantic_only":
            self._log_retrieval(retrieval_mode, started, len(semantic_chunks), 0, None)
            return semantic_chunks
        keyword_query = keyword_search_query(query.strip())
        if keyword_query is None:
            self._log_retrieval(retrieval_mode, started, len(semantic_chunks), 0, None)
            return semantic_chunks[: self._settings.retrieval_top_k]
        try:
            keyword_chunks = await self._search(
                user,
                access_token,
                KEYWORD_SEARCH_PATH,
                {
                    "p_query": keyword_query,
                    "p_match_count": self._settings.keyword_candidate_count,
                    **filter_payload,
                },
                semantic_match=False,
            )
        except RetrievalError as error:
            if error.status_code != 404:
                raise
            logger.warning(
                "Keyword search is unavailable. Semantic retrieval remains in use."
            )
            self._log_retrieval(retrieval_mode, started, len(semantic_chunks), 0, None)
            return semantic_chunks[: self._settings.retrieval_top_k]
        fused_candidates = [
            chunk
            for chunk, _ in reciprocal_rank_fusion(
                [semantic_chunks, keyword_chunks],
                chunk_id=lambda chunk: chunk.chunk_id,
                semantic_match=lambda chunk: chunk.semantic_match,
                constant=self._settings.retrieval_rrf_constant,
            )
        ]
        fused = fused_candidates[: self._settings.retrieval_top_k]
        rerank_ms: float | None = None
        if retrieval_mode == "hybrid_with_reranking" and fused:
            rerank_started = time.perf_counter()
            try:
                rerank_candidates = fused_candidates[: self._settings.reranker_candidate_count]
                fused = await run_in_threadpool(
                    self._reranker.rerank,
                    query,
                    rerank_candidates,
                )
                fused = fused[: self._settings.retrieval_top_k]
                rerank_ms = (time.perf_counter() - rerank_started) * 1000
            except Exception as error:
                logger.warning(
                    "Optional reranking failed; keeping the fused ranking.",
                    extra={"error_type": type(error).__name__},
                )
                rerank_ms = (time.perf_counter() - rerank_started) * 1000
        self._log_retrieval(
            retrieval_mode,
            started,
            len(semantic_chunks),
            len(keyword_chunks),
            rerank_ms,
        )
        return fused

    @staticmethod
    def _filter_payload(filters: RetrievalFilters | None) -> dict[str, Any]:
        if filters is None:
            return {}
        payload: dict[str, Any] = {}
        if filters.document_ids:
            payload["p_document_ids"] = [str(document_id) for document_id in filters.document_ids]
        if filters.mime_type is not None:
            payload["p_mime_type"] = filters.mime_type
        if filters.created_after is not None:
            payload["p_created_after"] = filters.created_after.isoformat()
        if filters.created_before is not None:
            payload["p_created_before"] = filters.created_before.isoformat()
        return payload

    @staticmethod
    def _log_retrieval(
        mode: str,
        started: float,
        semantic_candidates: int,
        keyword_candidates: int,
        rerank_ms: float | None,
    ) -> None:
        logger.info(
            "Document retrieval completed.",
            extra={
                "retrieval_mode": mode,
                "semantic_candidate_count": semantic_candidates,
                "keyword_candidate_count": keyword_candidates,
                "retrieval_latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "reranking_latency_ms": round(rerank_ms, 2) if rerank_ms is not None else None,
            },
        )

    async def _search(
        self,
        user: VerifiedUser,
        access_token: str,
        path: str,
        payload: dict[str, Any],
        *,
        semantic_match: bool,
    ) -> list[RetrievedChunk]:
        if "user_id" in payload or "p_user_id" in payload:
            raise RetrievalError("Document search cannot accept an owner override.", 403)
        try:
            records = await self._rest.request(
                "POST",
                path,
                user,
                access_token,
                json=payload,
            )
        except SupabaseRestError as error:
            raise RetrievalError(
                "Document search is temporarily unavailable.",
                error.status_code,
            ) from error
        return self._parse_chunks(records, semantic_match=semantic_match)

    @staticmethod
    def _parse_chunks(records: Any, *, semantic_match: bool) -> list[RetrievedChunk]:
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
            if not semantic_match:
                chunk = chunk.model_copy(update={"semantic_match": False})
            if chunk.content.strip():
                chunks.append(chunk)
        return chunks
