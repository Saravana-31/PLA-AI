from datetime import datetime, timezone
from uuid import UUID

import pytest

from app.schemas.conversation import (
    ChatMessageResponse,
    ConversationDetailResponse,
    ConversationSummary,
    MessageMetadata,
    RetrievalMetadata,
    RetrievalFilters,
    SourceReference,
)
from tests.conftest import create_token

USER_ID = "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223"
OTHER_USER_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CONVERSATION_ID = UUID("85b8c2f0-98ee-4ed0-b3fa-137c297fe223")
MESSAGE_ID = UUID("95b8c2f0-98ee-4ed0-b3fa-137c297fe223")
SOURCE_ID = UUID("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223")
CHUNK_ID = UUID("b5b8c2f0-98ee-4ed0-b3fa-137c297fe223")
REQUEST_ID = UUID("c5b8c2f0-98ee-4ed0-b3fa-137c297fe223")


def conversation() -> ConversationSummary:
    now = datetime.now(timezone.utc)
    return ConversationSummary(
        id=CONVERSATION_ID,
        title="New conversation",
        created_at=now,
        updated_at=now,
    )


def chat_message(
    role: str,
    content: str,
    *,
    message_id: UUID = MESSAGE_ID,
    metadata: MessageMetadata | None = None,
) -> ChatMessageResponse:
    return ChatMessageResponse(
        id=message_id,
        role=role,
        content=content,
        metadata=metadata or MessageMetadata(),
        created_at=datetime.now(timezone.utc),
    )


class FakeConversationService:
    def __init__(self) -> None:
        self.user_id: str | None = None
        self.access_token: str | None = None
        self.deleted_id: UUID | None = None
        self.filters: RetrievalFilters | None = None

    def _record(self, user, access_token):
        self.user_id = user.id
        self.access_token = access_token

    async def create_conversation(self, user, access_token, title=None, conversation_id=None):
        self._record(user, access_token)
        return conversation()

    async def list_conversations(self, user, access_token):
        self._record(user, access_token)
        return [conversation()]

    async def get_conversation(self, user, access_token, conversation_id):
        self._record(user, access_token)
        if conversation_id != CONVERSATION_ID:
            return None
        return ConversationDetailResponse(**conversation().model_dump(), messages=[])

    async def send_message(
        self,
        user,
        access_token,
        conversation_id,
        request_id,
        content,
        filters=None,
    ):
        self._record(user, access_token)
        self.filters = filters
        user_message = chat_message("user", content)
        source = SourceReference(
            source_id="source_1",
            document_id=SOURCE_ID,
            document_title="Interview notes.pdf",
            page_number=2,
            page_numbers=[2, 3],
            chunk_id=CHUNK_ID,
        )
        metadata = MessageMetadata(
            sources=[source],
            retrieval=RetrievalMetadata(
                result_count=1,
                context_source_count=1,
                top_k=5,
                similarity_threshold=0.79,
                sufficient_evidence=True,
            ),
        )
        assistant = chat_message("assistant", "Grounded answer", metadata=metadata)
        return (
            user_message,
            assistant,
            [source],
            metadata.retrieval,
        )

    async def delete_conversation(self, user, access_token, conversation_id):
        self._record(user, access_token)
        self.deleted_id = conversation_id
        return conversation_id == CONVERSATION_ID


@pytest.fixture
def authenticated_conversations(client):
    service = FakeConversationService()
    client.app.state.conversation_service = service
    token = create_token(client.private_key)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client, service


def test_conversation_routes_require_authentication(client):
    responses = [
        client.post("/api/v1/conversations", json={}),
        client.get("/api/v1/conversations"),
        client.get(f"/api/v1/conversations/{CONVERSATION_ID}"),
        client.post(
            f"/api/v1/conversations/{CONVERSATION_ID}/messages",
            json={"request_id": str(REQUEST_ID), "content": "question"},
        ),
        client.delete(f"/api/v1/conversations/{CONVERSATION_ID}"),
    ]

    assert [response.status_code for response in responses] == [401] * 5


