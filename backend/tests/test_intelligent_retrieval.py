import asyncio
from pathlib import Path
from uuid import UUID

import pytest

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.retrieval.diagnostics import RetrievalFailureCategory
from app.rag.retrieval.identifier_retrieval import IdentifierRetrievalService
from app.rag.retrieval.keyword_retrieval import KeywordRetrievalError, KeywordRetrievalService
from app.rag.retrieval.metadata_retrieval import MetadataRetrievalService
from app.rag.retrieval.query_understanding import (
    ExtractedQueryIdentifier,
    MetadataQuerySpec,
)
from app.rag.retrieval.retrieval_service import RetrievalService
from app.services.supabase_rest import SupabaseRestError

USER = VerifiedUser(id="11111111-1111-4111-8111-111111111111", email="u1@example.com")
OTHER_USER = VerifiedUser(id="22222222-2222-4222-8222-222222222222", email="u2@example.com")


class StubRest:
    def __init__(self, responder) -> None:
        self.responder = responder
        self.calls: list[dict[str, object]] = []

    async def request(self, method, path, user, access_token, **kwargs):
        self.calls.append(
            {"method": method, "path": path, "user": user, "token": access_token, **kwargs}
        )
        return self.responder(method, path, user, access_token, kwargs)


class DummyModelManager:
    def get_model(self):
        class _Model:
            def encode(self, texts, normalize_embeddings=True):
                return [[0.1] * 384 for _ in texts]

        return _Model()


def _settings(**overrides) -> Settings:
    base = {
        "supabase_url": "https://example.supabase.co",
        "supabase_anon_key": "anon",
        "retrieval_mode": "hybrid",
        "hybrid_retrieval_enabled": True,
        "reranking_enabled": False,
    }
    base.update(overrides)
    return Settings(**base)


def test_keyword_retrieval_distinguishes_missing_rpc_permission_denied_and_empty():
    missing_rest = StubRest(
        lambda *_a, **_k: (_ for _ in ()).throw(
            SupabaseRestError(
                "Missing RPC",
                status_code=404,
                upstream_status_code=404,
                upstream_code="PGRST202",
            )
        )
    )
    kw = KeywordRetrievalService(_settings(), missing_rest)
    with pytest.raises(KeywordRetrievalError) as exc_info:
        asyncio.run(kw.search(USER, "tok", "PostgreSQL"))
    assert exc_info.value.category == "missing_sql_function"

    denied_rest = StubRest(
        lambda *_a, **_k: (_ for _ in ()).throw(
            SupabaseRestError(
                "Denied",
                status_code=403,
                upstream_status_code=403,
                upstream_code="42501",
            )
        )
    )
    kw_denied = KeywordRetrievalService(_settings(), denied_rest)
    with pytest.raises(KeywordRetrievalError) as exc_denied:
        asyncio.run(kw_denied.search(USER, "tok", "PostgreSQL"))
    assert exc_denied.value.category == "permission_denied"

    empty_rest = StubRest(lambda *_a, **_k: [])
    kw_empty = KeywordRetrievalService(_settings(), empty_rest)
    chunks, diag = asyncio.run(kw_empty.search(USER, "tok", "PostgreSQL"))
    assert chunks == []
    assert diag.failure_category == "empty_results"


