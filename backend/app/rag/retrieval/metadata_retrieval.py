import logging
import time
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.retrieval.diagnostics import StrategyDiagnostic, classify_supabase_error
from app.rag.retrieval.query_understanding import MetadataQuerySpec
from app.schemas.conversation import RetrievalFilters
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

logger = logging.getLogger(__name__)
METADATA_RPC_PATH = "/rest/v1/rpc/list_documents_metadata"


class DocumentMetadataItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    filename: str
    mime_type: str
    file_size: int
    status: str
    total_pages: int | None = None
    total_chunks: int = 0
    detected_languages: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str

    @property
    def navigation_url(self) -> str:
        return f"/documents?documentId={self.id}"


class MetadataRetrievalResult(BaseModel):
    action: str
    total_count: int
    items: list[DocumentMetadataItem] = Field(default_factory=list)
    language_filter_reliable: bool = True
    notes: list[str] = Field(default_factory=list)
    diagnostic: StrategyDiagnostic


class MetadataRetrievalService:
    """Structured metadata retrieval directly against authenticated user's documents."""

    def __init__(self, settings: Settings, rest: SupabaseRestService | None = None) -> None:
        self._settings = settings
        self._rest = rest or SupabaseRestService(settings)

    async def query(
        self,
        user: VerifiedUser,
        access_token: str,
        spec: MetadataQuerySpec,
        *,
        filters: RetrievalFilters | None = None,
    ) -> MetadataRetrievalResult:
        started = time.perf_counter()
        notes: list[str] = []
        language_reliable = True
        rpc_degraded = False

        payload: dict[str, Any] = {
            "p_mime_type": spec.mime_type or (filters.mime_type if filters else None),
            "p_filename_query": spec.filename_query,
            "p_language": spec.language,
            "p_tag": None,
            "p_status": None,
            "p_created_after": filters.created_after.isoformat() if filters and filters.created_after else None,
            "p_created_before": filters.created_before.isoformat() if filters and filters.created_before else None,
            "p_limit": 100,
        }

        records: Any = None
        try:
            records = await self._rest.request(
                "POST",
                METADATA_RPC_PATH,
                user,
                access_token,
                json=payload,
            )
        except SupabaseRestError as error:
            category = classify_supabase_error(error)
            if category != "missing_sql_function":
                raise
            rpc_degraded = True
            logger.warning(
                "list_documents_metadata RPC unavailable; querying /rest/v1/documents directly."
            )
            records = await self._fallback_table_query(
                user,
                access_token,
                spec,
                filters=filters,
            )
            if spec.language:
                language_reliable = False
                notes.append(
                    "Reliable document language metadata is not available until the retrieval schema migration is applied and documents are indexed."
                )

        if not isinstance(records, list):
            records = []

        items = [DocumentMetadataItem.model_validate(row) for row in records if isinstance(row, dict)]
        if filters and filters.document_ids:
            allowed = set(filters.document_ids)
            items = [item for item in items if item.id in allowed]

        # When filtering by topic terms (e.g. "interviews"), match stored tags or filename.
        if spec.topic_terms and not spec.filename_query:
            lowered_terms = [term.casefold() for term in spec.topic_terms]
            items = [
                item
                for item in items
                if any(
                    term in item.filename.casefold()
                    or any(term in tag.casefold() for tag in item.tags)
                    for term in lowered_terms
                )
            ]
        elif spec.topic_terms and spec.filename_query and not rpc_degraded:
            # Also include docs matched by tags when RPC filtered by filename_query
            pass

        if spec.language and language_reliable and not items:
            # Check if user has completed documents that simply have empty detected_languages (legacy docs)
            notes.append(
                f"Filtered strictly by stored detected_languages='{spec.language}' (filenames are not used to infer language)."
            )

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return MetadataRetrievalResult(
            action=spec.action,
            total_count=len(items),
            items=items,
            language_filter_reliable=language_reliable,
            notes=notes,
            diagnostic=StrategyDiagnostic(
                strategy="metadata",
                executed=True,
                outcome="degraded" if rpc_degraded else ("success" if items else "empty_results"),
                failure_category="missing_sql_function" if rpc_degraded else (None if items else "empty_results"),
                result_count=len(items),
                latency_ms=latency_ms,
                detail="Used direct /rest/v1/documents fallback." if rpc_degraded else None,
            ),
        )

    async def _fallback_table_query(
        self,
        user: VerifiedUser,
        access_token: str,
        spec: MetadataQuerySpec,
        *,
        filters: RetrievalFilters | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, str] = {
            "select": "id,user_id,filename,mime_type,file_size,status,total_pages,total_chunks,created_at,updated_at",
            "user_id": f"eq.{user.id}",
            "order": "created_at.desc",
            "limit": "100",
        }
        mime_type = spec.mime_type or (filters.mime_type if filters else None)
        if mime_type:
            params["mime_type"] = f"eq.{mime_type}"
        if spec.filename_query:
            cleaned = spec.filename_query.replace("*", "")
            params["filename"] = f"ilike.*{cleaned}*"
        rows = await self._rest.request(
            "GET",
            "/rest/v1/documents",
            user,
            access_token,
            params=params,
        )
        if not isinstance(rows, list):
            return []
        return [
            row
            for row in rows
            if isinstance(row, dict) and row.get("user_id") == str(user.id)
        ]
