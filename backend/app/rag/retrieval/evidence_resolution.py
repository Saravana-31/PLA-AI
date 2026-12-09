import logging
import re
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.retrieval.diagnostics import DiagnosticSummary
from app.rag.retrieval.hall_retrieval import HallRetrievalResult
from app.rag.retrieval.identifier_retrieval import IdentifierMatch, IdentifierRetrievalResult
from app.rag.retrieval.identifiers import normalize_identifier
from app.rag.retrieval.metadata_retrieval import MetadataRetrievalResult
from app.rag.retrieval.query_understanding import QueryAnalysis
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

logger = logging.getLogger(__name__)
CONTEXT_WINDOW_RPC_PATH = "/rest/v1/rpc/get_chunk_context_window"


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


class ResolvedEvidence(BaseModel):
    chunks: list[RetrievedChunk] = Field(default_factory=list)
    identifier_matches: list[IdentifierMatch] = Field(default_factory=list)
    hall_result: HallRetrievalResult | None = None
    metadata_result: MetadataRetrievalResult | None = None
    conflicting_evidence: list[str] = Field(default_factory=list)
    ambiguity_detected: bool = False
    sufficient_evidence: bool = True
    sufficiency_reason: str | None = None
    diagnostics: DiagnosticSummary


class EvidenceResolutionService:
    """Deduplicates, expands, validates, and assesses sufficiency of retrieved evidence."""

    def __init__(self, settings: Settings, rest: SupabaseRestService | None = None) -> None:
        self._settings = settings
        self._rest = rest

    async def resolve(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        analysis: QueryAnalysis,
        chunks: list[RetrievedChunk],
        diagnostics: DiagnosticSummary,
        identifier_result: IdentifierRetrievalResult | None = None,
        hall_result: HallRetrievalResult | None = None,
        metadata_result: MetadataRetrievalResult | None = None,
    ) -> ResolvedEvidence:
        if analysis.intent == "metadata" and metadata_result is not None:
            return ResolvedEvidence(
                chunks=[],
                metadata_result=metadata_result,
                sufficient_evidence=True,
                sufficiency_reason="Resolved via structured document metadata query.",
                diagnostics=diagnostics,
            )

        if analysis.intent == "hall_roster" and hall_result is not None:
            return ResolvedEvidence(
                chunks=[],
                hall_result=hall_result,
                conflicting_evidence=hall_result.validation_errors,
                ambiguity_detected=False,
                sufficient_evidence=hall_result.validation_passed,
                sufficiency_reason=(
                    "Verified structured hall roster."
                    if hall_result.validation_passed
                    else "; ".join(hall_result.validation_errors)
                    or "Hall roster validation failed."
                ),
                diagnostics=diagnostics,
            )

        deduped = self._deduplicate_chunks(chunks)

        if analysis.intent == "exact_identifier":
            matches = identifier_result.matches if identifier_result else []
            conflicts = identifier_result.conflicting_associations if identifier_result else []
            if not matches:
                return ResolvedEvidence(
                    chunks=[],
                    identifier_matches=[],
                    conflicting_evidence=[],
                    ambiguity_detected=False,
                    sufficient_evidence=False,
                    sufficiency_reason="Requested exact identifier was not found in the user's completed documents.",
                    diagnostics=diagnostics,
                )

            verified_matches = self._verify_identifier_matches(
                matches,
                analysis.target_attribute,
            )
            if conflicts:
                expanded = await self._expand_identifier_context(
                    user,
                    access_token,
                    deduped,
                )
                return ResolvedEvidence(
                    chunks=expanded,
                    identifier_matches=matches,
                    conflicting_evidence=conflicts,
                    ambiguity_detected=True,
                    sufficient_evidence=False,
                    sufficiency_reason=(
                        "Multiple conflicting records match the requested identifier."
                    ),
                    diagnostics=diagnostics,
                )

            if analysis.target_attribute and not verified_matches:
                expanded = await self._expand_identifier_context(
                    user,
                    access_token,
                    deduped,
                )
                return ResolvedEvidence(
                    chunks=expanded,
                    identifier_matches=matches,
                    conflicting_evidence=[],
                    ambiguity_detected=False,
                    sufficient_evidence=bool(expanded),
                    sufficiency_reason=(
                        f"Identifier matched, but '{analysis.target_attribute}' was not directly verified in the row context; expanded neighboring chunk context."
                    ),
                    diagnostics=diagnostics,
                )

            return ResolvedEvidence(
                chunks=deduped,
                identifier_matches=matches,
                conflicting_evidence=[],
                ambiguity_detected=False,
                sufficient_evidence=True,
                sufficiency_reason="Exact identifier match verified.",
                diagnostics=diagnostics,
            )

        if not deduped:
            return ResolvedEvidence(
                chunks=[],
                sufficient_evidence=False,
                sufficiency_reason="No matching chunks passed retrieval.",
                diagnostics=diagnostics,
            )

        return ResolvedEvidence(
            chunks=deduped,
            sufficient_evidence=True,
            sufficiency_reason="Retrieved grounded chunks.",
            diagnostics=diagnostics,
        )

    @staticmethod
    def _deduplicate_chunks(chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        deduped: list[RetrievedChunk] = []
        seen_ids: set[UUID] = set()
        for chunk in chunks:
            if chunk.chunk_id in seen_ids or not chunk.content.strip():
                continue
            page_number = chunk.page_number if chunk.page_number and chunk.page_number >= 1 else None
            if page_number != chunk.page_number:
                chunk = chunk.model_copy(update={"page_number": page_number})
            seen_ids.add(chunk.chunk_id)
            deduped.append(chunk)
        return deduped

    @staticmethod
    def _verify_identifier_matches(
        matches: list[IdentifierMatch],
        target_attribute: str | None,
    ) -> list[IdentifierMatch]:
        if not target_attribute:
            return matches
        keyword = target_attribute.split()[0].casefold()
        verified: list[IdentifierMatch] = []
        for match in matches:
            haystack = " ".join(
                part
                for part in (
                    match.section_heading or "",
                    match.hall_number or "",
                    match.associated_label or "",
                    match.associated_value or "",
                    match.context_text,
                )
                if part
            ).casefold()
            norm_id = normalize_identifier(match.identifier_value)
            has_hall_field = bool(match.hall_number) and keyword in {"hall", "room"}
            if norm_id in normalize_identifier(haystack) and (
                has_hall_field
                or keyword in haystack
                or bool(re.search(r"\b(?:hall|room|seat|venue)\b", haystack))
            ):
                verified.append(match)
        return verified

    async def _expand_identifier_context(
        self,
        user: VerifiedUser,
        access_token: str,
        chunks: list[RetrievedChunk],
    ) -> list[RetrievedChunk]:
        if self._rest is None or not chunks:
            return chunks
        expanded = list(chunks)
        seen_ids = {chunk.chunk_id for chunk in expanded}
        for chunk in chunks[:2]:
            chunk_index = chunk.metadata.get("chunk_index")
            if not isinstance(chunk_index, int) or isinstance(chunk_index, bool):
                continue
            try:
                neighbors = await self._rest.request(
                    "POST",
                    CONTEXT_WINDOW_RPC_PATH,
                    user,
                    access_token,
                    json={
                        "p_document_id": str(chunk.document_id),
                        "p_chunk_index": chunk_index,
                        "p_window": 1,
                    },
                )
            except SupabaseRestError:
                continue
            if not isinstance(neighbors, list):
                continue
            for row in neighbors:
                if not isinstance(row, dict):
                    continue
                try:
                    neighbor = RetrievedChunk.model_validate(
                        {**row, "similarity": chunk.similarity, "semantic_match": False}
                    )
                except ValueError:
                    continue
                if neighbor.chunk_id not in seen_ids and neighbor.content.strip():
                    seen_ids.add(neighbor.chunk_id)
                    expanded.append(neighbor)
        return expanded
