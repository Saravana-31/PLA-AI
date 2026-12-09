import logging
import re
import time
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.retrieval.diagnostics import StrategyDiagnostic, classify_supabase_error
from app.rag.retrieval.identifiers import normalize_identifier
from app.rag.retrieval.query_understanding import ExtractedQueryIdentifier
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

logger = logging.getLogger(__name__)
IDENTIFIER_SEARCH_PATH = "/rest/v1/rpc/search_document_identifiers"


class IdentifierMatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    identifier_id: UUID | None = None
    document_id: UUID
    document_title: str
    chunk_id: UUID | None = None
    identifier_type: str
    identifier_value: str
    normalized_value: str
    associated_label: str | None = None
    associated_value: str | None = None
    page_number: int | None = None
    context_text: str
    section_heading: str | None = None
    hall_number: str | None = None
    normalized_hall_number: str | None = None
    structured_row_id: UUID | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class IdentifierRetrievalResult(BaseModel):
    matches: list[IdentifierMatch] = Field(default_factory=list)
    chunk_records: list[dict[str, Any]] = Field(default_factory=list)
    conflicting_associations: list[str] = Field(default_factory=list)
    diagnostic: StrategyDiagnostic


class IdentifierRetrievalService:
    """Exact string identifier retrieval backed by document_identifiers and RLS chunk fallback."""

    def __init__(self, settings: Settings, rest: SupabaseRestService | None = None) -> None:
        self._settings = settings
        self._rest = rest or SupabaseRestService(settings)

    async def search(
        self,
        user: VerifiedUser,
        access_token: str,
        identifiers: list[ExtractedQueryIdentifier],
        *,
        target_attribute: str | None = None,
        document_ids: list[UUID] | None = None,
        match_count: int = 20,
    ) -> IdentifierRetrievalResult:
        started = time.perf_counter()
        if not identifiers:
            return IdentifierRetrievalResult(
                diagnostic=StrategyDiagnostic(
                    strategy="exact_identifier",
                    executed=False,
                    outcome="empty_results",
                    failure_category="empty_results",
                )
            )

        raw_values = [item.raw_value for item in identifiers]
        normalized_values = [item.normalized_value for item in identifiers]
        payload: dict[str, Any] = {
            "p_normalized_values": normalized_values,
            "p_raw_values": raw_values,
            "p_match_count": match_count,
        }
        if document_ids:
            payload["p_document_ids"] = [str(doc_id) for doc_id in document_ids]

        matches: list[IdentifierMatch] = []
        rpc_missing = False
        try:
            records = await self._rest.request(
                "POST",
                IDENTIFIER_SEARCH_PATH,
                user,
                access_token,
                json=payload,
            )
            if isinstance(records, list):
                for record in records:
                    if isinstance(record, dict):
                        matches.append(IdentifierMatch.model_validate(record))
        except SupabaseRestError as error:
            category = classify_supabase_error(error)
            if category == "missing_sql_function":
                rpc_missing = True
                logger.warning(
                    "search_document_identifiers RPC unavailable; falling back to database-side chunk exact match."
                )
            elif category == "permission_denied":
                raise
            elif category == "database_unavailable":
                raise
            else:
                logger.warning(
                    "Identifier RPC failed with %s; attempting chunk fallback.",
                    category,
                    extra={"upstream_code": error.upstream_code},
                )

        chunk_records: list[dict[str, Any]] = []
        if not matches:
            chunk_records = await self._fallback_chunk_exact_search(
                user,
                access_token,
                raw_values,
                document_ids=document_ids,
                limit=match_count,
            )
            for row in chunk_records:
                row_content = str(row.get("content", ""))
                for ident in identifiers:
                    matched_line = self._extract_matching_line(
                        row_content,
                        ident.raw_value,
                        ident.normalized_value,
                    )
                    if matched_line is None:
                        continue
                    matches.append(
                        IdentifierMatch(
                            document_id=UUID(str(row["document_id"])),
                            document_title=str(row["document_title"]),
                            chunk_id=UUID(str(row["chunk_id"])),
                            identifier_type=ident.identifier_type,
                            identifier_value=ident.raw_value,
                            normalized_value=ident.normalized_value,
                            associated_value=matched_line,
                            page_number=row.get("page_number"),
                            context_text=matched_line,
                            metadata={"source": "chunk_exact_fallback", **(row.get("metadata") or {})},
                        )
                    )

        conflicts = self._detect_conflicts(matches, target_attribute)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)

        if not matches:
            return IdentifierRetrievalResult(
                matches=[],
                chunk_records=chunk_records,
                conflicting_associations=[],
                diagnostic=StrategyDiagnostic(
                    strategy="exact_identifier",
                    executed=True,
                    outcome="degraded" if rpc_missing else "empty_results",
                    failure_category="missing_sql_function" if rpc_missing else "empty_results",
                    result_count=0,
                    latency_ms=latency_ms,
                    detail=(
                        "Identifier RPC missing; fallback chunk scan found no exact matches."
                        if rpc_missing
                        else "Identifier was not found in indexed identifiers or document chunks."
                    ),
                ),
            )

        return IdentifierRetrievalResult(
            matches=matches,
            chunk_records=chunk_records,
            conflicting_associations=conflicts,
            diagnostic=StrategyDiagnostic(
                strategy="exact_identifier",
                executed=True,
                outcome="degraded" if rpc_missing else "success",
                failure_category="missing_sql_function" if rpc_missing else None,
                result_count=len(matches),
                latency_ms=latency_ms,
                detail="Resolved via chunk exact fallback." if rpc_missing else None,
            ),
        )

    async def _fallback_chunk_exact_search(
        self,
        user: VerifiedUser,
        access_token: str,
        raw_values: list[str],
        *,
        document_ids: list[UUID] | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for raw_value in raw_values:
            escaped = raw_value.replace("*", "")
            if not escaped:
                continue
            params: dict[str, str] = {
                "select": "id,document_id,chunk_index,content,page_number,metadata,documents!inner(filename,status,user_id)",
                "user_id": f"eq.{user.id}",
                "documents.user_id": f"eq.{user.id}",
                "documents.status": "eq.completed",
                "content": f"ilike.*{escaped}*",
                "limit": str(limit),
            }
            if document_ids:
                params["document_id"] = f"in.({','.join(str(d) for d in document_ids)})"
            try:
                rows = await self._rest.request(
                    "GET",
                    "/rest/v1/document_chunks",
                    user,
                    access_token,
                    params=params,
                )
            except SupabaseRestError:
                continue
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict):
                    continue
                chunk_id = str(row.get("id", ""))
                if not chunk_id or chunk_id in seen_ids:
                    continue
                doc_meta = row.get("documents")
                if not isinstance(doc_meta, dict):
                    continue
                seen_ids.add(chunk_id)
                collected.append(
                    {
                        "chunk_id": chunk_id,
                        "document_id": row.get("document_id"),
                        "document_title": doc_meta.get("filename", "Document"),
                        "chunk_index": row.get("chunk_index"),
                        "content": row.get("content", ""),
                        "similarity": 1.0,
                        "page_number": row.get("page_number"),
                        "metadata": row.get("metadata") or {},
                    }
                )
        return collected

    @staticmethod
    def _extract_matching_line(content: str, raw_value: str, normalized_value: str) -> str | None:
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        for idx, line in enumerate(lines):
            if raw_value in line or normalized_value in normalize_identifier(line):
                # Include header line if this is a pipe-delimited table row
                if "|" in line and idx > 0 and "|" in lines[0]:
                    if lines[0] != line and not re.search(r"\d{4,}", lines[0]):
                        return f"{lines[0]}\n{line}"
                return line
        compact_normalized = normalize_identifier(content)
        if normalized_value in compact_normalized:
            return " ".join(content.split())[:600]
        return None

    @staticmethod
    def _detect_conflicts(
        matches: list[IdentifierMatch],
        target_attribute: str | None,
    ) -> list[str]:
        if len(matches) <= 1:
            return []
        distinct_associations: list[str] = []
        seen: set[str] = set()
        for match in matches:
            candidate = (match.associated_value or match.context_text).strip()
            if not candidate:
                continue
            key = " ".join(candidate.casefold().split())
            if target_attribute:
                attr_pattern = re.compile(
                    rf"{re.escape(target_attribute.split()[0])}\s*[:\-]?\s*([A-Za-z0-9\-_/]+)",
                    re.IGNORECASE,
                )
                attr_match = attr_pattern.search(candidate)
                if attr_match:
                    key = attr_match.group(1).casefold()
            if key not in seen:
                seen.add(key)
                distinct_associations.append(
                    f"{match.document_title} (p.{match.page_number or '?'}): {candidate}"
                )
        return distinct_associations if len(distinct_associations) > 1 else []
