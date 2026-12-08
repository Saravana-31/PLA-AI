import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.modules.conversations.conversation_service import (
    ConversationService,
    ConversationServiceError,
)

USER_ID = "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223"
OTHER_USER_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CONVERSATION_ID = UUID("85b8c2f0-98ee-4ed0-b3fa-137c297fe223")
REQUEST_ID = UUID("c5b8c2f0-98ee-4ed0-b3fa-137c297fe223")
NEW_REQUEST_ID = UUID("d5b8c2f0-98ee-4ed0-b3fa-137c297fe223")


def existing_exchange(
    user_id: str = USER_ID,
    request_id: UUID = REQUEST_ID,
    user_content: str = "Question",
    assistant_content: str = "I couldn't find enough information.",
) -> list[dict[str, object]]:
    now = datetime.now(timezone.utc).isoformat()
    metadata = {
        "sources": [],
        "retrieval": {
            "result_count": 0,
            "context_source_count": 0,
            "top_k": 5,
            "similarity_threshold": 0.79,
            "sufficient_evidence": False,
        },
    }
    return [
        {
            "id": "95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "conversation_id": str(CONVERSATION_ID),
            "user_id": user_id,
            "role": "user",
            "content": user_content,
            "request_id": str(request_id),
            "metadata": {},
            "created_at": now,
        },
        {
            "id": "a5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "conversation_id": str(CONVERSATION_ID),
            "user_id": user_id,
            "role": "assistant",
            "content": assistant_content,
            "request_id": str(request_id),
            "metadata": metadata,
            "created_at": now,
        },
    ]