def test_exact_identifier_retrieval_enforces_user_and_detects_conflicts():
    doc_a = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    doc_b = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    chunk_a = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
    chunk_b = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"

    def responder(method, path, user, _token, kwargs):
        if path == "/rest/v1/rpc/search_document_identifiers":
            if user.id != USER.id:
                return []
            return [
                {
                    "id": "10101010-1010-4010-8010-101010101010",
                    "document_id": doc_a,
                    "document_title": "Hall_A.pdf",
                    "chunk_id": chunk_a,
                    "identifier_type": "roll_number",
                    "identifier_value": "2303737824721092",
                    "normalized_value": "2303737824721092",
                    "page_number": 1,
                    "context_text": "2303737824721092 | Arun | Hall: H-101",
                    "chunk_content": "2303737824721092 | Arun | Hall: H-101",
                    "similarity": 1.0,
                },
                {
                    "id": "20202020-2020-4020-8020-202020202020",
                    "document_id": doc_b,
                    "document_title": "Hall_B.pdf",
                    "chunk_id": chunk_b,
                    "identifier_type": "roll_number",
                    "identifier_value": "2303737824721092",
                    "normalized_value": "2303737824721092",
                    "page_number": 2,
                    "context_text": "2303737824721092 | Arun | Hall: H-202",
                    "chunk_content": "2303737824721092 | Arun | Hall: H-202",
                    "similarity": 1.0,
                },
            ]
        if path == "/rest/v1/document_chunks":
            if user.id != USER.id:
                return []
            return [
                {
                    "id": chunk_a,
                    "document_id": doc_a,
                    "content": "2303737824721092 | Arun | Hall: H-101",
                    "page_number": 1,
                    "metadata": {"page_numbers": [1]},
                    "documents": {"filename": "Hall_A.pdf"},
                },
                {
                    "id": chunk_b,
                    "document_id": doc_b,
                    "content": "2303737824721092 | Arun | Hall: H-202",
                    "page_number": 2,
                    "metadata": {"page_numbers": [2]},
                    "documents": {"filename": "Hall_B.pdf"},
                },
            ]
        if path == "/rest/v1/rpc/get_chunk_context_window":
            return []
        raise AssertionError(f"Unexpected path: {path}")

    rest = StubRest(responder)
    service = RetrievalService(_settings(), DummyModelManager(), rest)

    result = asyncio.run(
        service.orchestrate(USER, "tok", "Find the hall number for roll number 2303737824721092")
    )
    assert result.analysis.intent == "exact_identifier"
    assert result.evidence.ambiguity_detected is True
    assert result.evidence.sufficient_evidence is False
    assert len(result.evidence.identifier_matches) == 2

    other_user_result = asyncio.run(
        IdentifierRetrievalService(_settings(), rest).search(
            OTHER_USER,
            "tok",
            [
                ExtractedQueryIdentifier(
                    raw_value="2303737824721092",
                    normalized_value="2303737824721092",
                    identifier_type="roll_number",
                )
            ],
            target_attribute="hall",
        )
    )
    assert other_user_result.matches == []


def test_metadata_retrieval_returns_accurate_count_and_falls_back_when_rpc_missing():
    doc_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"

    def responder(method, path, _user, _token, _kwargs):
        if path == "/rest/v1/rpc/list_documents_metadata":
            raise SupabaseRestError(
                "Missing RPC",
                status_code=404,
                upstream_status_code=404,
                upstream_code="PGRST202",
            )
        if path == "/rest/v1/documents":
            return [
                {
                    "id": doc_id,
                    "user_id": USER.id,
                    "filename": "notes_tamil.pdf",
                    "mime_type": "application/pdf",
                    "file_size": 1024,
                    "status": "completed",
                    "total_pages": 4,
                    "total_chunks": 6,
                    "detected_languages": ["ta"],
                    "tags": ["study"],
                    "extraction_warnings": [],
                    "created_at": "2026-12-08T10:00:00Z",
                    "updated_at": "2026-12-08T10:00:00Z",
                }
            ]
        raise AssertionError(f"Unexpected path: {path}")

    rest = StubRest(responder)
    meta = MetadataRetrievalService(_settings(), rest)
    pdf_result = asyncio.run(
        meta.query(
            USER,
            "tok",
            MetadataQuerySpec(mime_type="application/pdf", action="count"),
        )
    )
    assert pdf_result.total_count == 1
    assert pdf_result.items[0].filename == "notes_tamil.pdf"
    assert pdf_result.diagnostic.outcome == "degraded"

    # Language filter must not fabricate counts from filenames when migration 0002 is absent.
    lang_fallback = asyncio.run(
        meta.query(
            USER,
            "tok",
            MetadataQuerySpec(language="ta", action="count"),
        )
    )
    assert lang_fallback.language_filter_reliable is False
    assert any("language" in note.lower() for note in lang_fallback.notes)


def test_migration_0002_enforces_rls_security_invoker_and_text_identifiers():
    sql_path = (
        Path(__file__).resolve().parents[2]
        / "infrastructure"
        / "database"
        / "migrations"
        / "202612080002_intelligent_retrieval_upgrade.sql"
    )
    sql = sql_path.read_text(encoding="utf-8")

    assert "create table if not exists public.document_identifiers" in sql
    assert "identifier_value text not null" in sql
    assert "normalized_value text not null" in sql
    assert "enable row level security" in sql
    assert "security invoker" in sql
    assert "security definer" not in sql.lower()
    assert "grant execute on function public.search_document_identifiers" in sql
    assert "grant execute on function public.list_documents_metadata" in sql
