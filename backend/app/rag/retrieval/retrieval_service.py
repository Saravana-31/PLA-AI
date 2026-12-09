import logging
import time
from typing import Any, Literal
from uuid import UUID, uuid5, NAMESPACE_URL

from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.embeddings.embedding_service import EmbeddingInputTooLong, EmbeddingService
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.retrieval.diagnostics import (
    DiagnosticSummary,
    StrategyDiagnostic,
    classify_supabase_error,
)
from app.rag.retrieval.evidence_resolution import (
    EvidenceResolutionService,
    ResolvedEvidence,
    RetrievedChunk,
)
from app.rag.retrieval.hall_retrieval import HallRetrievalService
from app.rag.retrieval.identifier_retrieval import (
    IdentifierMatch,
    IdentifierRetrievalResult,
    IdentifierRetrievalService,
)
from app.rag.retrieval.keyword_query import keyword_search_query
from app.rag.retrieval.keyword_retrieval import (
    KEYWORD_SEARCH_PATH,
    KeywordRetrievalError,
    KeywordRetrievalService,
)
from app.rag.retrieval.metadata_retrieval import (
    MetadataRetrievalResult,
    MetadataRetrievalService,
)
from app.rag.retrieval.query_understanding import (
    QueryAnalysis,
    QueryUnderstandingService,
)
from app.rag.retrieval.reranker import CrossEncoderReranker
from app.rag.retrieval.rrf import reciprocal_rank_fusion
from app.schemas.conversation import RetrievalFilters
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

logger = logging.getLogger(__name__)
SEMANTIC_SEARCH_PATH = "/rest/v1/rpc/search_document_chunks"
FILTERED_SEMANTIC_SEARCH_PATH = "/rest/v1/rpc/search_document_chunks_filtered"


class RetrievalError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        self.status_code = status_code
        super().__init__(message)


class OrchestratedRetrievalResult(BaseModel):
    analysis: QueryAnalysis
    evidence: ResolvedEvidence