class FakeRest:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.trusted_calls: list[dict[str, object]] = []

    async def request(self, method, path, user, access_token, **kwargs):
        self.calls.append(
            {"method": method, "path": path, "user": user, "token": access_token, **kwargs}
        )
        if path == "/rest/v1/conversations":
            return [
                {
                    "id": str(CONVERSATION_ID),
                    "user_id": user.id,
                    "title": "Question",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            ]
        if (
            path == "/rest/v1/messages"
            and (kwargs.get("params") or {}).get("request_id") == f"eq.{REQUEST_ID}"
        ):
            return existing_exchange(user.id)
        if path == "/rest/v1/messages":
            return []
        raise AssertionError(f"Unexpected database request: {path}")

    async def append_conversation_exchange(self, payload):
        self.trusted_calls.append(
            {
                "method": "POST",
                "path": "/rest/v1/rpc/append_conversation_exchange",
                "json": payload,
            }
        )
        now = datetime.now(timezone.utc).isoformat()
        return [
            {
                "id": "95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
                "conversation_id": payload["p_conversation_id"],
                "user_id": payload["p_user_id"],
                "role": "user",
                "content": payload["p_user_content"],
                "request_id": payload["p_request_id"],
                "metadata": {},
                "created_at": now,
            },
            {
                "id": "a5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
                "conversation_id": payload["p_conversation_id"],
                "user_id": payload["p_user_id"],
                "role": "assistant",
                "content": payload["p_assistant_content"],
                "request_id": payload["p_request_id"],
                "metadata": payload["p_assistant_metadata"],
                "created_at": now,
            },
        ]


class UnusedModelManager:
    def get_model(self):
        raise AssertionError("Idempotent retries must not load embeddings or call the provider.")


class UnusedProvider:
    async def complete(self, _system_prompt: str, _user_prompt: str) -> str:
        raise AssertionError("Idempotent retries must return the persisted exchange.")


class EmptyTokenizer:
    def __init__(self) -> None:
        self.backend_tokenizer = self

    def encode(self, text: str, *, add_special_tokens: bool = False) -> SimpleNamespace:
        return SimpleNamespace(ids=list(text), offsets=[])


class FakeModel:
    tokenizer = EmptyTokenizer()


class FakeModelManager:
    def get_model(self):
        return FakeModel()


class EmptyRetrieval:
    async def retrieve(self, _user, _access_token, _query):
        return []


def grounded_history_records() -> list[dict[str, object]]:
    now = datetime.now(timezone.utc).isoformat()
    request_ids = [
        "c5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
        "d5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
    ]
    sources = [
        {
            "source_id": "source_1",
            "document_id": "95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "document_title": "Accenture.pdf",
            "page_number": 6,
            "page_numbers": [6, 7],
            "chunk_id": "85b8c2f0-98ee-4ed0-b3fa-137c297fe223",
        }
    ]
    metadata = {
        "sources": sources,
        "retrieval": {
            "result_count": 1,
            "context_source_count": 1,
            "top_k": 5,
            "similarity_threshold": 0.79,
            "sufficient_evidence": True,
        },
    }
    messages = [
        ("user", "Accenture interview process?", {}),
        ("assistant", "The assessment includes technical questions.", metadata),
        ("user", "tamil", {}),
        ("assistant", "தேர்வில் தொழில்நுட்பக் கேள்விகள் உள்ளன.", metadata),
    ]
    return [
        {
            "id": f"{index + 1}5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "conversation_id": str(CONVERSATION_ID),
            "user_id": USER_ID,
            "role": role,
            "content": content,
            "request_id": request_ids[index // 2],
            "metadata": message_metadata,
            "created_at": now,
        }
        for index, (role, content, message_metadata) in enumerate(messages)
    ]


class GroundedHistoryRest(FakeRest):
    async def request(self, method, path, user, access_token, **kwargs):
        if path == "/rest/v1/messages" and not (kwargs.get("params") or {}).get("request_id"):
            return list(reversed(grounded_history_records()))
        return await super().request(method, path, user, access_token, **kwargs)


class FixedRetrieval:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def retrieve(self, _user, _access_token, query):
        self.queries.append(query)
        from app.rag.retrieval.retrieval_service import RetrievedChunk

        return [
            RetrievedChunk(
                chunk_id="85b8c2f0-98ee-4ed0-b3fa-137c297fe223",
                document_id="95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
                document_title="Accenture.pdf",
                content="The assessment includes technical questions.",
                similarity=0.9,
                page_number=6,
                metadata={"page_numbers": [6, 7]},
            )
        ]


class LanguageProvider:
    def __init__(self) -> None:
        self.user_prompt = ""

    async def complete(self, _system_prompt: str, user_prompt: str) -> str:
        self.user_prompt = user_prompt
        return json.dumps(
            {
                "answer": "ಮೌಲ್ಯಮಾಪನದಲ್ಲಿ ತಾಂತ್ರಿಕ ಪ್ರಶ್ನೆಗಳಿವೆ.",
                "sufficient_evidence": True,
                "source_ids": ["source_1"],
            }
        )


class QueryReformulationProvider:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.prompts.append(user_prompt)
        if "Rewrite a follow-up question" in system_prompt:
            return json.dumps(
                {
                    "needs_reformulation": True,
                    "query": "Accenture interview process dataset",
                }
            )
        return json.dumps(
            {
                "answer": "The dataset is not described in the available sources.",
                "sufficient_evidence": False,
                "source_ids": [],
            }
        )


@pytest.mark.anyio
async def test_retry_returns_persisted_exchange_without_retrieval_or_provider_call():
    rest = FakeRest()
    service = ConversationService(Settings(), UnusedModelManager(), UnusedProvider(), rest)

    user_message, assistant_message, sources, retrieval = await service.send_message(
        VerifiedUser(id=USER_ID),
        "caller-token",
        CONVERSATION_ID,
        REQUEST_ID,
        "Question",
    )

    assert user_message.role == "user"
    assert assistant_message.role == "assistant"
    assert sources == []
    assert retrieval.result_count == 0
    assert [call["path"] for call in rest.calls] == [
        "/rest/v1/conversations",
        "/rest/v1/messages",
        "/rest/v1/messages",
    ]


@pytest.mark.anyio
async def test_conversation_record_from_another_owner_is_rejected():
    class OtherOwnerRest(FakeRest):
        async def request(self, method, path, user, access_token, **kwargs):
            if path == "/rest/v1/conversations":
                return [
                    {
                        "id": str(CONVERSATION_ID),
                        "user_id": OTHER_USER_ID,
                        "title": "Not yours",
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                ]
            return await super().request(method, path, user, access_token, **kwargs)

    service = ConversationService(Settings(), UnusedModelManager(), UnusedProvider(), OtherOwnerRest())

    with pytest.raises(ConversationServiceError, match="ownership"):
        await service.get_conversation(
            VerifiedUser(id=USER_ID),
            "caller-token",
            CONVERSATION_ID,
        )


@pytest.mark.anyio
async def test_new_exchange_is_persisted_only_through_service_role_rpc():
    rest = FakeRest()
    service = ConversationService(
        Settings(),
        FakeModelManager(),
        UnusedProvider(),
        rest,
        service_role_client=rest,
    )
    service._retrieval = EmptyRetrieval()

    user_message, assistant_message, sources, retrieval = await service.send_message(
        VerifiedUser(id=USER_ID),
        "caller-token",
        CONVERSATION_ID,
        NEW_REQUEST_ID,
        "Question",
    )

    assert user_message.role == "user"
    assert assistant_message.role == "assistant"
    assert sources == []
    assert retrieval.sufficient_evidence is False
    assert len(rest.trusted_calls) == 1
    assert rest.trusted_calls[0]["path"] == "/rest/v1/rpc/append_conversation_exchange"
    assert rest.trusted_calls[0]["json"]["p_conversation_id"] == str(CONVERSATION_ID)
    assert rest.trusted_calls[0]["json"]["p_user_id"] == USER_ID
    assert all(call["path"] != "/rest/v1/rpc/append_conversation_exchange" for call in rest.calls)


@pytest.mark.anyio
async def test_concurrent_same_request_returns_the_rpc_idempotent_exchange():
    class ConcurrentIdempotentRest(FakeRest):
        def __init__(self) -> None:
            super().__init__()
            self._rpc_lock = asyncio.Lock()
            self._exchanges: dict[str, list[dict[str, object]]] = {}

        async def append_conversation_exchange(self, payload):
            request_id = payload["p_request_id"]
            async with self._rpc_lock:
                await asyncio.sleep(0)
                self.trusted_calls.append(
                    {
                        "method": "POST",
                        "path": "/rest/v1/rpc/append_conversation_exchange",
                        "json": payload,
                    }
                )
                if request_id not in self._exchanges:
                    self._exchanges[request_id] = existing_exchange(
                        user_id=payload["p_user_id"],
                        request_id=UUID(request_id),
                        user_content=payload["p_user_content"],
                        assistant_content=payload["p_assistant_content"],
                    )
                return self._exchanges[request_id]

    rest = ConcurrentIdempotentRest()
    service = ConversationService(
        Settings(),
        FakeModelManager(),
        UnusedProvider(),
        rest,
        service_role_client=rest,
    )
    service._retrieval = EmptyRetrieval()

    results = await asyncio.gather(
        *(
            service.send_message(
                VerifiedUser(id=USER_ID),
                "caller-token",
                CONVERSATION_ID,
                NEW_REQUEST_ID,
                "Question",
            )
            for _ in range(2)
        )
    )

    assert len(rest.trusted_calls) == 2
    assert results[0][0].id == results[1][0].id
    assert results[0][1].id == results[1][1].id
    assert results[0][0].content == results[1][0].content
    assert results[0][1].content == results[1][1].content
    assert all(call["json"]["p_user_id"] == USER_ID for call in rest.trusted_calls)


@pytest.mark.anyio
async def test_greeting_is_answered_without_retrieval_or_model_loading():
    rest = FakeRest()
    service = ConversationService(
        Settings(),
        UnusedModelManager(),
        UnusedProvider(),
        rest,
        service_role_client=rest,
    )

    _, assistant_message, sources, retrieval = await service.send_message(
        VerifiedUser(id=USER_ID),
        "caller-token",
        CONVERSATION_ID,
        NEW_REQUEST_ID,
        "Hi!",
    )

    assert assistant_message.content.startswith("Hi!")
    assert sources == []
    assert retrieval.result_count == 0
    assert retrieval.sufficient_evidence is False
    assert len(rest.trusted_calls) == 1


@pytest.mark.anyio
async def test_language_command_without_a_grounded_answer_does_not_search_documents():
    rest = FakeRest()
    service = ConversationService(
        Settings(),
        UnusedModelManager(),
        UnusedProvider(),
        rest,
        service_role_client=rest,
    )

    _, assistant_message, sources, retrieval = await service.send_message(
        VerifiedUser(id=USER_ID),
        "caller-token",
        CONVERSATION_ID,
        NEW_REQUEST_ID,
        "tamil",
    )

    assert "முந்தைய ஆவண அடிப்படையிலான பதில் இல்லை" in assistant_message.content
    assert sources == []
    assert retrieval.result_count == 0
    assert len(rest.trusted_calls) == 1


@pytest.mark.anyio
async def test_language_command_restates_latest_grounded_answer_in_requested_language():
    rest = GroundedHistoryRest()
    provider = LanguageProvider()
    retrieval = FixedRetrieval()
    service = ConversationService(
        Settings(),
        FakeModelManager(),
        provider,
        rest,
        service_role_client=rest,
    )
    service._retrieval = retrieval

    _, assistant_message, sources, retrieval_metadata = await service.send_message(
        VerifiedUser(id=USER_ID),
        "caller-token",
        CONVERSATION_ID,
        UUID("e5b8c2f0-98ee-4ed0-b3fa-137c297fe223"),
        "kannada",
    )

    assert retrieval.queries == ["Accenture interview process?"]
    assert json.loads(provider.user_prompt)["response_language"] == "Kannada"
    assert assistant_message.content == "ಮೌಲ್ಯಮಾಪನದಲ್ಲಿ ತಾಂತ್ರಿಕ ಪ್ರಶ್ನೆಗಳಿವೆ."
    assert len(sources) == 1
    assert retrieval_metadata.sufficient_evidence is True


@pytest.mark.anyio
async def test_followup_reformulation_uses_history_but_preserves_original_question():
    rest = GroundedHistoryRest()
    provider = QueryReformulationProvider()
    retrieval = FixedRetrieval()
    service = ConversationService(
        Settings(QUERY_REFORMULATION_ENABLED=True),
        FakeModelManager(),
        provider,
        rest,
        service_role_client=rest,
    )
    service._retrieval = retrieval

    user_message, _assistant_message, _sources, _metadata = await service.send_message(
        VerifiedUser(id=USER_ID),
        "caller-token",
        CONVERSATION_ID,
        UUID("f5b8c2f0-98ee-4ed0-b3fa-137c297fe223"),
        "What about its dataset?",
    )

    assert retrieval.queries == ["Accenture interview process dataset"]
    answer_payload = json.loads(provider.prompts[-1])
    assert answer_payload["question"] == "What about its dataset?"
    assert user_message.content == "What about its dataset?"
    assert rest.trusted_calls[-1]["json"]["p_user_content"] == "What about its dataset?"
