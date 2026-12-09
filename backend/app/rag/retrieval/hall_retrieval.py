import logging
import time
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.retrieval.diagnostics import StrategyDiagnostic, classify_supabase_error
from app.rag.retrieval.identifiers import normalize_identifier
from app.schemas.conversation import RetrievalFilters
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

logger = logging.getLogger(__name__)
HALL_SEARCH_RPC_PATH = "/rest/v1/rpc/search_hall_structured_rows"


class HallStructuredRow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID | None = None
    document_id: UUID
    document_title: str = Field(min_length=1, max_length=512)
    chunk_id: UUID | None = None
    page_number: int = Field(ge=1)
    section_heading: str | None = None
    hall_number: str | None = None
    normalized_hall_number: str | None = None
    stated_total: int | None = None
    table_index: int = 0
    row_index: int = 0
    row_data: list[str] = Field(default_factory=list)
    column_positions: list[list[float]] = Field(default_factory=list)
    row_identifiers: list[str] = Field(default_factory=list)
    raw_text: str = ""
    heading_metadata: dict[str, Any] = Field(default_factory=dict)


class HallRetrievalResult(BaseModel):
    requested_hall: str
    normalized_hall: str
    rows: list[HallStructuredRow] = Field(default_factory=list)
    unique_identifiers: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)
    document_ids: list[UUID] = Field(default_factory=list)
    document_titles: list[str] = Field(default_factory=list)
    section_headings: list[str] = Field(default_factory=list)
    stated_totals: list[int] = Field(default_factory=list)
    validation_passed: bool = False
    validation_errors: list[str] = Field(default_factory=list)
    diagnostic: StrategyDiagnostic


