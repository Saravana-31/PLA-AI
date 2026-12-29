import logging
import re
from typing import Any
from uuid import UUID

from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.context_assembly import ContextAssemblyService, ContextSource
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.generation.answer_service import (
    AnswerGenerationError,
    AnswerGenerationService,
    GeneratedAnswer,
)
from app.rag.generation.providers import ChatCompletionProvider
from app.rag.retrieval.hall_retrieval import HallRetrievalResult
from app.rag.retrieval.metadata_retrieval import MetadataRetrievalResult
from app.rag.retrieval.query_reformulation import QueryReformulationService
from app.rag.retrieval.query_understanding import QueryAnalysis, QueryUnderstandingService
from app.rag.retrieval.retrieval_service import (
    RetrievedChunk,
    RetrievalError,
    RetrievalService,
)
from app.schemas.conversation import (
    ChatMessageResponse,
    ConversationDetailResponse,
    ConversationSummary,
    RetrievalMetadata,
    RetrievalFilters,
    SourceReference,
)
from app.services.supabase_rest import (
    SupabaseRestError,
    SupabaseRestService,
    SupabaseServiceRoleClient,
)

CONVERSATION_COLUMNS = "id,user_id,title,created_at,updated_at"
MESSAGE_COLUMNS = "id,conversation_id,user_id,role,content,request_id,metadata,created_at"
logger = logging.getLogger(__name__)

LANGUAGE_COMMANDS = {
    "tamil": "Tamil",
    "தமிழ்": "Tamil",
    "kannada": "Kannada",
    "ಕನ್ನಡ": "Kannada",
}


class ConversationServiceError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        self.status_code = status_code
        super().__init__(message)