class RetrievalService:
    """Multi-strategy retrieval orchestrator preserving semantic-only and hybrid flows."""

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
        self._query_understanding = QueryUnderstandingService()
        self._keyword_service = KeywordRetrievalService(settings, self._rest)
        self._identifier_service = IdentifierRetrievalService(settings, self._rest)
        self._hall_service = HallRetrievalService(settings, self._rest)
        self._metadata_service = MetadataRetrievalService(settings, self._rest)
        self._evidence_resolver = EvidenceResolutionService(settings, self._rest)

    async def retrieve(
        self,
        user: VerifiedUser,
        access_token: str,
        query: str,
        filters: RetrievalFilters | None = None,
    ) -> list[RetrievedChunk]:
        """Backward-compatible chunk retrieval supporting semantic_only, hybrid, and reranking."""
        if not query.strip():
            raise ValueError("A non-empty query is required.")
        retrieval_mode = self._settings.effective_retrieval_mode
        chunks, _ = await self._run_chunk_pipeline(
            user,
            access_token,
            query,
            mode=retrieval_mode,
            filters=filters,
        )
        return chunks

    async def orchestrate(
        self,
        user: VerifiedUser,
        access_token: str,
        query: str,
        *,
        history: list[dict[str, str]] | None = None,
        filters: RetrievalFilters | None = None,
        analysis: QueryAnalysis | None = None,
    ) -> OrchestratedRetrievalResult:
        """Execute query-aware multi-strategy retrieval and resolve evidence."""
        if not query.strip():
            raise ValueError("A non-empty query is required.")

        query_analysis = analysis or self._query_understanding.analyze(
            query,
            history=history,
            configured_mode=self._settings.effective_retrieval_mode,
        )
        effective_query = query_analysis.resolved_query
        strategy_diagnostics: list[StrategyDiagnostic] = []
        fallback_used = False

        if query_analysis.intent == "metadata" and query_analysis.metadata_query is not None:
            try:
                metadata_result = await self._metadata_service.query(
                    user,
                    access_token,
                    query_analysis.metadata_query,
                    filters=filters,
                )
            except SupabaseRestError as error:
                raise RetrievalError(
                    "Document metadata search is temporarily unavailable.",
                    error.status_code,
                ) from error
            strategy_diagnostics.append(metadata_result.diagnostic)
            if metadata_result.diagnostic.outcome == "degraded":
                fallback_used = True
            resolved = await self._evidence_resolver.resolve(
                user,
                access_token,
                analysis=query_analysis,
                chunks=[],
                diagnostics=DiagnosticSummary(
                    query_intent=query_analysis.intent,
                    retrieval_mode="metadata",
                    fallback_used=fallback_used,
                    strategies=strategy_diagnostics,
                ),
                metadata_result=metadata_result,
            )
            return OrchestratedRetrievalResult(analysis=query_analysis, evidence=resolved)

        if query_analysis.intent == "hall_roster" and query_analysis.hall_number:
            try:
                hall_result = await self._hall_service.search(
                    user,
                    access_token,
                    query_analysis.hall_number,
                    filters=filters,
                )
            except SupabaseRestError as error:
                raise RetrievalError(
                    "Hall roster search is temporarily unavailable.",
                    error.status_code,
                ) from error
            strategy_diagnostics.append(hall_result.diagnostic)
            if hall_result.diagnostic.outcome == "degraded":
                fallback_used = True
            resolved = await self._evidence_resolver.resolve(
                user,
                access_token,
                analysis=query_analysis,
                chunks=[],
                diagnostics=DiagnosticSummary(
                    query_intent=query_analysis.intent,
                    retrieval_mode="hall_roster",
                    fallback_used=fallback_used,
                    strategies=strategy_diagnostics,
                ),
                hall_result=hall_result,
            )
            return OrchestratedRetrievalResult(analysis=query_analysis, evidence=resolved)

        if query_analysis.intent == "exact_identifier":
            try:
                ident_result = await self._identifier_service.search(
                    user,
                    access_token,
                    query_analysis.extracted_identifiers,
                    target_attribute=query_analysis.target_attribute,
                    document_ids=filters.document_ids if filters else None,
                )
            except SupabaseRestError as error:
                raise RetrievalError(
                    "Exact identifier search is temporarily unavailable.",
                    error.status_code,
                ) from error
            strategy_diagnostics.append(ident_result.diagnostic)
            if ident_result.diagnostic.outcome == "degraded":
                fallback_used = True

            ident_chunks = await self._chunks_from_identifier_matches(
                user,
                access_token,
                ident_result,
            )
            resolved = await self._evidence_resolver.resolve(
                user,
                access_token,
                analysis=query_analysis,
                chunks=ident_chunks,
                diagnostics=DiagnosticSummary(
                    query_intent=query_analysis.intent,
                    retrieval_mode="exact_identifier",
                    fallback_used=fallback_used,
                    strategies=strategy_diagnostics,
                ),
                identifier_result=ident_result,
            )
            return OrchestratedRetrievalResult(analysis=query_analysis, evidence=resolved)

        target_mode: Literal["semantic_only", "keyword_only", "hybrid", "hybrid_with_reranking"]
        if query_analysis.recommended_mode == "keyword_only":
            target_mode = "keyword_only"
        else:
            target_mode = self._settings.effective_retrieval_mode

        keyword_override = (
            query_analysis.quoted_phrases[0]
            if query_analysis.quoted_phrases
            else (" ".join(query_analysis.keywords) if query_analysis.keywords else effective_query)
        )
        chunks, pipeline_diag = await self._run_chunk_pipeline(
            user,
            access_token,
            effective_query,
            mode=target_mode,
            filters=filters,
            keyword_query_override=keyword_override if target_mode == "keyword_only" else None,
        )
        strategy_diagnostics.extend(pipeline_diag.strategies)
        fallback_used = pipeline_diag.fallback_used

        resolved = await self._evidence_resolver.resolve(
            user,
            access_token,
            analysis=query_analysis,
            chunks=chunks,
            diagnostics=DiagnosticSummary(
                query_intent=query_analysis.intent,
                retrieval_mode=pipeline_diag.retrieval_mode,
                fallback_used=fallback_used,
                strategies=strategy_diagnostics,
            ),
        )
        return OrchestratedRetrievalResult(analysis=query_analysis, evidence=resolved)

    async def _run_chunk_pipeline(
        self,
        user: VerifiedUser,
        access_token: str,
        query: str,
        *,
        mode: Literal["semantic_only", "keyword_only", "hybrid", "hybrid_with_reranking"],
        filters: RetrievalFilters | None = None,
        keyword_query_override: str | None = None,
    ) -> tuple[list[RetrievedChunk], DiagnosticSummary]:
        started = time.perf_counter()
        filter_payload = self._filter_payload(filters)
        has_filters = bool(filter_payload)
        diagnostics: list[StrategyDiagnostic] = []
        fallback_used = False

        if mode == "keyword_only":
            kw_query = (keyword_query_override or keyword_search_query(query.strip()) or query.strip()).strip()
            try:
                raw_keyword_records, kw_diag = await self._keyword_service.search(
                    user,
                    access_token,
                    kw_query,
                    match_count=self._settings.keyword_candidate_count,
                    filter_payload=filter_payload,
                )
                diagnostics.append(kw_diag)
                keyword_chunks = self._parse_chunks(raw_keyword_records, semantic_match=False)
                return keyword_chunks[: self._settings.retrieval_top_k], DiagnosticSummary(
                    query_intent="keyword",
                    retrieval_mode="keyword_only",
                    fallback_used=False,
                    strategies=diagnostics,
                )
            except KeywordRetrievalError as error:
                diagnostics.append(
                    StrategyDiagnostic(
                        strategy="keyword",
                        executed=True,
                        outcome="failed",
                        failure_category=error.category,
                        result_count=0,
                        detail=error.upstream_code or str(error),
                    )
                )
                if error.category not in {"missing_sql_function", "database_unavailable"}:
                    raise RetrievalError(str(error), error.status_code) from error
                logger.warning(
                    "Keyword search is unavailable (%s). Falling back to semantic retrieval.",
                    error.category,
                )
                fallback_used = True
                mode = "semantic_only"

        semantic_started = time.perf_counter()
        try:
            vector = await run_in_threadpool(self._embedding.embed_query, query)
        except EmbeddingInputTooLong as error:
            raise RetrievalError(str(error), 422) from error
        except (RuntimeError, ValueError) as error:
            raise RetrievalError("Query embedding could not be generated.", 503) from error

        vector_literal = "[" + ",".join(str(value) for value in vector) + "]"
        semantic_chunks = await self._search_semantic(
            user,
            access_token,
            FILTERED_SEMANTIC_SEARCH_PATH if has_filters else SEMANTIC_SEARCH_PATH,
            {
                "p_query_embedding": vector_literal,
                "p_match_count": (
                    self._settings.semantic_candidate_count
                    if mode != "semantic_only"
                    else self._settings.retrieval_top_k
                ),
                "p_similarity_threshold": self._settings.retrieval_similarity_threshold,
                **filter_payload,
            },
        )
        diagnostics.append(
            StrategyDiagnostic(
                strategy="semantic",
                executed=True,
                outcome="success" if semantic_chunks else "empty_results",
                failure_category=None if semantic_chunks else "empty_results",
                result_count=len(semantic_chunks),
                latency_ms=round((time.perf_counter() - semantic_started) * 1000, 2),
            )
        )
        if mode == "semantic_only":
            self._log_retrieval("semantic_only", started, len(semantic_chunks), 0, None)
            return semantic_chunks, DiagnosticSummary(
                query_intent="semantic",
                retrieval_mode="semantic_only",
                fallback_used=fallback_used,
                strategies=diagnostics,
            )

        keyword_query = keyword_search_query(query.strip())
        if keyword_query is None:
            diagnostics.append(
                StrategyDiagnostic(
                    strategy="keyword",
                    executed=False,
                    outcome="empty_results",
                    failure_category="empty_results",
                    detail="No non-stopword lexical tokens remained.",
                )
            )
            self._log_retrieval(mode, started, len(semantic_chunks), 0, None)
            return semantic_chunks[: self._settings.retrieval_top_k], DiagnosticSummary(
                query_intent="semantic",
                retrieval_mode=mode,
                fallback_used=fallback_used,
                strategies=diagnostics,
            )

        try:
            raw_keyword_records, kw_diag = await self._keyword_service.search(
                user,
                access_token,
                keyword_query,
                match_count=self._settings.keyword_candidate_count,
                filter_payload=filter_payload,
            )
            diagnostics.append(kw_diag)
            keyword_chunks = self._parse_chunks(raw_keyword_records, semantic_match=False)
        except KeywordRetrievalError as error:
            diagnostics.append(
                StrategyDiagnostic(
                    strategy="keyword",
                    executed=True,
                    outcome="failed",
                    failure_category=error.category,
                    result_count=0,
                    detail=error.upstream_code or str(error),
                )
            )
            if error.category != "missing_sql_function":
                raise RetrievalError("Document search is temporarily unavailable.", error.status_code) from error
            logger.warning(
                "Keyword search is unavailable. Semantic retrieval remains in use.",
                extra={"failure_category": error.category, "upstream_code": error.upstream_code},
            )
            self._log_retrieval(mode, started, len(semantic_chunks), 0, None)
            return semantic_chunks[: self._settings.retrieval_top_k], DiagnosticSummary(
                query_intent="semantic",
                retrieval_mode=mode,
                fallback_used=True,
                strategies=diagnostics,
            )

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
        if mode == "hybrid_with_reranking" and fused:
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
                diagnostics.append(
                    StrategyDiagnostic(
                        strategy="reranker",
                        executed=True,
                        outcome="success",
                        result_count=len(fused),
                        latency_ms=round(rerank_ms, 2),
                    )
                )
            except Exception as error:
                logger.warning(
                    "Optional reranking failed; keeping the fused ranking.",
                    extra={"error_type": type(error).__name__},
                )
                rerank_ms = (time.perf_counter() - rerank_started) * 1000
                diagnostics.append(
                    StrategyDiagnostic(
                        strategy="reranker",
                        executed=True,
                        outcome="degraded",
                        failure_category="unexpected_internal_error",
                        result_count=len(fused),
                        latency_ms=round(rerank_ms, 2),
                        detail=type(error).__name__,
                    )
                )
        self._log_retrieval(
            mode,
            started,
            len(semantic_chunks),
            len(keyword_chunks),
            rerank_ms,
        )
        return fused, DiagnosticSummary(
            query_intent="semantic",
            retrieval_mode=mode,
            fallback_used=fallback_used,
            strategies=diagnostics,
        )

    async def _chunks_from_identifier_matches(
        self,
        user: VerifiedUser,
        access_token: str,
        ident_result: IdentifierRetrievalResult,
    ) -> list[RetrievedChunk]:
        if not ident_result.matches:
            return []

        chunks_by_id: dict[UUID, dict[str, Any]] = {}
        missing_chunk_ids: list[str] = []
        for row in ident_result.chunk_records:
            cid = row.get("chunk_id")
            if cid:
                chunks_by_id[UUID(str(cid))] = row

        for match in ident_result.matches:
            if match.chunk_id and match.chunk_id not in chunks_by_id:
                missing_chunk_ids.append(str(match.chunk_id))

        if missing_chunk_ids:
            unique_ids = list(dict.fromkeys(missing_chunk_ids))[:20]
            try:
                rows = await self._rest.request(
                    "GET",
                    "/rest/v1/document_chunks",
                    user,
                    access_token,
                    params={
                        "select": "id,document_id,chunk_index,content,page_number,metadata",
                        "user_id": f"eq.{user.id}",
                        "id": f"in.({','.join(unique_ids)})",
                    },
                )
                if isinstance(rows, list):
                    for row in rows:
                        if isinstance(row, dict) and row.get("id"):
                            chunks_by_id[UUID(str(row["id"]))] = row
            except SupabaseRestError:
                pass

        output: list[RetrievedChunk] = []
        seen: set[UUID] = set()
        for match in ident_result.matches:
            chunk_id = match.chunk_id or uuid5(
                NAMESPACE_URL,
                f"{match.document_id}:{match.normalized_value}:{match.page_number or 0}",
            )
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            stored_chunk = chunks_by_id.get(chunk_id)
            content = (
                str(stored_chunk.get("content", "")).strip()
                if stored_chunk
                else match.context_text
            )
            metadata = dict(stored_chunk.get("metadata") or {}) if stored_chunk else {}
            if stored_chunk and isinstance(stored_chunk.get("chunk_index"), int):
                metadata["chunk_index"] = stored_chunk["chunk_index"]
            metadata["identifier_match"] = {
                "identifier_type": match.identifier_type,
                "identifier_value": match.identifier_value,
                "associated_label": match.associated_label,
                "associated_value": match.associated_value,
                "context_text": match.context_text,
            }
            output.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=match.document_id,
                    document_title=match.document_title,
                    content=content or match.context_text,
                    similarity=1.0,
                    page_number=match.page_number,
                    metadata=metadata,
                    semantic_match=False,
                )
            )
        return output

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

    async def _search_semantic(
        self,
        user: VerifiedUser,
        access_token: str,
        path: str,
        payload: dict[str, Any],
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
            category = classify_supabase_error(error)
            logger.warning(
                "Semantic retrieval failed.",
                extra={
                    "failure_category": category,
                    "status_code": error.status_code,
                    "upstream_code": error.upstream_code,
                },
            )
            raise RetrievalError(
                "Document search is temporarily unavailable.",
                error.status_code,
            ) from error
        return self._parse_chunks(records, semantic_match=True)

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