def test_conversation_crud_uses_verified_identity_and_returns_sources(authenticated_conversations):
    client, service = authenticated_conversations

    created = client.post("/api/v1/conversations", json={})
    listed = client.get("/api/v1/conversations")
    history = client.get(f"/api/v1/conversations/{CONVERSATION_ID}")
    sent = client.post(
        f"/api/v1/conversations/{CONVERSATION_ID}/messages",
        json={"request_id": str(REQUEST_ID), "content": "Summarize my notes"},
    )
    deleted = client.delete(f"/api/v1/conversations/{CONVERSATION_ID}")

    assert created.status_code == 201
    assert listed.status_code == 200 and len(listed.json()["items"]) == 1
    assert history.status_code == 200 and history.json()["messages"] == []
    assert sent.status_code == 200
    assert sent.json()["user_message"]["role"] == "user"
    assert sent.json()["message"]["role"] == "assistant"
    assert sent.json()["sources"][0]["page_numbers"] == [2, 3]
    assert sent.json()["retrieval"]["sufficient_evidence"] is True
    assert deleted.status_code == 204
    assert service.user_id == USER_ID
    assert service.access_token
    assert service.deleted_id == CONVERSATION_ID


@pytest.mark.parametrize(
    "payload",
    [
        {"request_id": str(REQUEST_ID), "content": "Question", "role": "assistant"},
        {"request_id": str(REQUEST_ID), "content": "Question", "user_id": OTHER_USER_ID},
        {"request_id": str(REQUEST_ID), "content": "Question", "p_user_id": OTHER_USER_ID},
        {"request_id": str(REQUEST_ID), "content": "  "},
    ],
)
def test_message_body_rejects_role_owner_and_blank_content(authenticated_conversations, payload):
    client, _service = authenticated_conversations

    response = client.post(
        f"/api/v1/conversations/{CONVERSATION_ID}/messages",
        json=payload,
    )

    assert response.status_code == 422


def test_message_filters_are_optional_validated_and_forwarded(authenticated_conversations):
    client, service = authenticated_conversations

    response = client.post(
        f"/api/v1/conversations/{CONVERSATION_ID}/messages",
        json={
            "request_id": str(REQUEST_ID),
            "content": "Search the PDF",
            "filters": {
                "document_ids": [str(SOURCE_ID)],
                "mime_type": "application/pdf",
                "created_after": "2026-01-01T00:00:00+00:00",
            },
        },
    )

    assert response.status_code == 200
    assert service.filters is not None
    assert service.filters.document_ids == [SOURCE_ID]
    assert service.filters.mime_type == "application/pdf"


@pytest.mark.parametrize(
    "filters",
    [
        {"user_id": OTHER_USER_ID},
        {"created_after": "2026-01-01T00:00:00"},
        {
            "created_after": "2026-02-01T00:00:00+00:00",
            "created_before": "2026-01-01T00:00:00+00:00",
        },
    ],
)
def test_message_filters_reject_owner_overrides_and_invalid_dates(
    authenticated_conversations,
    filters,
):
    client, _service = authenticated_conversations

    response = client.post(
        f"/api/v1/conversations/{CONVERSATION_ID}/messages",
        json={
            "request_id": str(REQUEST_ID),
            "content": "Search the PDF",
            "filters": filters,
        },
    )

    assert response.status_code == 422


def test_conversation_create_rejects_client_supplied_owner(authenticated_conversations):
    client, _service = authenticated_conversations

    response = client.post(
        "/api/v1/conversations",
        json={"title": "Mine", "user_id": OTHER_USER_ID},
    )

    assert response.status_code == 422


def test_conversation_not_found_returns_404(authenticated_conversations):
    client, _service = authenticated_conversations

    response = client.get("/api/v1/conversations/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")

    assert response.status_code == 404
