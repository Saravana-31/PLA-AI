import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.modules.memory.extraction_service import (
    ExtractionChunkInput,
    KnowledgeExtractionError,
    KnowledgeExtractionService,
    compute_content_hash,
)
from app.modules.memory.normalization import (
    classify_fact_relationship,
    normalize_entity_name,
    normalize_entity_type,
    normalize_fact_category,
    normalize_object_value,
    normalize_predicate,
    normalize_text,
    parse_optional_datetime,
    resolve_entity_match,
)
from app.schemas.memory import (
    ConflictResolutionRequest,
    EntityAlias,
    EntityRelationshipResponse,
    ExtractionJobResponse,
    KnowledgeEntityDetail,
    KnowledgeEntitySummary,
    KnowledgeExtractionOutput,
    MemoryDashboardSummary,
    MemoryEntityListResponse,
    MemoryFactDetail,
    MemoryFactSummary,
    MemoryListResponse,
    MemorySourceResponse,
    MemoryUpdateRequest,
    SourceType,
    VerificationStatus,
)
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

logger = logging.getLogger(__name__)

ENTITY_COLUMNS = (
    "id,user_id,canonical_name,normalized_name,entity_type,description,"
    "aliases,metadata,created_at,updated_at"
)
FACT_COLUMNS = (
    "id,user_id,subject_entity_id,predicate,normalized_predicate,object_value,"
    "normalized_object_value,object_entity_id,fact_category,confidence,source_type,"
    "verification_status,conflict_group_id,valid_from,valid_until,source_date,"
    "extracted_at,created_at,updated_at,metadata"
)
SOURCE_COLUMNS = (
    "id,user_id,fact_id,source_type,document_id,chunk_id,conversation_id,message_id,"
    "page_number,source_excerpt,source_reference,source_date,created_at"
)
RELATIONSHIP_COLUMNS = (
    "id,user_id,source_entity_id,target_entity_id,relationship_type,fact_id,"
    "confidence,source_reference,created_at,updated_at"
)
JOB_COLUMNS = (
    "id,user_id,source_type,source_id,content_hash,status,error_message,"
    "facts_extracted,entities_extracted,created_at,updated_at,completed_at"
)


class MemoryServiceError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        self.status_code = status_code
        super().__init__(message)