class ConversationService:
    def __init__(
        self,
        settings: Settings,
        model_manager: EmbeddingModelManager,
        provider: ChatCompletionProvider,
        rest: SupabaseRestService | None = None,
        service_role_client: SupabaseServiceRoleClient | None = None,
        memory_service: Any | None = None,
        finance_service: Any | None = None,
    ) -> None:
        self._settings = settings
        self._model_manager = model_manager
        self._rest = rest or SupabaseRestService(settings)
        self._service_role_client = service_role_client or SupabaseServiceRoleClient(settings)
        self._memory = memory_service
        self._finance = finance_service
        self._retrieval = RetrievalService(settings, model_manager, self._rest)
        self._context = ContextAssemblyService(
            settings.rag_max_context_tokens,
            settings.rag_max_context_chunks,
            settings.rag_max_chunks_per_document,
            settings.rag_near_duplicate_threshold,
        )
        self._answers = AnswerGenerationService(provider)
        self._query_reformulation = QueryReformulationService(provider)
        self._query_understanding = QueryUnderstandingService()

    async def create_conversation(
        self,
        user: VerifiedUser,
        access_token: str,
        title: str | None = None,
        conversation_id: UUID | None = None,
    ) -> ConversationSummary:
        clean_title = (title or "").strip()[:120] or "New conversation"
        request_body: dict[str, Any] = {"user_id": user.id, "title": clean_title}
        prefer = "return=representation"
        if conversation_id is not None:
            request_body["id"] = str(conversation_id)
            prefer = "resolution=ignore-duplicates,return=representation"
        records = await self._request(
            "POST",
            "/rest/v1/conversations",
            user,
            access_token,
            json=request_body,
            prefer=prefer,
        )
        if conversation_id is not None and isinstance(records, list) and not records:
            existing = await self.get_conversation(user, access_token, conversation_id)
            if existing is not None:
                return ConversationSummary(**existing.model_dump())
            raise ConversationServiceError("Conversation request identifier is already in use.", 409)
        return self._one_conversation(records, user)

    async def list_conversations(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> list[ConversationSummary]:
        records = await self._request(
            "GET",
            "/rest/v1/conversations",
            user,
            access_token,
            params={
                "select": CONVERSATION_COLUMNS,
                "user_id": f"eq.{user.id}",
                "order": "updated_at.desc",
                "limit": "100",
            },
        )
        if not isinstance(records, list):
            raise ConversationServiceError("Conversation service returned an invalid response.")
        return [self._parse_conversation(record, user) for record in records]

    async def get_conversation(
        self,
        user: VerifiedUser,
        access_token: str,
        conversation_id: UUID,
    ) -> ConversationDetailResponse | None:
        records = await self._request(
            "GET",
            "/rest/v1/conversations",
            user,
            access_token,
            params={
                "select": CONVERSATION_COLUMNS,
                "id": f"eq.{conversation_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        if not isinstance(records, list) or not records:
            return None
        conversation = self._parse_conversation(records[0], user)
        messages = await self._request(
            "GET",
            "/rest/v1/messages",
            user,
            access_token,
            params={
                "select": MESSAGE_COLUMNS,
                "conversation_id": f"eq.{conversation_id}",
                "user_id": f"eq.{user.id}",
                "order": "created_at.desc,id.desc",
                "limit": "200",
            },
        )
        if not isinstance(messages, list):
            raise ConversationServiceError("Conversation history returned an invalid response.")
        parsed_pairs = [
            (
                str(record.get("request_id") or record.get("id") or idx),
                self._parse_message(record, user, conversation_id),
            )
            for idx, record in enumerate(messages)
        ]
        parsed_pairs.reverse()
        exchange_order: dict[str, int] = {}
        for idx, (req_id, _message) in enumerate(parsed_pairs):
            exchange_order.setdefault(req_id, idx)
        parsed_pairs.sort(
            key=lambda pair: (
                pair[1].created_at,
                exchange_order[pair[0]],
                0 if pair[1].role == "user" else 1,
            )
        )
        parsed_messages = [pair[1] for pair in parsed_pairs]
        return ConversationDetailResponse(
            **conversation.model_dump(),
            messages=parsed_messages,
        )

    async def send_message(
        self,
        user: VerifiedUser,
        access_token: str,
        conversation_id: UUID,
        request_id: UUID,
        content: str,
        filters: RetrievalFilters | None = None,
    ) -> tuple[ChatMessageResponse, ChatMessageResponse, list[SourceReference], RetrievalMetadata]:
        if len(content) > self._settings.max_chat_message_chars:
            raise ConversationServiceError(
                f"Messages must be {self._settings.max_chat_message_chars} characters or fewer.",
                413,
            )
        conversation = await self.get_conversation(user, access_token, conversation_id)
        if conversation is None:
            raise ConversationServiceError("Conversation was not found.", 404)
        existing_exchange = await self._find_existing_exchange(
            user,
            access_token,
            conversation_id,
            request_id,
        )
        if existing_exchange is not None:
            return existing_exchange

        history_limit = self._settings.conversation_history_messages
        history = conversation.messages[-history_limit:] if history_limit else []
        greeting = self._greeting_response(content)
        requested_language = self._requested_language(content)
        retrieval_mode_used: str | None = None
        query_intent_used: str | None = None
        ambiguity_detected = False
        direct_source_references: list[SourceReference] | None = None
        proposed_transaction = None

        if greeting is not None:
            chunks = []
            context_source_count = 0
            answer = GeneratedAnswer(
                answer=greeting,
                sufficient_evidence=False,
                source_ids=[],
            )
            cited_sources: list[ContextSource] = []
        elif requested_language is not None:
            previous_exchange = self._last_grounded_exchange(conversation.messages)
            if previous_exchange is None:
                chunks = []
                context_source_count = 0
                answer = GeneratedAnswer(
                    answer=self._no_previous_answer(requested_language),
                    sufficient_evidence=False,
                    source_ids=[],
                )
                cited_sources = []
            else:
                previous_question, previous_answer = previous_exchange
                (
                    chunks,
                    answer,
                    cited_sources,
                    context_source_count,
                    retrieval_mode_used,
                    query_intent_used,
                    ambiguity_detected,
                    direct_source_references,
                ) = await self._retrieve_and_generate(
                    user,
                    access_token,
                    retrieval_query=previous_question.content,
                    question=previous_question.content,
                    history=[
                        {"role": "user", "content": previous_question.content},
                        {"role": "assistant", "content": previous_answer.content},
                    ],
                    response_language=requested_language,
                    filters=filters,
                )
        else:
            from app.modules.finance.nl_parser import parse_transaction_intent

            available_categories: list[str] | None = None
            if self._finance is not None:
                try:
                    cat_res = await self._finance.list_categories(user, access_token)
                    available_categories = [c.name for c in cat_res.items]
                except Exception:
                    available_categories = None

            proposed_transaction = parse_transaction_intent(
                content,
                available_categories=available_categories,
            )
            if proposed_transaction is not None:
                chunks = []
                answer = GeneratedAnswer(
                    answer=(
                        f"I've drafted a {proposed_transaction.type} of "
                        f"{proposed_transaction.currency} {proposed_transaction.amount} "
                        f"for {proposed_transaction.description} ({proposed_transaction.category_name}). "
                        "Please review and confirm below to save it."
                    ),
                    sufficient_evidence=True,
                    source_ids=[],
                )
                cited_sources = []
                context_source_count = 0
                retrieval_mode_used = self._settings.effective_retrieval_mode
                query_intent_used = "finance_log_draft"
                ambiguity_detected = False
                direct_source_references = None
            else:
                bounded_history = self._bounded_history(history, 6000)
                analysis = self._query_understanding.analyze(
                    content,
                    history=bounded_history,
                    configured_mode=self._settings.effective_retrieval_mode,
                )
                retrieval_query = analysis.resolved_query
                if self._settings.query_reformulation_enabled and bounded_history:
                    reformulated = await self._query_reformulation.reformulate(
                        content,
                        bounded_history,
                    )
                    if reformulated and reformulated != content:
                        retrieval_query = reformulated
                        analysis = analysis.model_copy(update={"resolved_query": reformulated})
                (
                    chunks,
                    answer,
                    cited_sources,
                    context_source_count,
                    retrieval_mode_used,
                    query_intent_used,
                    ambiguity_detected,
                    direct_source_references,
                ) = await self._retrieve_and_generate(
                    user,
                    access_token,
                    retrieval_query=retrieval_query,
                    question=content,
                    history=bounded_history,
                    filters=filters,
                    analysis=analysis,
                )

        if direct_source_references is not None:
            source_references = direct_source_references
        else:
            source_references = [
                SourceReference.model_validate(
                    {
                        "source_id": source.source_id,
                        "document_id": source.document_id,
                        "document_title": source.document_title,
                        "page_number": source.page_number,
                        "page_numbers": source.page_numbers,
                        "chunk_id": source.chunk_id,
                        "navigation_url": self._build_navigation_url(
                            source.document_id,
                            source.page_number
                            or (source.page_numbers[0] if source.page_numbers else None),
                        ),
                    }
                )
                for source in cited_sources
            ]
        retrieval = RetrievalMetadata(
            result_count=len(chunks) if direct_source_references is None else len(direct_source_references),
            context_source_count=context_source_count,
            top_k=self._settings.retrieval_top_k,
            similarity_threshold=self._settings.retrieval_similarity_threshold,
            sufficient_evidence=answer.sufficient_evidence,
            retrieval_mode=retrieval_mode_used,
            query_intent=query_intent_used,
            ambiguity_detected=ambiguity_detected,
        )
        assistant_metadata: dict[str, Any] = {
            "sources": [source.model_dump(mode="json") for source in source_references],
            "retrieval": retrieval.model_dump(mode="json"),
        }
        if proposed_transaction is not None:
            assistant_metadata["proposed_transaction"] = proposed_transaction.model_dump(
                mode="json"
            )
        records = await self._append_exchange(
            {
                "p_conversation_id": str(conversation_id),
                "p_request_id": str(request_id),
                "p_user_id": user.id,
                "p_user_content": content,
                "p_assistant_content": answer.answer,
                "p_assistant_metadata": assistant_metadata,
                "p_conversation_title": content[:120],
            },
        )

        if not isinstance(records, list) or len(records) != 2:
            raise ConversationServiceError("Conversation exchange could not be saved.")
        messages = [self._parse_message(record, user, conversation_id) for record in records]
        user_message = next((message for message in messages if message.role == "user"), None)
        assistant_message = next((message for message in messages if message.role == "assistant"), None)
        if user_message is None or assistant_message is None:
            raise ConversationServiceError("Conversation exchange returned invalid message data.")
        persisted_retrieval = assistant_message.metadata.retrieval
        if persisted_retrieval is None:
            raise ConversationServiceError("Stored retrieval metadata is invalid.")
        return (
            user_message,
            assistant_message,
            assistant_message.metadata.sources,
            persisted_retrieval,
        )

    async def _retrieve_and_generate(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        retrieval_query: str,
        question: str,
        history: list[dict[str, str]],
        response_language: str | None = None,
        filters: RetrievalFilters | None = None,
        analysis: QueryAnalysis | None = None,
    ) -> tuple[
        list[RetrievedChunk],
        GeneratedAnswer,
        list[ContextSource],
        int,
        str | None,
        str | None,
        bool,
        list[SourceReference] | None,
    ]:
        if hasattr(self._retrieval, "orchestrate"):
            try:
                orchestrated = await self._retrieval.orchestrate(
                    user,
                    access_token,
                    retrieval_query,
                    history=history,
                    filters=filters,
                    analysis=analysis,
                )
            except RetrievalError as error:
                raise ConversationServiceError(str(error), error.status_code) from error

            evidence = orchestrated.evidence
            chunks = evidence.chunks
            retrieval_mode = evidence.diagnostics.retrieval_mode
            query_intent = orchestrated.analysis.intent

            if evidence.metadata_result is not None:
                metadata_answer, metadata_sources = self._build_metadata_response(
                    question,
                    evidence.metadata_result,
                )
                return (
                    chunks,
                    metadata_answer,
                    [],
                    len(metadata_sources),
                    retrieval_mode,
                    query_intent,
                    False,
                    metadata_sources,
                )

            if evidence.hall_result is not None:
                hall_answer, hall_sources = self._build_hall_roster_response(
                    evidence.hall_result,
                    question=question,
                )
                return (
                    chunks,
                    hall_answer,
                    [],
                    len(hall_sources),
                    retrieval_mode,
                    query_intent,
                    False,
                    hall_sources,
                )

            if evidence.ambiguity_detected:
                ambiguity_answer, conflict_sources = self._build_ambiguity_response(
                    chunks,
                    evidence.conflicting_evidence,
                )
                return (
                    chunks,
                    ambiguity_answer,
                    [],
                    len(conflict_sources),
                    retrieval_mode,
                    query_intent,
                    True,
                    conflict_sources,
                )

            identifier_payloads = [
                {
                    "identifier_type": match.identifier_type,
                    "identifier_value": match.identifier_value,
                    "section_heading": match.section_heading,
                    "hall_number": match.hall_number,
                    "document_title": match.document_title,
                    "page_number": match.page_number,
                    "context_text": match.context_text,
                }
                for match in evidence.identifier_matches
            ]
            evidence_note = (
                evidence.sufficiency_reason if not evidence.sufficient_evidence else None
            )
        else:
            try:
                if filters is None:
                    chunks = await self._retrieval.retrieve(user, access_token, retrieval_query)
                else:
                    chunks = await self._retrieval.retrieve(
                        user,
                        access_token,
                        retrieval_query,
                        filters=filters,
                    )
            except RetrievalError as error:
                raise ConversationServiceError(str(error), error.status_code) from error
            retrieval_mode = self._settings.effective_retrieval_mode
            query_intent = analysis.intent if analysis is not None else None
            identifier_payloads = None
            evidence_note = None

        model = await run_in_threadpool(self._model_manager.get_model)
        assembled = self._context.assemble(chunks, model.tokenizer)

        structured_memories: list[dict[str, Any]] | None = None
        if self._memory is not None:
            try:
                memories = await self._memory.retrieve_relevant_memories(
                    user,
                    access_token,
                    retrieval_query,
                )
                if memories:
                    structured_memories = [
                        {
                            "subject": m.subject_name,
                            "predicate": m.predicate,
                            "object": m.object_value,
                            "category": m.fact_category,
                            "verification_status": m.verification_status,
                            "valid_from": m.valid_from.isoformat() if m.valid_from else None,
                            "valid_until": m.valid_until.isoformat() if m.valid_until else None,
                            "source_reference": m.source_reference,
                            "source_excerpt": m.sources[0].source_excerpt if m.sources else None,
                        }
                        for m in memories
                    ]
            except Exception as error:
                logger.warning("Structured memory retrieval degraded: %s", type(error).__name__)

        finance_context: dict[str, Any] | None = None
        if self._finance is not None:
            from app.modules.finance.nl_parser import is_finance_query

            if is_finance_query(question) or is_finance_query(retrieval_query):
                try:
                    dashboard = await self._finance.get_dashboard(
                        user,
                        access_token,
                        recent_limit=8,
                    )
                    budgets_res = await self._finance.list_budgets(user, access_token)
                    alerts_res = await self._finance.get_budget_alerts(user, access_token)
                    finance_context = {
                        "dashboard": dashboard.model_dump(mode="json"),
                        "active_budgets": [
                            b.model_dump(mode="json")
                            for b in budgets_res.items
                            if b.is_active
                        ][:5],
                        "alerts": [a.model_dump(mode="json") for a in alerts_res.items][:10],
                    }
                except Exception as error:
                    logger.warning("Finance context retrieval degraded: %s", type(error).__name__)

        try:
            answer, cited_sources = await self._answers.generate(
                question,
                history,
                assembled.sources,
                response_language=response_language,
                resolved_query=retrieval_query,
                identifier_matches=identifier_payloads,
                evidence_note=evidence_note,
                structured_memories=structured_memories,
                finance_context=finance_context,
            )
        except AnswerGenerationError as error:
            raise ConversationServiceError(str(error), error.status_code) from error
        return (
            chunks,
            answer,
            cited_sources,
            len(assembled.sources),
            retrieval_mode,
            query_intent,
            False,
            None,
        )

    @classmethod
    def _build_navigation_url(
        cls,
        document_id: UUID | str,
        page_number: int | None = None,
    ) -> str:
        base = f"/documents?documentId={document_id}"
        if page_number is not None and page_number >= 1:
            return f"{base}&page={page_number}"
        return base

    @classmethod
    def _build_metadata_response(
        cls,
        _question: str,
        metadata: MetadataRetrievalResult,
    ) -> tuple[GeneratedAnswer, list[SourceReference]]:
        docs = metadata.items
        count = metadata.total_count
        if count == 0:
            answer_text = "No matching documents were found in your uploaded library."
            return (
                GeneratedAnswer(
                    answer=answer_text,
                    sufficient_evidence=True,
                    source_ids=[],
                ),
                [],
            )

        lines = [f"You have {count} matching document{'s' if count != 1 else ''}:"]
        sources: list[SourceReference] = []
        for idx, doc in enumerate(docs[:20], start=1):
            parts = [doc.filename, f"status: {doc.status}", f"type: {doc.mime_type}"]
            if doc.total_pages is not None:
                parts.append(f"pages: {doc.total_pages}")
            if doc.detected_languages:
                parts.append(f"languages: {', '.join(doc.detected_languages)}")
            if doc.tags:
                parts.append(f"tags: {', '.join(doc.tags)}")
            lines.append(f"- {parts[0]} ({', '.join(parts[1:])})")
            source_id = f"doc_{idx}"
            sources.append(
                SourceReference.model_validate(
                    {
                        "source_id": source_id,
                        "document_id": doc.id,
                        "document_title": doc.filename,
                        "page_number": None,
                        "page_numbers": [],
                        "chunk_id": doc.id,
                        "navigation_url": cls._build_navigation_url(doc.id),
                    }
                )
            )
        if count > 20:
            lines.append(f"Showing the first 20 of {count} documents.")
        return (
            GeneratedAnswer(
                answer="\n".join(lines),
                sufficient_evidence=True,
                source_ids=[source.source_id for source in sources],
            ),
            sources,
        )

    @classmethod
    def _build_hall_roster_response(
        cls,
        hall_result: HallRetrievalResult,
        *,
        question: str = "",
    ) -> tuple[GeneratedAnswer, list[SourceReference]]:
        if not hall_result.validation_passed:
            reason = (
                "; ".join(hall_result.validation_errors)
                if hall_result.validation_errors
                else f"Could not verify structured records for hall {hall_result.requested_hall}."
            )
            return (
                GeneratedAnswer(
                    answer=f"I could not verify a complete, unambiguous roster for Hall {hall_result.requested_hall}: {reason}",
                    sufficient_evidence=False,
                    source_ids=[],
                ),
                [],
            )

        # Group by (document_id, page_number, table_index) so multi-session halls remain distinct and exact.
        blocks: dict[tuple[UUID, int, int], list[Any]] = {}
        for row in hall_result.rows:
            blocks.setdefault((row.document_id, row.page_number, row.table_index), []).append(row)

        asks_for_date = bool(re.search(r"\bdate\b", question, re.IGNORECASE))
        lines: list[str] = []
        sources: list[SourceReference] = []
        seen_source_keys: set[tuple[UUID, int]] = set()
        for (doc_id, page_num, _table_idx), block_rows in blocks.items():
            first = block_rows[0]
            block_ids: list[str] = []
            seen_block_ids: set[str] = set()
            for r in block_rows:
                for ident in r.row_identifiers:
                    if ident not in seen_block_ids:
                        seen_block_ids.add(ident)
                        block_ids.append(ident)
            heading_meta = getattr(first, "heading_metadata", {}) or {}
            header_parts = [f"Hall No.: {first.hall_number or hall_result.requested_hall}"]
            if first.section_heading:
                header_parts.append(f"Section: {first.section_heading}")
            if heading_meta.get("date"):
                date_str = str(heading_meta["date"])
                if heading_meta.get("session"):
                    date_str = f"{date_str} (Session: {heading_meta['session']})"
                header_parts.append(f"Date: {date_str}")
            elif asks_for_date:
                header_parts.append("Date: Not specified in the hall heading")
            if heading_meta.get("subject_code"):
                header_parts.append(f"Subject Code: {heading_meta['subject_code']}")
            header_parts.append(f"Total: {len(block_ids)}")
            lines.append(" | ".join(header_parts))
            lines.append(", ".join(block_ids))

            if (doc_id, page_num) not in seen_source_keys:
                seen_source_keys.add((doc_id, page_num))
                chunk_id = first.chunk_id or doc_id
                sources.append(
                    SourceReference.model_validate(
                        {
                            "source_id": f"hall_{len(sources) + 1}",
                            "document_id": doc_id,
                            "document_title": first.document_title,
                            "page_number": page_num,
                            "page_numbers": [page_num],
                            "chunk_id": chunk_id,
                            "navigation_url": cls._build_navigation_url(doc_id, page_num),
                        }
                    )
                )

        return (
            GeneratedAnswer(
                answer="\n".join(lines),
                sufficient_evidence=True,
                source_ids=[source.source_id for source in sources],
            ),
            sources,
        )

    @classmethod
    def _build_ambiguity_response(
        cls,
        chunks: list[RetrievedChunk],
        conflicts: list[str],
    ) -> tuple[GeneratedAnswer, list[SourceReference]]:
        lines = [
            "Multiple conflicting records matched this exact identifier in your documents, so I cannot select a single value unambiguously:"
        ]
        for conflict in conflicts[:10]:
            lines.append(f"- {conflict}")

        sources: list[SourceReference] = []
        seen_chunks: set[UUID] = set()
        for idx, chunk in enumerate(chunks[:10], start=1):
            if chunk.chunk_id in seen_chunks:
                continue
            seen_chunks.add(chunk.chunk_id)
            sources.append(
                SourceReference.model_validate(
                    {
                        "source_id": f"source_{idx}",
                        "document_id": chunk.document_id,
                        "document_title": chunk.document_title,
                        "page_number": chunk.page_number,
                        "page_numbers": [chunk.page_number] if chunk.page_number else [],
                        "chunk_id": chunk.chunk_id,
                        "navigation_url": cls._build_navigation_url(
                            chunk.document_id,
                            chunk.page_number,
                        ),
                    }
                )
            )
        return (
            GeneratedAnswer(
                answer="\n".join(lines),
                sufficient_evidence=False,
                source_ids=[],
            ),
            sources,
        )

    async def delete_conversation(
        self,
        user: VerifiedUser,
        access_token: str,
        conversation_id: UUID,
    ) -> bool:
        if await self.get_conversation(user, access_token, conversation_id) is None:
            return False
        await self._request(
            "DELETE",
            "/rest/v1/conversations",
            user,
            access_token,
            params={"id": f"eq.{conversation_id}", "user_id": f"eq.{user.id}"},
            prefer="return=minimal",
        )
        return True

    async def _find_existing_exchange(
        self,
        user: VerifiedUser,
        access_token: str,
        conversation_id: UUID,
        request_id: UUID,
    ) -> tuple[ChatMessageResponse, ChatMessageResponse, list[SourceReference], RetrievalMetadata] | None:
        records = await self._request(
            "GET",
            "/rest/v1/messages",
            user,
            access_token,
            params={
                "select": MESSAGE_COLUMNS,
                "conversation_id": f"eq.{conversation_id}",
                "user_id": f"eq.{user.id}",
                "request_id": f"eq.{request_id}",
                "order": "created_at.asc",
                "limit": "2",
            },
        )
        if not isinstance(records, list):
            raise ConversationServiceError("Message request lookup returned invalid data.")
        if not records:
            return None
        if len(records) != 2:
            raise ConversationServiceError("This message request identifier is already in use.", 409)
        messages = [self._parse_message(record, user, conversation_id) for record in records]
        user_message = next((message for message in messages if message.role == "user"), None)
        assistant_message = next(
            (message for message in messages if message.role == "assistant"),
            None,
        )
        if user_message is None or assistant_message is None:
            raise ConversationServiceError("Stored message request data is invalid.")
        retrieval = assistant_message.metadata.retrieval
        if retrieval is None:
            raise ConversationServiceError("Stored retrieval metadata is invalid.")
        return (
            user_message,
            assistant_message,
            assistant_message.metadata.sources,
            retrieval,
        )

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
            logger.warning(
                "Supabase conversation request failed.",
                extra={
                    "method": method,
                    "path": path,
                    "status_code": error.status_code,
                    "upstream_status_code": error.upstream_status_code,
                    "upstream_code": error.upstream_code,
                },
            )
            message = "Conversation service is temporarily unavailable."
            if error.status_code == 403:
                message = "Conversation access was denied."
            raise ConversationServiceError(message, error.status_code) from error

    async def _append_exchange(
        self,
        payload: dict[str, Any],
    ) -> Any:
        try:
            return await self._service_role_client.append_conversation_exchange(payload)
        except SupabaseRestError as error:
            logger.warning(
                "Supabase conversation append failed.",
                extra={
                    "status_code": error.status_code,
                    "upstream_status_code": error.upstream_status_code,
                    "upstream_code": error.upstream_code,
                },
            )
            message = "Conversation persistence is temporarily unavailable."
            if error.status_code == 403:
                message = "Trusted conversation persistence was denied by Supabase."
            raise ConversationServiceError(message, error.status_code) from error

    @staticmethod
    def _normalize_command(value: str) -> str:
        return " ".join(re.sub(r"[^\w\s]", " ", value.casefold()).split())

    @classmethod
    def _greeting_response(cls, content: str) -> str | None:
        greetings = {
            "hi": "Hi! What would you like to know from your documents?",
            "hello": "Hello! What would you like to know from your documents?",
            "hey": "Hi! What would you like to know from your documents?",
            "good morning": "Good morning! What would you like to know from your documents?",
            "good afternoon": "Good afternoon! What would you like to know from your documents?",
            "good evening": "Good evening! What would you like to know from your documents?",
            "வணக்கம்": "வணக்கம்! உங்கள் ஆவணங்களைப் பற்றி என்ன தெரிந்துகொள்ள விரும்புகிறீர்கள்?",
            "ನಮಸ್ಕಾರ": "ನಮಸ್ಕಾರ! ನಿಮ್ಮ ದಾಖಲೆಗಳ ಬಗ್ಗೆ ಏನು ತಿಳಿದುಕೊಳ್ಳಲು ಬಯಸುತ್ತೀರಿ?",
        }
        return greetings.get(cls._normalize_command(content))

    @classmethod
    def _requested_language(cls, content: str) -> str | None:
        return LANGUAGE_COMMANDS.get(cls._normalize_command(content))

    @classmethod
    def _last_grounded_exchange(
        cls,
        messages: list[ChatMessageResponse],
    ) -> tuple[ChatMessageResponse, ChatMessageResponse] | None:
        for index in range(len(messages) - 1, -1, -1):
            assistant_message = messages[index]
            retrieval = assistant_message.metadata.retrieval
            if (
                assistant_message.role != "assistant"
                or retrieval is None
                or not retrieval.sufficient_evidence
                or not assistant_message.metadata.sources
            ):
                continue
            for previous in reversed(messages[:index]):
                if previous.role != "user":
                    continue
                if (
                    cls._greeting_response(previous.content) is None
                    and cls._requested_language(previous.content) is None
                ):
                    return previous, assistant_message
                break
        return None

    @staticmethod
    def _no_previous_answer(language: str) -> str:
        messages = {
            "Tamil": (
                "மறுபடியும் சொல்ல முந்தைய ஆவண அடிப்படையிலான பதில் இல்லை. "
                "முதலில் உங்கள் ஆவணங்களைப் பற்றி ஒரு கேள்வியைக் கேளுங்கள்."
            ),
            "Kannada": (
                "ಮರುಹೇಳಲು ಹಿಂದಿನ ದಾಖಲೆ ಆಧಾರಿತ ಉತ್ತರ ಇಲ್ಲ. "
                "ಮೊದಲು ನಿಮ್ಮ ದಾಖಲೆಗಳ ಬಗ್ಗೆ ಒಂದು ಪ್ರಶ್ನೆಯನ್ನು ಕೇಳಿ."
            ),
        }
        return messages[language]

    @staticmethod
    def _bounded_history(
        messages: list[ChatMessageResponse],
        maximum_characters: int,
    ) -> list[dict[str, str]]:
        bounded: list[dict[str, str]] = []
        remaining = maximum_characters
        for message in reversed(messages):
            if remaining <= 0:
                break
            content = message.content[-remaining:]
            bounded.append({"role": message.role, "content": content})
            remaining -= len(content)
        bounded.reverse()
        return bounded

    @staticmethod
    def _one_conversation(records: Any, user: VerifiedUser) -> ConversationSummary:
        if not isinstance(records, list) or len(records) != 1:
            raise ConversationServiceError("Conversation service returned invalid conversation data.")
        return ConversationService._parse_conversation(records[0], user)

    @staticmethod
    def _parse_conversation(record: Any, user: VerifiedUser) -> ConversationSummary:
        if not isinstance(record, dict) or record.get("user_id") != user.id:
            raise ConversationServiceError("Conversation ownership validation failed.")
        try:
            return ConversationSummary.model_validate(record)
        except ValueError as error:
            raise ConversationServiceError("Conversation service returned invalid data.") from error

    @staticmethod
    def _parse_message(
        record: Any,
        user: VerifiedUser,
        conversation_id: UUID,
    ) -> ChatMessageResponse:
        if (
            not isinstance(record, dict)
            or record.get("user_id") != user.id
            or record.get("conversation_id") != str(conversation_id)
        ):
            raise ConversationServiceError("Message ownership validation failed.")
        try:
            return ChatMessageResponse.model_validate(record)
        except ValueError as error:
            raise ConversationServiceError("Conversation history returned invalid data.") from error
