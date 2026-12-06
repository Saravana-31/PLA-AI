from datetime import datetime, timezone
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.schemas.document import DocumentResponse
from tests.conftest import create_token

USER_ID = "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223"
DOCUMENT_ID = UUID("85b8c2f0-98ee-4ed0-b3fa-137c297fe223")


def make_document(user_id: str = USER_ID, status: str = "uploaded") -> DocumentResponse:
    now = datetime.now(timezone.utc)
    return DocumentResponse(
        id=DOCUMENT_ID,
        filename="notes.txt",
        mime_type="text/plain",
        file_size=5,
        status=status,
        total_pages=None,
        total_chunks=0,
        error_message=None,
        created_at=now,
        updated_at=now,
    )


class FakeDocumentService:
    def __init__(self) -> None:
        self.owner_id: str | None = None
        self.deleted_id: UUID | None = None

    async def find_duplicate(self, user, _token, _hash):
        self.owner_id = user.id
        return None

    async def create_upload(self, user, _token, **kwargs):
        self.owner_id = user.id
        assert kwargs["filename"] == "notes.txt"
        assert kwargs["mime_type"] == "text/plain"
        return make_document()

    async def list_documents(self, user, _token):
        self.owner_id = user.id
        return [make_document()]

    async def get_document(self, user, _token, document_id):
        self.owner_id = user.id
        return make_document() if document_id == DOCUMENT_ID else None

    async def delete_document(self, user, _token, document_id):
        self.owner_id = user.id
        self.deleted_id = document_id
        return document_id == DOCUMENT_ID


@pytest.fixture
def authenticated_client(client: TestClient, monkeypatch):
    service = FakeDocumentService()
    client.app.state.document_service = service
    monkeypatch.setattr("app.api.v1.documents.run_ingestion", lambda *_args: None)
    token = create_token(client.private_key)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client, service


def test_document_upload_validates_format_and_uses_verified_owner(authenticated_client):
    client, service = authenticated_client
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("notes.txt", b"PLA-AI knowledge", "text/plain")},
    )

    assert response.status_code == 202
    assert response.json()["document"]["id"] == str(DOCUMENT_ID)
    assert service.owner_id == USER_ID


@pytest.mark.parametrize(
    ("filename", "content", "mime", "status"),
    [
        ("bad.docx", b"text", "application/octet-stream", 415),
        ("fake.pdf", b"not a pdf", "application/pdf", 400),
        ("empty.txt", b" \n", "text/plain", 400),
        ("bad.txt", b"\xff", "text/plain", 400),
    ],
)
def test_upload_rejects_invalid_files(authenticated_client, filename, content, mime, status):
    client, _service = authenticated_client
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": (filename, content, mime)},
    )

    assert response.status_code == status


def test_document_routes_require_authentication(client):
    assert client.get("/api/v1/documents").status_code == 401


def test_document_listing_and_delete_are_bound_to_verified_user(authenticated_client):
    client, service = authenticated_client

    listing = client.get("/api/v1/documents")
    deleted = client.delete(f"/api/v1/documents/{DOCUMENT_ID}")

    assert listing.status_code == 200
    assert listing.json()["items"][0]["id"] == str(DOCUMENT_ID)
    assert deleted.status_code == 204
    assert service.owner_id == USER_ID
    assert service.deleted_id == DOCUMENT_ID


def test_document_details_do_not_disclose_other_document_ids(authenticated_client):
    client, _service = authenticated_client
    response = client.get("/api/v1/documents/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")

    assert response.status_code == 404


def test_upload_size_limit_is_enforced(authenticated_client):
    client, _service = authenticated_client
    client.app.state.settings.max_upload_size_bytes = 4
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("notes.txt", b"more than four bytes", "text/plain")},
    )

    assert response.status_code == 413
