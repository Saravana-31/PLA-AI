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
from app.rag.retrieval.query_reformulation import QueryReformulationService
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
    ) -> None:
        self._settings = settings
        self._model_manager = model_manager
        self._rest = rest or SupabaseRestService(settings)
        self._service_role_client = service_role_client or SupabaseServiceRoleClient(settings)
        self._retrieval = RetrievalService(settings, model_manager, self._rest)
        self._context = ContextAssemblyService(
            settings.rag_max_context_tokens,
            settings.rag_max_context_chunks,
            settings.rag_max_chunks_per_document,
            settings.rag_near_duplicate_threshold,
        )
        self._answers = AnswerGenerationService(provider)
        self._query_reformulation = QueryReformulationService(provider)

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
                "order": "created_at.desc",
                "limit": "200",
            },
        )
        if not isinstance(messages, list):
            raise ConversationServiceError("Conversation history returned an invalid response.")
        parsed_messages = [
            self._parse_message(record, user, conversation_id) for record in messages
        ]
        parsed_messages.reverse()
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
            bounded_history = self._bounded_history(history, 6000)
            retrieval_query = content
            if self._settings.query_reformulation_enabled:
                retrieval_query = await self._query_reformulation.reformulate(
                    content,
                    bounded_history,
                )
            (
                chunks,
                answer,
                cited_sources,
                context_source_count,
            ) = await self._retrieve_and_generate(
                user,
                access_token,
                retrieval_query=retrieval_query,
                question=content,
                history=bounded_history,
                filters=filters,
            )

        source_references = [
            SourceReference.model_validate(
                {
                    "source_id": source.source_id,
                    "document_id": source.document_id,
                    "document_title": source.document_title,
                    "page_number": source.page_number,
                    "page_numbers": source.page_numbers,
                    "chunk_id": source.chunk_id,
                }
            )
            for source in cited_sources
        ]
        retrieval = RetrievalMetadata(
            result_count=len(chunks),
            context_source_count=context_source_count,
            top_k=self._settings.retrieval_top_k,
            similarity_threshold=self._settings.retrieval_similarity_threshold,
            sufficient_evidence=answer.sufficient_evidence,
        )
        assistant_metadata = {
            "sources": [source.model_dump(mode="json") for source in source_references],
            "retrieval": retrieval.model_dump(mode="json"),
        }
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
    ) -> tuple[list[RetrievedChunk], GeneratedAnswer, list[ContextSource], int]:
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

        model = await run_in_threadpool(self._model_manager.get_model)
        assembled = self._context.assemble(chunks, model.tokenizer)
        try:
            answer, cited_sources = await self._answers.generate(
                question,
                history,
                assembled.sources,
                response_language=response_language,
            )
        except AnswerGenerationError as error:
            raise ConversationServiceError(str(error), error.status_code) from error
        return chunks, answer, cited_sources, len(assembled.sources)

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
