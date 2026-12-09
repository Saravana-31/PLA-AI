import logging
import time
from typing import Any

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.retrieval.diagnostics import (
    RetrievalFailureCategory,
    StrategyDiagnostic,
    classify_supabase_error,
)
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

logger = logging.getLogger(__name__)
KEYWORD_SEARCH_PATH = "/rest/v1/rpc/search_document_chunks_keyword"


class KeywordRetrievalError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int,
        category: RetrievalFailureCategory,
        *,
        upstream_code: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.category = category
        self.upstream_code = upstream_code
        super().__init__(message)


class KeywordRetrievalService:
    """PostgreSQL full-text and trigram keyword retrieval service."""

    def __init__(self, settings: Settings, rest: SupabaseRestService | None = None) -> None:
        self._settings = settings
        self._rest = rest or SupabaseRestService(settings)

    async def search(
        self,
        user: VerifiedUser,
        access_token: str,
        query: str,
        *,
        match_count: int | None = None,
        filter_payload: dict[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], StrategyDiagnostic]:
        started = time.perf_counter()
        cleaned_query = query.strip()
        if not cleaned_query:
            raise KeywordRetrievalError(
                "A non-empty keyword query is required.",
                400,
                "invalid_query",
            )

        payload: dict[str, Any] = {
            "p_query": cleaned_query,
            "p_match_count": match_count or self._settings.keyword_candidate_count,
            **(filter_payload or {}),
        }
        if "user_id" in payload or "p_user_id" in payload:
            raise KeywordRetrievalError(
                "Keyword search cannot accept an owner override.",
                403,
                "permission_denied",
            )

        try:
            records = await self._rest.request(
                "POST",
                KEYWORD_SEARCH_PATH,
                user,
                access_token,
                json=payload,
            )
        except SupabaseRestError as error:
            category = classify_supabase_error(error)
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.warning(
                "Keyword retrieval failed.",
                extra={
                    "failure_category": category,
                    "status_code": error.status_code,
                    "upstream_status_code": error.upstream_status_code,
                    "upstream_code": error.upstream_code,
                },
            )
            raise KeywordRetrievalError(
                "Keyword search is temporarily unavailable.",
                error.status_code,
                category,
                upstream_code=error.upstream_code,
            ) from error
        except Exception as error:
            logger.exception("Unexpected error during keyword retrieval.")
            raise KeywordRetrievalError(
                "Keyword search encountered an unexpected internal error.",
                500,
                "unexpected_internal_error",
            ) from error

        if not isinstance(records, list):
            raise KeywordRetrievalError(
                "Keyword search returned an invalid response.",
                502,
                "unexpected_internal_error",
            )

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        if not records:
            return [], StrategyDiagnostic(
                strategy="keyword",
                executed=True,
                outcome="empty_results",
                failure_category="empty_results",
                result_count=0,
                latency_ms=latency_ms,
                detail="No matching keyword chunks were found.",
            )

        return records, StrategyDiagnostic(
            strategy="keyword",
            executed=True,
            outcome="success",
            failure_category=None,
            result_count=len(records),
            latency_ms=latency_ms,
        )
