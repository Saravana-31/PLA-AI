from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.core.security import VerifiedUser
from app.main import create_app
from app.rag.generation.answer_service import AnswerGenerationService
from app.schemas.memory import (
    ExtractionJobResponse,
    MemoryDashboardSummary,
    MemoryFactDetail,
    MemoryFactSummary,
    MemoryListResponse,
    MemorySourceResponse,
)


def _make_fact_summary(fact_id=None, status="pending_review"):
    fid = fact_id or uuid4()
    eid = uuid4()
    now = datetime.now(timezone.utc)
    return MemoryFactSummary(
        id=fid,
        subject_entity_id=eid,
        subject_name="Saravana",
        subject_type="person",
        predicate="knows",
        object_value="React.js",
        fact_category="technical_skill",
        confidence=0.95,
        source_type="document",
        verification_status=status,
        extracted_at=now,
        created_at=now,
        updated_at=now,
        source_reference="resume.pdf (p. 1)",
        page_number=1,
    )


def _make_fact_detail(fact_id=None, status="pending_review"):
    summary = _make_fact_summary(fact_id=fact_id, status=status)
    now = datetime.now(timezone.utc)
    return MemoryFactDetail(
        **summary.model_dump(),
        sources=[
            MemorySourceResponse(
                id=uuid4(),
                source_type="document",
                document_id=uuid4(),
                page_number=1,
                source_excerpt="Skills: React.js, FastAPI",
                source_reference="resume.pdf (p. 1)",
                created_at=now,
            )
        ],
    )


def test_memory_endpoints_require_authentication():
    app = create_app(Settings())
    client = TestClient(app)
    assert client.get("/api/v1/memories").status_code == 401
    assert client.patch(f"/api/v1/memories/{uuid4()}/confirm").status_code == 401
    assert client.delete(f"/api/v1/memories/{uuid4()}").status_code == 401


def test_memory_lifecycle_api_endpoints():
    app = create_app(Settings())
    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    app.dependency_overrides[get_authenticated_request] = lambda: AuthenticatedRequest(
        user=user, access_token="test-token"
    )

    fact_id = uuid4()
    job_id = uuid4()
    now = datetime.now(timezone.utc)
    mock_mem = AsyncMock()
    mock_mem.list_memories.return_value = MemoryListResponse(
        items=[_make_fact_summary(fact_id=fact_id)],
        total=1,
        limit=20,
        offset=0,
        summary=MemoryDashboardSummary(
            total_facts=1,
            confirmed_facts=0,
            pending_review_facts=1,
            conflicted_facts=0,
            archived_facts=0,
            rejected_facts=0,
        ),
    )
    mock_mem.get_memory.return_value = _make_fact_detail(fact_id=fact_id)
    mock_mem.confirm_memory.return_value = _make_fact_detail(fact_id=fact_id, status="confirmed")
    mock_mem.reject_memory.return_value = _make_fact_detail(fact_id=fact_id, status="rejected")
    mock_mem.archive_memory.return_value = _make_fact_detail(fact_id=fact_id, status="archived")
    mock_mem.delete_memory.return_value = True
    mock_mem.get_extraction_job.return_value = ExtractionJobResponse(
        id=job_id,
        source_type="document",
        source_id=uuid4(),
        status="completed",
        facts_extracted=2,
        entities_extracted=2,
        created_at=now,
        updated_at=now,
        completed_at=now,
    )
    app.state.memory_service = mock_mem

    client = TestClient(app)

    list_resp = client.get("/api/v1/memories")
    assert list_resp.status_code == 200
    assert list_resp.json()["summary"]["pending_review_facts"] == 1

    detail_resp = client.get(f"/api/v1/memories/{fact_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["sources"][0]["source_excerpt"] == "Skills: React.js, FastAPI"

    confirm_resp = client.patch(f"/api/v1/memories/{fact_id}/confirm")
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["verification_status"] == "confirmed"

    reject_resp = client.patch(f"/api/v1/memories/{fact_id}/reject")
    assert reject_resp.status_code == 200
    assert reject_resp.json()["verification_status"] == "rejected"

    archive_resp = client.patch(f"/api/v1/memories/{fact_id}/archive")
    assert archive_resp.status_code == 200
    assert archive_resp.json()["verification_status"] == "archived"

    job_resp = client.get(f"/api/v1/memories/extraction-jobs/{job_id}")
    assert job_resp.status_code == 200
    assert job_resp.json()["status"] == "completed"

    del_resp = client.delete(f"/api/v1/memories/{fact_id}")
    assert del_resp.status_code == 204


@pytest.mark.anyio
async def test_answer_generation_with_structured_memories():
    provider = AsyncMock()
    provider.complete.return_value = json.dumps(
        {
            "answer": "Based on your confirmed memory, you know React.js.",
            "sufficient_evidence": True,
            "source_ids": [],
        }
    )
    service = AnswerGenerationService(provider)
    answer, cited = await service.generate(
        "What frontend framework do I know?",
        [],
        [],
        structured_memories=[
            {
                "subject": "Saravana",
                "predicate": "knows",
                "object": "React.js",
                "verification_status": "confirmed",
                "source_reference": "resume.pdf (p. 1)",
            }
        ],
    )
    assert answer.sufficient_evidence is True
    assert "React.js" in answer.answer
    assert cited == []


def test_memory_migration_has_rls_and_ownership_policies():
    migration = (
        Path(__file__).resolve().parents[2]
        / "infrastructure"
        / "database"
        / "migrations"
        / "202612260001_create_personal_memory.sql"
    ).read_text(encoding="utf-8")
    for table in (
        "public.knowledge_entities",
        "public.knowledge_facts",
        "public.entity_relationships",
        "public.memory_sources",
        "public.memory_extraction_jobs",
    ):
        assert f"alter table {table} enable row level security;" in migration
    assert "revoke all on table" in migration
    assert "auth.uid()" in migration