class MemoryService:
    def __init__(
        self,
        settings: Settings,
        rest: SupabaseRestService | None = None,
    ) -> None:
        self._settings = settings
        self._rest = rest or SupabaseRestService(settings)

    async def list_memories(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        limit: int = 20,
        offset: int = 0,
        category: str | None = None,
        entity_type: str | None = None,
        verification_status: VerificationStatus | None = None,
        source_type: SourceType | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> MemoryListResponse:
        params: dict[str, str] = {
            "select": FACT_COLUMNS,
            "user_id": f"eq.{user.id}",
            "order": "updated_at.desc",
        }
        if category:
            params["fact_category"] = f"eq.{normalize_text(category)}"
        if verification_status:
            params["verification_status"] = f"eq.{verification_status}"
        if source_type:
            params["source_type"] = f"eq.{source_type}"

        all_facts_raw = await self._request(
            "GET",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params=params,
        )
        if not isinstance(all_facts_raw, list):
            raise MemoryServiceError("Memory service returned an invalid response.")

        entities_map = await self._load_entities_map(user, access_token)
        sources_by_fact = await self._load_primary_sources_map(user, access_token)

        filtered: list[MemoryFactSummary] = []
        search_norm = normalize_text(search).casefold() if search else None
        etype_norm = normalize_entity_type(entity_type) if entity_type else None

        for row in all_facts_raw:
            summary = self._build_fact_summary(row, entities_map, sources_by_fact)
            if etype_norm and normalize_entity_type(summary.subject_type) != etype_norm:
                continue
            if date_from and summary.updated_at < date_from:
                continue
            if date_to and summary.updated_at > date_to:
                continue
            if search_norm:
                haystack = (
                    f"{summary.subject_name} {summary.predicate} "
                    f"{summary.object_value} {summary.fact_category}"
                ).casefold()
                if search_norm not in haystack:
                    continue
            filtered.append(summary)

        summary_counts = await self._compute_dashboard_summary(user, access_token)
        page_items = filtered[offset : offset + limit]
        return MemoryListResponse(
            items=page_items,
            total=len(filtered),
            limit=limit,
            offset=offset,
            summary=summary_counts,
        )

    async def get_memory(
        self,
        user: VerifiedUser,
        access_token: str,
        memory_id: UUID,
    ) -> MemoryFactDetail | None:
        rows = await self._request(
            "GET",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={
                "select": FACT_COLUMNS,
                "id": f"eq.{memory_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        row = rows[0]
        entities_map = await self._load_entities_map(user, access_token)
        sources = await self._load_sources_for_fact(user, access_token, memory_id)
        sources_by_fact = {str(memory_id): sources[0]} if sources else {}
        base = self._build_fact_summary(row, entities_map, sources_by_fact)

        relationships = await self._load_relationships_for_entity(
            user,
            access_token,
            base.subject_entity_id,
            entities_map,
        )
        conflicting_facts: list[MemoryFactSummary] = []
        if base.conflict_group_id is not None:
            conflict_rows = await self._request(
                "GET",
                "/rest/v1/knowledge_facts",
                user,
                access_token,
                params={
                    "select": FACT_COLUMNS,
                    "user_id": f"eq.{user.id}",
                    "conflict_group_id": f"eq.{base.conflict_group_id}",
                    "id": f"neq.{memory_id}",
                },
            )
            if isinstance(conflict_rows, list):
                conflicting_facts = [
                    self._build_fact_summary(item, entities_map, sources_by_fact)
                    for item in conflict_rows
                ]

        metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
        audit_log = metadata.get("audit_log") if isinstance(metadata.get("audit_log"), list) else []
        return MemoryFactDetail(
            **base.model_dump(),
            sources=sources,
            relationships=relationships,
            conflicting_facts=conflicting_facts,
            audit_log=audit_log,
        )

    async def confirm_memory(
        self,
        user: VerifiedUser,
        access_token: str,
        memory_id: UUID,
    ) -> MemoryFactDetail | None:
        return await self._transition_status(
            user, access_token, memory_id, "confirmed", action_label="confirmed"
        )

    async def reject_memory(
        self,
        user: VerifiedUser,
        access_token: str,
        memory_id: UUID,
    ) -> MemoryFactDetail | None:
        return await self._transition_status(
            user, access_token, memory_id, "rejected", action_label="rejected"
        )

    async def archive_memory(
        self,
        user: VerifiedUser,
        access_token: str,
        memory_id: UUID,
    ) -> MemoryFactDetail | None:
        return await self._transition_status(
            user, access_token, memory_id, "archived", action_label="archived"
        )

    async def update_memory(
        self,
        user: VerifiedUser,
        access_token: str,
        memory_id: UUID,
        payload: MemoryUpdateRequest,
    ) -> MemoryFactDetail | None:
        existing = await self._get_fact_row(user, access_token, memory_id)
        if existing is None:
            return None

        updates: dict[str, Any] = {}
        changes: dict[str, Any] = {}
        if payload.predicate is not None:
            clean_pred = normalize_text(payload.predicate)
            updates["predicate"] = clean_pred
            updates["normalized_predicate"] = normalize_predicate(clean_pred)
            changes["predicate"] = clean_pred
        if payload.object_value is not None:
            clean_obj = normalize_text(payload.object_value)
            updates["object_value"] = clean_obj
            updates["normalized_object_value"] = normalize_object_value(clean_obj)
            changes["object_value"] = clean_obj
        if payload.fact_category is not None:
            clean_cat = normalize_text(payload.fact_category)
            updates["fact_category"] = clean_cat
            changes["fact_category"] = clean_cat
        if payload.valid_from is not None:
            updates["valid_from"] = payload.valid_from.isoformat()
            changes["valid_from"] = updates["valid_from"]
        if payload.valid_until is not None:
            updates["valid_until"] = payload.valid_until.isoformat()
            changes["valid_until"] = updates["valid_until"]
        if payload.verification_status is not None:
            updates["verification_status"] = payload.verification_status
            changes["verification_status"] = payload.verification_status

        if updates:
            updates["metadata"] = self._append_audit_entry(
                existing.get("metadata"),
                action="edited",
                details=changes,
            )
            await self._request(
                "PATCH",
                "/rest/v1/knowledge_facts",
                user,
                access_token,
                params={"id": f"eq.{memory_id}", "user_id": f"eq.{user.id}"},
                json=updates,
                prefer="return=minimal",
            )
        return await self.get_memory(user, access_token, memory_id)

    async def delete_memory(
        self,
        user: VerifiedUser,
        access_token: str,
        memory_id: UUID,
    ) -> bool:
        deleted = await self._request(
            "DELETE",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={"id": f"eq.{memory_id}", "user_id": f"eq.{user.id}"},
            prefer="return=representation",
        )
        return isinstance(deleted, list) and len(deleted) > 0

    async def resolve_conflict(
        self,
        user: VerifiedUser,
        access_token: str,
        conflict_group_id: UUID,
        payload: ConflictResolutionRequest,
    ) -> MemoryFactDetail | None:
        rows = await self._request(
            "GET",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={
                "select": FACT_COLUMNS,
                "user_id": f"eq.{user.id}",
                "conflict_group_id": f"eq.{conflict_group_id}",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        row_ids = {str(r["id"]) for r in rows}
        if str(payload.winning_fact_id) not in row_ids:
            raise MemoryServiceError("Winning fact does not belong to this conflict group.", 400)

        other_status: VerificationStatus = (
            "archived" if payload.other_action == "archive" else "rejected"
        )
        for row in rows:
            fact_id = UUID(str(row["id"]))
            is_winner = fact_id == payload.winning_fact_id
            next_status: VerificationStatus = "confirmed" if is_winner else other_status
            next_metadata = self._append_audit_entry(
                row.get("metadata"),
                action="conflict_resolved",
                details={
                    "conflict_group_id": str(conflict_group_id),
                    "resolution": "selected_winner" if is_winner else other_status,
                },
            )
            await self._request(
                "PATCH",
                "/rest/v1/knowledge_facts",
                user,
                access_token,
                params={"id": f"eq.{fact_id}", "user_id": f"eq.{user.id}"},
                json={
                    "verification_status": next_status,
                    "metadata": next_metadata,
                },
                prefer="return=minimal",
            )
        return await self.get_memory(user, access_token, payload.winning_fact_id)

    async def list_entities(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        limit: int = 30,
        offset: int = 0,
        entity_type: str | None = None,
        search: str | None = None,
    ) -> MemoryEntityListResponse:
        params: dict[str, str] = {
            "select": ENTITY_COLUMNS,
            "user_id": f"eq.{user.id}",
            "order": "updated_at.desc",
        }
        if entity_type:
            params["entity_type"] = f"eq.{normalize_entity_type(entity_type)}"
        rows = await self._request(
            "GET",
            "/rest/v1/knowledge_entities",
            user,
            access_token,
            params=params,
        )
        if not isinstance(rows, list):
            raise MemoryServiceError("Entity service returned an invalid response.")

        search_norm = normalize_text(search).casefold() if search else None
        parsed: list[KnowledgeEntitySummary] = []
        for row in rows:
            entity = self._parse_entity(row)
            if search_norm:
                alias_text = " ".join(a.value for a in entity.aliases)
                haystack = f"{entity.canonical_name} {entity.entity_type} {alias_text}".casefold()
                if search_norm not in haystack:
                    continue
            parsed.append(entity)
        return MemoryEntityListResponse(
            items=parsed[offset : offset + limit],
            total=len(parsed),
            limit=limit,
            offset=offset,
        )

    async def get_entity(
        self,
        user: VerifiedUser,
        access_token: str,
        entity_id: UUID,
    ) -> KnowledgeEntityDetail | None:
        entities_map = await self._load_entities_map(user, access_token)
        entity_row = entities_map.get(str(entity_id))
        if entity_row is None:
            return None
        entity = self._parse_entity(entity_row)

        fact_rows = await self._request(
            "GET",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={
                "select": FACT_COLUMNS,
                "user_id": f"eq.{user.id}",
                "or": f"(subject_entity_id.eq.{entity_id},object_entity_id.eq.{entity_id})",
                "order": "updated_at.desc",
                "limit": "50",
            },
        )
        sources_by_fact = await self._load_primary_sources_map(user, access_token)
        facts = [
            self._build_fact_summary(row, entities_map, sources_by_fact)
            for row in (fact_rows if isinstance(fact_rows, list) else [])
        ]
        relationships = await self._load_relationships_for_entity(
            user, access_token, entity_id, entities_map
        )
        supporting_sources: list[MemorySourceResponse] = []
        for fact in facts[:20]:
            supporting_sources.extend(await self._load_sources_for_fact(user, access_token, fact.id))
        return KnowledgeEntityDetail(
            **entity.model_dump(),
            facts=facts,
            relationships=relationships,
            sources=supporting_sources,
        )

    async def get_extraction_job(
        self,
        user: VerifiedUser,
        access_token: str,
        job_id: UUID,
    ) -> ExtractionJobResponse | None:
        rows = await self._request(
            "GET",
            "/rest/v1/memory_extraction_jobs",
            user,
            access_token,
            params={
                "select": JOB_COLUMNS,
                "id": f"eq.{job_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        return ExtractionJobResponse.model_validate(rows[0])

    async def find_completed_job_by_hash(
        self,
        user: VerifiedUser,
        access_token: str,
        source_type: str,
        source_id: UUID,
        content_hash: str,
    ) -> ExtractionJobResponse | None:
        rows = await self._request(
            "GET",
            "/rest/v1/memory_extraction_jobs",
            user,
            access_token,
            params={
                "select": JOB_COLUMNS,
                "user_id": f"eq.{user.id}",
                "source_type": f"eq.{source_type}",
                "source_id": f"eq.{source_id}",
                "content_hash": f"eq.{content_hash}",
                "status": "eq.completed",
                "order": "created_at.desc",
                "limit": "1",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        return ExtractionJobResponse.model_validate(rows[0])

    async def create_extraction_job(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        source_type: str,
        source_id: UUID,
        content_hash: str | None = None,
    ) -> ExtractionJobResponse:
        # Prevent duplicate active jobs for the same source
        active_rows = await self._request(
            "GET",
            "/rest/v1/memory_extraction_jobs",
            user,
            access_token,
            params={
                "select": JOB_COLUMNS,
                "user_id": f"eq.{user.id}",
                "source_type": f"eq.{source_type}",
                "source_id": f"eq.{source_id}",
                "status": "in.(pending,processing)",
                "order": "created_at.desc",
                "limit": "1",
            },
        )
        if isinstance(active_rows, list) and active_rows:
            return ExtractionJobResponse.model_validate(active_rows[0])

        rows = await self._request(
            "POST",
            "/rest/v1/memory_extraction_jobs",
            user,
            access_token,
            json={
                "user_id": user.id,
                "source_type": source_type,
                "source_id": str(source_id),
                "content_hash": content_hash,
                "status": "pending",
            },
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            raise MemoryServiceError("Could not create memory extraction job.")
        return ExtractionJobResponse.model_validate(rows[0])

    async def run_document_extraction_job(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        job_id: UUID,
        document_id: UUID,
        document_title: str,
        chunks: list[ExtractionChunkInput],
        extractor: KnowledgeExtractionService,
    ) -> ExtractionJobResponse:
        await self._update_job(user, access_token, job_id, status="processing")
        try:
            extracted_batches = await extractor.extract_from_document_chunks(
                chunks,
                document_title=document_title,
                batch_size=self._settings.memory_extraction_batch_size,
            )
            entities_count = 0
            facts_count = 0
            for chunk, output in extracted_batches:
                source_ref = (
                    f"{document_title} (p. {chunk.page_number})"
                    if chunk.page_number is not None
                    else document_title
                )
                e_cnt, f_cnt = await self.persist_extraction_output(
                    user,
                    access_token,
                    output=output,
                    source_type="document",
                    source_reference=source_ref,
                    document_id=document_id,
                    chunk_id=chunk.chunk_id,
                    page_number=chunk.page_number,
                )
                entities_count += e_cnt
                facts_count += f_cnt
            return await self._update_job(
                user,
                access_token,
                job_id,
                status="completed",
                facts_extracted=facts_count,
                entities_extracted=entities_count,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as error:
            logger.warning("Document memory extraction job %s failed: %s", job_id, type(error).__name__)
            return await self._update_job(
                user,
                access_token,
                job_id,
                status="failed",
                error_message=str(error)[:400],
            )

    async def run_conversation_extraction_job(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        job_id: UUID,
        conversation_id: UUID,
        message_id: UUID,
        message_content: str,
        extractor: KnowledgeExtractionService,
    ) -> ExtractionJobResponse:
        await self._update_job(user, access_token, job_id, status="processing")
        try:
            output = await extractor.extract_from_user_message(message_content)
            e_cnt, f_cnt = await self.persist_extraction_output(
                user,
                access_token,
                output=output,
                source_type="conversation",
                source_reference=f"Conversation {conversation_id}",
                conversation_id=conversation_id,
                message_id=message_id,
            )
            return await self._update_job(
                user,
                access_token,
                job_id,
                status="completed",
                facts_extracted=f_cnt,
                entities_extracted=e_cnt,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as error:
            logger.warning(
                "Conversation memory extraction job %s failed: %s", job_id, type(error).__name__
            )
            return await self._update_job(
                user,
                access_token,
                job_id,
                status="failed",
                error_message=str(error)[:400],
            )

    async def persist_extraction_output(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        output: KnowledgeExtractionOutput,
        source_type: SourceType,
        source_reference: str,
        document_id: UUID | None = None,
        chunk_id: UUID | None = None,
        conversation_id: UUID | None = None,
        message_id: UUID | None = None,
        page_number: int | None = None,
    ) -> tuple[int, int]:
        entities_created = 0
        facts_created = 0
        entity_cache: dict[tuple[str, str], UUID] = {}

        for entity in output.entities:
            eid, created = await self._upsert_entity(
                user,
                access_token,
                name=entity.name,
                entity_type=entity.entity_type,
                description=entity.description,
                aliases=entity.aliases,
                source_reference=source_reference,
            )
            entity_cache[(normalize_entity_name(entity.name, entity.entity_type), normalize_entity_type(entity.entity_type))] = eid
            if created:
                entities_created += 1

        for fact in output.facts:
            subj_name = fact.subject_name
            subj_type = normalize_entity_type(fact.resolved_subject_type)
            subj_key = (normalize_entity_name(subj_name, subj_type), subj_type)
            if subj_key not in entity_cache:
                eid, created = await self._upsert_entity(
                    user,
                    access_token,
                    name=subj_name,
                    entity_type=subj_type,
                    source_reference=source_reference,
                )
                entity_cache[subj_key] = eid
                if created:
                    entities_created += 1
            subject_entity_id = entity_cache[subj_key]

            obj_name = fact.object_name
            obj_type_raw = fact.resolved_object_type
            object_entity_id: UUID | None = None
            if obj_type_raw:
                obj_type = normalize_entity_type(obj_type_raw)
                obj_key = (normalize_entity_name(obj_name, obj_type), obj_type)
                if obj_key not in entity_cache:
                    oeid, created = await self._upsert_entity(
                        user,
                        access_token,
                        name=obj_name,
                        entity_type=obj_type,
                        source_reference=source_reference,
                    )
                    entity_cache[obj_key] = oeid
                    if created:
                        entities_created += 1
                object_entity_id = entity_cache[obj_key]

            created_fact = await self._insert_fact_with_dedup_and_conflict(
                user,
                access_token,
                subject_entity_id=subject_entity_id,
                predicate=fact.predicate,
                object_value=obj_name,
                object_entity_id=object_entity_id,
                object_type=obj_type_raw,
                fact_category=normalize_fact_category(fact.resolved_category),
                confidence=fact.confidence,
                source_type=source_type,
                source_excerpt=fact.source_excerpt,
                source_reference=source_reference,
                valid_from=parse_optional_datetime(fact.valid_from),
                valid_until=parse_optional_datetime(fact.valid_until),
                source_date=parse_optional_datetime(fact.source_date),
                document_id=document_id,
                chunk_id=chunk_id,
                conversation_id=conversation_id,
                message_id=message_id,
                page_number=page_number,
            )
            if created_fact:
                facts_created += 1

        return entities_created, facts_created

    async def retrieve_relevant_memories(
        self,
        user: VerifiedUser,
        access_token: str,
        query: str,
        *,
        limit: int | None = None,
    ) -> list[MemoryFactDetail]:
        """Bounded retrieval of confirmed and relevant pending/conflicted facts for RAG."""
        max_items = limit or self._settings.memory_retrieval_limit
        rows = await self._request(
            "GET",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={
                "select": FACT_COLUMNS,
                "user_id": f"eq.{user.id}",
                "verification_status": "in.(confirmed,pending_review,conflicted)",
                "order": "updated_at.desc",
                "limit": "100",
            },
        )
        if not isinstance(rows, list) or not rows:
            return []

        entities_map = await self._load_entities_map(user, access_token)
        sources_by_fact = await self._load_primary_sources_map(user, access_token)
        terms = {
            token
            for token in normalize_text(query).casefold().split()
            if len(token) >= 2
        }
        now = datetime.now(timezone.utc)
        scored: list[tuple[float, MemoryFactSummary]] = []
        for row in rows:
            fact = self._build_fact_summary(row, entities_map, sources_by_fact)
            text_blob = (
                f"{fact.subject_name} {fact.predicate} {fact.object_value} {fact.fact_category}"
            ).casefold()
            overlap = sum(1 for t in terms if t in text_blob)
            if terms and overlap == 0:
                continue
            score = float(overlap)
            if fact.verification_status == "confirmed":
                score += 3.0
            elif fact.verification_status == "conflicted":
                score += 1.5
            # Penalize expired historical facts unless query asks about past
            if fact.valid_until and fact.valid_until < now:
                score -= 0.5
            scored.append((score, fact))

        scored.sort(key=lambda item: item[0], reverse=True)
        selected: list[MemoryFactDetail] = []
        for _score, fact in scored[:max_items]:
            sources = await self._load_sources_for_fact(user, access_token, fact.id)
            selected.append(MemoryFactDetail(**fact.model_dump(), sources=sources))
        return selected

    async def _upsert_entity(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        name: str,
        entity_type: str,
        description: str | None = None,
        aliases: list[str] | None = None,
        source_reference: str | None = None,
    ) -> tuple[UUID, bool]:
        clean_name = normalize_text(name)
        etype = normalize_entity_type(entity_type)
        norm_name = normalize_entity_name(clean_name, etype)

        existing_rows = await self._request(
            "GET",
            "/rest/v1/knowledge_entities",
            user,
            access_token,
            params={
                "select": ENTITY_COLUMNS,
                "user_id": f"eq.{user.id}",
                "entity_type": f"eq.{etype}",
            },
        )
        rows_list = existing_rows if isinstance(existing_rows, list) else []
        resolution = resolve_entity_match(rows_list, clean_name, etype)
        if resolution.outcome == "exact_match" and resolution.matched_entity_id:
            entity_id = UUID(resolution.matched_entity_id)
            row = next((r for r in rows_list if str(r.get("id")) == resolution.matched_entity_id), {})
            raw_aliases = row.get("aliases") if isinstance(row.get("aliases"), list) else []
            alias_values = [
                str(item.get("value"))
                for item in raw_aliases
                if isinstance(item, dict) and isinstance(item.get("value"), str)
            ]
            existing_folded = {a.casefold() for a in alias_values}
            if (
                clean_name.casefold() != str(row.get("canonical_name", "")).casefold()
                and clean_name.casefold() not in existing_folded
            ):
                updated_aliases = [
                    *raw_aliases,
                    {
                        "value": clean_name,
                        "normalized": norm_name,
                        "source": source_reference,
                    },
                ]
                await self._request(
                    "PATCH",
                    "/rest/v1/knowledge_entities",
                    user,
                    access_token,
                    params={"id": f"eq.{entity_id}", "user_id": f"eq.{user.id}"},
                    json={"aliases": updated_aliases},
                    prefer="return=minimal",
                )
            return entity_id, False

        alias_entries = [
            {"value": normalize_text(a), "normalized": normalize_entity_name(a, etype), "source": source_reference}
            for a in (aliases or [])
            if normalize_text(a)
        ]
        entity_metadata: dict[str, Any] = {"resolution_status": resolution.outcome}
        if resolution.candidate_entity_ids:
            entity_metadata["candidate_entity_ids"] = list(resolution.candidate_entity_ids)
        created = await self._request(
            "POST",
            "/rest/v1/knowledge_entities",
            user,
            access_token,
            json={
                "user_id": user.id,
                "canonical_name": clean_name,
                "normalized_name": norm_name,
                "entity_type": etype,
                "description": description,
                "aliases": alias_entries,
                "metadata": entity_metadata,
            },
            prefer="return=representation",
        )
        if not isinstance(created, list) or not created:
            raise MemoryServiceError("Could not persist knowledge entity.")
        return UUID(str(created[0]["id"])), True

    async def _insert_fact_with_dedup_and_conflict(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        subject_entity_id: UUID,
        predicate: str,
        object_value: str,
        object_entity_id: UUID | None,
        object_type: str | None,
        fact_category: str,
        confidence: float,
        source_type: SourceType,
        source_excerpt: str,
        source_reference: str,
        valid_from: datetime | None,
        valid_until: datetime | None,
        source_date: datetime | None,
        document_id: UUID | None,
        chunk_id: UUID | None,
        conversation_id: UUID | None,
        message_id: UUID | None,
        page_number: int | None,
    ) -> bool:
        clean_pred = normalize_text(predicate)
        norm_pred = normalize_predicate(clean_pred)
        clean_obj = normalize_text(object_value)
        norm_obj = normalize_object_value(clean_obj, object_type)

        existing_rows = await self._request(
            "GET",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={
                "select": FACT_COLUMNS,
                "user_id": f"eq.{user.id}",
                "subject_entity_id": f"eq.{subject_entity_id}",
                "normalized_predicate": f"eq.{norm_pred}",
                "verification_status": "neq.rejected",
            },
        )
        conflict_group_id: UUID | None = None
        if isinstance(existing_rows, list):
            for existing in existing_rows:
                relation = classify_fact_relationship(
                    existing_subject_id=str(existing["subject_entity_id"]),
                    existing_predicate_norm=str(existing["normalized_predicate"]),
                    existing_object_norm=str(existing["normalized_object_value"]),
                    existing_valid_from=parse_optional_datetime(existing.get("valid_from")),
                    existing_valid_until=parse_optional_datetime(existing.get("valid_until")),
                    new_subject_id=str(subject_entity_id),
                    new_predicate_norm=norm_pred,
                    new_object_norm=norm_obj,
                    new_valid_from=valid_from,
                    new_valid_until=valid_until,
                )
                if relation == "duplicate":
                    # Attach provenance source to existing fact instead of duplicating
                    await self._insert_source(
                        user,
                        access_token,
                        fact_id=UUID(str(existing["id"])),
                        source_type=source_type,
                        source_excerpt=source_excerpt,
                        source_reference=source_reference,
                        source_date=source_date,
                        document_id=document_id,
                        chunk_id=chunk_id,
                        conversation_id=conversation_id,
                        message_id=message_id,
                        page_number=page_number,
                    )
                    return False
                if relation == "conflict":
                    existing_group = existing.get("conflict_group_id")
                    conflict_group_id = UUID(str(existing_group)) if existing_group else uuid4()
                    await self._request(
                        "PATCH",
                        "/rest/v1/knowledge_facts",
                        user,
                        access_token,
                        params={"id": f"eq.{existing['id']}", "user_id": f"eq.{user.id}"},
                        json={
                            "verification_status": "conflicted",
                            "conflict_group_id": str(conflict_group_id),
                        },
                        prefer="return=minimal",
                    )

        initial_status: VerificationStatus = (
            "conflicted" if conflict_group_id is not None else "pending_review"
        )
        created_rows = await self._request(
            "POST",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            json={
                "user_id": user.id,
                "subject_entity_id": str(subject_entity_id),
                "predicate": clean_pred,
                "normalized_predicate": norm_pred,
                "object_value": clean_obj,
                "normalized_object_value": norm_obj,
                "object_entity_id": str(object_entity_id) if object_entity_id else None,
                "fact_category": normalize_text(fact_category),
                "confidence": confidence,
                "source_type": source_type,
                "verification_status": initial_status,
                "conflict_group_id": str(conflict_group_id) if conflict_group_id else None,
                "valid_from": valid_from.isoformat() if valid_from else None,
                "valid_until": valid_until.isoformat() if valid_until else None,
                "source_date": source_date.isoformat() if source_date else None,
                "metadata": {
                    "audit_log": [
                        {
                            "action": "extracted",
                            "status": initial_status,
                            "at": datetime.now(timezone.utc).isoformat(),
                            "source_reference": source_reference,
                        }
                    ]
                },
            },
            prefer="return=representation",
        )
        if not isinstance(created_rows, list) or not created_rows:
            raise MemoryServiceError("Could not persist extracted fact.")
        fact_id = UUID(str(created_rows[0]["id"]))

        await self._insert_source(
            user,
            access_token,
            fact_id=fact_id,
            source_type=source_type,
            source_excerpt=source_excerpt,
            source_reference=source_reference,
            source_date=source_date,
            document_id=document_id,
            chunk_id=chunk_id,
            conversation_id=conversation_id,
            message_id=message_id,
            page_number=page_number,
        )

        if object_entity_id is not None:
            await self._request(
                "POST",
                "/rest/v1/entity_relationships",
                user,
                access_token,
                json={
                    "user_id": user.id,
                    "source_entity_id": str(subject_entity_id),
                    "target_entity_id": str(object_entity_id),
                    "relationship_type": norm_pred,
                    "fact_id": str(fact_id),
                    "confidence": confidence,
                    "source_reference": source_reference,
                },
                prefer="return=minimal",
            )
        return True

    async def _insert_source(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        fact_id: UUID,
        source_type: SourceType,
        source_excerpt: str,
        source_reference: str,
        source_date: datetime | None,
        document_id: UUID | None,
        chunk_id: UUID | None,
        conversation_id: UUID | None,
        message_id: UUID | None,
        page_number: int | None,
    ) -> None:
        await self._request(
            "POST",
            "/rest/v1/memory_sources",
            user,
            access_token,
            json={
                "user_id": user.id,
                "fact_id": str(fact_id),
                "source_type": source_type,
                "document_id": str(document_id) if document_id else None,
                "chunk_id": str(chunk_id) if chunk_id else None,
                "conversation_id": str(conversation_id) if conversation_id else None,
                "message_id": str(message_id) if message_id else None,
                "page_number": page_number,
                "source_excerpt": source_excerpt[:2000],
                "source_reference": source_reference[:500],
                "source_date": source_date.isoformat() if source_date else None,
            },
            prefer="return=minimal",
        )

    async def _transition_status(
        self,
        user: VerifiedUser,
        access_token: str,
        memory_id: UUID,
        status: VerificationStatus,
        *,
        action_label: str,
    ) -> MemoryFactDetail | None:
        existing = await self._get_fact_row(user, access_token, memory_id)
        if existing is None:
            return None
        metadata = self._append_audit_entry(
            existing.get("metadata"),
            action=action_label,
            details={"verification_status": status},
        )
        await self._request(
            "PATCH",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={"id": f"eq.{memory_id}", "user_id": f"eq.{user.id}"},
            json={"verification_status": status, "metadata": metadata},
            prefer="return=minimal",
        )
        return await self.get_memory(user, access_token, memory_id)

    async def _get_fact_row(
        self,
        user: VerifiedUser,
        access_token: str,
        memory_id: UUID,
    ) -> dict[str, Any] | None:
        rows = await self._request(
            "GET",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={
                "select": FACT_COLUMNS,
                "id": f"eq.{memory_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        return rows[0]

    async def _update_job(
        self,
        user: VerifiedUser,
        access_token: str,
        job_id: UUID,
        **fields: Any,
    ) -> ExtractionJobResponse:
        rows = await self._request(
            "PATCH",
            "/rest/v1/memory_extraction_jobs",
            user,
            access_token,
            params={"id": f"eq.{job_id}", "user_id": f"eq.{user.id}"},
            json=fields,
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            raise MemoryServiceError("Could not update extraction job.")
        return ExtractionJobResponse.model_validate(rows[0])

    async def _compute_dashboard_summary(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> MemoryDashboardSummary:
        rows = await self._request(
            "GET",
            "/rest/v1/knowledge_facts",
            user,
            access_token,
            params={"select": "verification_status", "user_id": f"eq.{user.id}"},
        )
        counts = {
            "confirmed": 0,
            "pending_review": 0,
            "conflicted": 0,
            "archived": 0,
            "rejected": 0,
        }
        if isinstance(rows, list):
            for row in rows:
                status = row.get("verification_status")
                if status in counts:
                    counts[status] += 1
        return MemoryDashboardSummary(
            total_facts=sum(counts.values()),
            confirmed_facts=counts["confirmed"],
            pending_review_facts=counts["pending_review"],
            conflicted_facts=counts["conflicted"],
            archived_facts=counts["archived"],
            rejected_facts=counts["rejected"],
        )

    async def _load_entities_map(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> dict[str, dict[str, Any]]:
        rows = await self._request(
            "GET",
            "/rest/v1/knowledge_entities",
            user,
            access_token,
            params={"select": ENTITY_COLUMNS, "user_id": f"eq.{user.id}"},
        )
        if not isinstance(rows, list):
            return {}
        return {str(row["id"]): row for row in rows if "id" in row}

    async def _load_primary_sources_map(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> dict[str, MemorySourceResponse]:
        rows = await self._request(
            "GET",
            "/rest/v1/memory_sources",
            user,
            access_token,
            params={
                "select": SOURCE_COLUMNS,
                "user_id": f"eq.{user.id}",
                "order": "created_at.desc",
                "limit": "500",
            },
        )
        result: dict[str, MemorySourceResponse] = {}
        if isinstance(rows, list):
            for row in rows:
                fid = str(row.get("fact_id"))
                if fid not in result:
                    result[fid] = MemorySourceResponse.model_validate(row)
        return result

    async def _load_sources_for_fact(
        self,
        user: VerifiedUser,
        access_token: str,
        fact_id: UUID,
    ) -> list[MemorySourceResponse]:
        rows = await self._request(
            "GET",
            "/rest/v1/memory_sources",
            user,
            access_token,
            params={
                "select": SOURCE_COLUMNS,
                "user_id": f"eq.{user.id}",
                "fact_id": f"eq.{fact_id}",
                "order": "created_at.desc",
            },
        )
        if not isinstance(rows, list):
            return []
        return [MemorySourceResponse.model_validate(row) for row in rows]

    async def _load_relationships_for_entity(
        self,
        user: VerifiedUser,
        access_token: str,
        entity_id: UUID,
        entities_map: dict[str, dict[str, Any]],
    ) -> list[EntityRelationshipResponse]:
        rows = await self._request(
            "GET",
            "/rest/v1/entity_relationships",
            user,
            access_token,
            params={
                "select": RELATIONSHIP_COLUMNS,
                "user_id": f"eq.{user.id}",
                "or": f"(source_entity_id.eq.{entity_id},target_entity_id.eq.{entity_id})",
                "limit": "50",
            },
        )
        if not isinstance(rows, list):
            return []
        items: list[EntityRelationshipResponse] = []
        for row in rows:
            src_name = entities_map.get(str(row.get("source_entity_id")), {}).get("canonical_name")
            tgt_name = entities_map.get(str(row.get("target_entity_id")), {}).get("canonical_name")
            items.append(
                EntityRelationshipResponse(
                    **row,
                    source_entity_name=src_name,
                    target_entity_name=tgt_name,
                )
            )
        return items

    @staticmethod
    def _build_fact_summary(
        row: dict[str, Any],
        entities_map: dict[str, dict[str, Any]],
        sources_by_fact: dict[str, MemorySourceResponse],
    ) -> MemoryFactSummary:
        subj = entities_map.get(str(row.get("subject_entity_id")), {})
        obj_id = row.get("object_entity_id")
        obj_entity = entities_map.get(str(obj_id), {}) if obj_id else {}
        primary_source = sources_by_fact.get(str(row.get("id")))
        return MemoryFactSummary(
            id=row["id"],
            subject_entity_id=row["subject_entity_id"],
            subject_name=subj.get("canonical_name", "Unknown"),
            subject_type=subj.get("entity_type", "other"),
            predicate=row["predicate"],
            object_value=row["object_value"],
            object_entity_id=obj_id,
            object_entity_name=obj_entity.get("canonical_name"),
            fact_category=row["fact_category"],
            confidence=row["confidence"],
            source_type=row["source_type"],
            verification_status=row["verification_status"],
            conflict_group_id=row.get("conflict_group_id"),
            valid_from=row.get("valid_from"),
            valid_until=row.get("valid_until"),
            source_date=row.get("source_date"),
            extracted_at=row["extracted_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            source_reference=primary_source.source_reference if primary_source else None,
            page_number=primary_source.page_number if primary_source else None,
        )

    @staticmethod
    def _parse_entity(row: dict[str, Any]) -> KnowledgeEntitySummary:
        raw_aliases = row.get("aliases") if isinstance(row.get("aliases"), list) else []
        aliases = [
            EntityAlias.model_validate(item)
            for item in raw_aliases
            if isinstance(item, dict) and "value" in item and "normalized" in item
        ]
        return KnowledgeEntitySummary(
            id=row["id"],
            canonical_name=row["canonical_name"],
            entity_type=row["entity_type"],
            description=row.get("description"),
            aliases=aliases,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _append_audit_entry(
        existing_metadata: Any,
        *,
        action: str,
        details: dict[str, Any],
    ) -> dict[str, Any]:
        meta = dict(existing_metadata) if isinstance(existing_metadata, dict) else {}
        audit = list(meta.get("audit_log", [])) if isinstance(meta.get("audit_log"), list) else []
        audit.append(
            {
                "action": action,
                "at": datetime.now(timezone.utc).isoformat(),
                **details,
            }
        )
        meta["audit_log"] = audit[-50:]
        return meta

    async def _request(
        self,
        method: str,
        path: str,
        user: VerifiedUser,
        access_token: str,
        *,
        params: dict[str, str] | None = None,
        json: Any | None = None,
        prefer: str | None = None,
    ) -> Any:
        try:
            return await self._rest.request(
                method,
                path,
                user,
                access_token,
                params=params,
                json=json,
                prefer=prefer,
            )
        except SupabaseRestError as error:
            raise MemoryServiceError(str(error), error.status_code) from error