class HallRetrievalService:
    """Deterministic hall-wise retrieval against structured table rows."""

    def __init__(self, settings: Settings, rest: SupabaseRestService | None = None) -> None:
        self._settings = settings
        self._rest = rest or SupabaseRestService(settings)

    async def search(
        self,
        user: VerifiedUser,
        access_token: str,
        hall_number: str,
        *,
        filters: RetrievalFilters | None = None,
    ) -> HallRetrievalResult:
        started = time.perf_counter()
        norm_hall = normalize_identifier(hall_number)
        if not norm_hall:
            raise ValueError("A non-empty hall identifier is required.")

        payload: dict[str, Any] = {"p_normalized_hall_number": norm_hall}
        if filters and filters.document_ids:
            payload["p_document_ids"] = [str(doc_id) for doc_id in filters.document_ids]

        rpc_degraded = False
        raw_rows: list[dict[str, Any]] = []
        try:
            response = await self._rest.request(
                "POST",
                HALL_SEARCH_RPC_PATH,
                user,
                access_token,
                json=payload,
            )
            if isinstance(response, list):
                raw_rows = [row for row in response if isinstance(row, dict)]
        except SupabaseRestError as error:
            category, _ = classify_supabase_error(error)
            if category == "missing_sql_function":
                rpc_degraded = True
                logger.warning(
                    "search_hall_structured_rows RPC unavailable; querying /rest/v1/document_structured_rows directly."
                )
                raw_rows = await self._fallback_table_query(
                    user,
                    access_token,
                    norm_hall,
                    filters=filters,
                )
            else:
                raise

        parsed_rows: list[HallStructuredRow] = []
        validation_errors: list[str] = []
        for row in raw_rows:
            parsed = HallStructuredRow.model_validate(row)
            row_norm = normalize_identifier(parsed.normalized_hall_number or parsed.hall_number or "")
            if row_norm != norm_hall:
                validation_errors.append(
                    f"Rejected row belonging to hall '{parsed.hall_number}' (expected '{hall_number}')."
                )
                continue
            parsed_rows.append(parsed)

        parsed_rows.sort(
            key=lambda item: (str(item.document_id), item.page_number, item.table_index, item.row_index)
        )

        # Deduplicate identifiers while preserving row order.
        unique_identifiers: list[str] = []
        seen_ids: set[str] = set()
        for row in parsed_rows:
            for ident in row.row_identifiers:
                cleaned = ident.strip()
                if not cleaned or set(cleaned) <= {"*"}:
                    continue
                if cleaned not in seen_ids:
                    seen_ids.add(cleaned)
                    unique_identifiers.append(cleaned)

        page_numbers = sorted({row.page_number for row in parsed_rows})
        document_ids: list[UUID] = []
        document_titles: list[str] = []
        section_headings: list[str] = []
        block_totals: dict[tuple[UUID, int, int], tuple[int | None, set[str]]] = {}

        for row in parsed_rows:
            if row.document_id not in document_ids:
                document_ids.append(row.document_id)
                document_titles.append(row.document_title)
            if row.section_heading and row.section_heading not in section_headings:
                section_headings.append(row.section_heading)
            block_key = (row.document_id, row.page_number, row.table_index)
            if block_key not in block_totals:
                block_totals[block_key] = (row.stated_total, set())
            _, block_ids = block_totals[block_key]
            for ident in row.row_identifiers:
                if ident and not (set(ident) <= {"*"}):
                    block_ids.add(ident)

        stated_totals: list[int] = []
        for stated, block_ids in block_totals.values():
            if stated is not None:
                stated_totals.append(stated)
                if len(block_ids) != stated:
                    validation_errors.append(
                        f"Hall {hall_number} stated total is {stated}, but {len(block_ids)} unique identifiers were extracted."
                    )

        if not parsed_rows or not unique_identifiers:
            validation_passed = False
            if not parsed_rows:
                validation_errors.append(
                    f"No structured rows were found for hall '{hall_number}'."
                )
        else:
            validation_passed = len(validation_errors) == 0

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return HallRetrievalResult(
            requested_hall=hall_number,
            normalized_hall=norm_hall,
            rows=parsed_rows,
            unique_identifiers=unique_identifiers,
            page_numbers=page_numbers,
            document_ids=document_ids,
            document_titles=document_titles,
            section_headings=section_headings,
            stated_totals=stated_totals,
            validation_passed=validation_passed,
            validation_errors=validation_errors,
            diagnostic=StrategyDiagnostic(
                strategy="hall_roster",
                executed=True,
                outcome="degraded" if rpc_degraded else ("success" if parsed_rows else "empty_results"),
                failure_category="missing_sql_function" if rpc_degraded else (None if parsed_rows else "empty_results"),
                result_count=len(parsed_rows),
                latency_ms=latency_ms,
                detail="Used direct /rest/v1/document_structured_rows fallback." if rpc_degraded else None,
            ),
        )

    async def _fallback_table_query(
        self,
        user: VerifiedUser,
        access_token: str,
        norm_hall: str,
        *,
        filters: RetrievalFilters | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, str] = {
            "select": "id,user_id,document_id,chunk_id,page_number,section_heading,hall_number,normalized_hall_number,stated_total,table_index,row_index,row_data,column_positions,row_identifiers,raw_text,heading_metadata,documents!inner(filename,status,user_id)",
            "user_id": f"eq.{user.id}",
            "normalized_hall_number": f"eq.{norm_hall}",
            "documents.user_id": f"eq.{user.id}",
            "documents.status": "eq.completed",
            "order": "page_number.asc,table_index.asc,row_index.asc",
            "limit": "500",
        }
        if filters and filters.document_ids:
            params["document_id"] = "in.(" + ",".join(str(doc_id) for doc_id in filters.document_ids) + ")"
        try:
            rows = await self._rest.request(
                "GET",
                "/rest/v1/document_structured_rows",
                user,
                access_token,
                params=params,
            )
        except SupabaseRestError as error:
            if error.status_code == 404:
                return []
            raise
        if not isinstance(rows, list):
            return []
        normalized: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict) or row.get("user_id") != str(user.id):
                continue
            doc_info = row.get("documents") if isinstance(row.get("documents"), dict) else {}
            normalized.append(
                {
                    **row,
                    "document_title": doc_info.get("filename") or "Document",
                }
            )
        return normalized
