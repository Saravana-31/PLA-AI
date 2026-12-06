from datetime import datetime, timezone

import pytest

from app.core.security import VerifiedUser
from app.modules.documents.document_service import (
    DocumentService,
    DocumentServiceError,
    safe_filename,
    sha256_hash,
)

USER_ID = "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223"
OTHER_USER_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


def document_row(user_id: str = USER_ID) -> dict[str, object]:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": "85b8c2f0-98ee-4ed0-b3fa-137c297fe223",
        "user_id": user_id,
        "filename": "notes.txt",
        "mime_type": "text/plain",
        "file_size": 5,
        "status": "uploaded",
        "total_pages": None,
        "total_chunks": 0,
        "error_message": None,
        "created_at": now,
        "updated_at": now,
        "storage_path": f"{user_id}/85b8c2f0-98ee-4ed0-b3fa-137c297fe223/notes.txt",
        "file_hash": "0" * 64,
    }


def test_safe_filename_removes_paths_and_control_characters():
    assert safe_filename("../../தமிழ்\\notes.txt") == "notes.txt"
    assert safe_filename("report?.txt") == "report_.txt"


def test_sha256_is_stable_and_content_based():
    assert sha256_hash(b"PLA-AI") == sha256_hash(b"PLA-AI")
    assert sha256_hash(b"PLA-AI") != sha256_hash(b"pla-ai")


def test_document_parser_rejects_another_users_record():
    with pytest.raises(DocumentServiceError, match="ownership validation failed"):
        DocumentService._parse_document(document_row(OTHER_USER_ID), VerifiedUser(id=USER_ID))


def test_document_parser_returns_owned_record():
    document = DocumentService._parse_document(document_row(), VerifiedUser(id=USER_ID))

    assert document.filename == "notes.txt"
    assert document.status == "uploaded"
