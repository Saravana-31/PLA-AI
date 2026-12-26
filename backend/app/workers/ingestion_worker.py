import logging
from uuid import UUID

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.modules.documents.document_service import DocumentService
from app.modules.memory.extraction_service import (
    ExtractionChunkInput,
    KnowledgeExtractionService,
    compute_content_hash,
)
from app.modules.memory.memory_service import MemoryService
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.generation.providers import create_llm_provider
from app.rag.ingestion.ingestion_service import IngestionService

logger = logging.getLogger(__name__)


async def run_ingestion(
    settings: Settings,
    documents: DocumentService,
    model_manager: EmbeddingModelManager,
    user: VerifiedUser,
    access_token: str,
    document_id: UUID,
    filename: str,
    mime_type: str,
    data: bytes,
) -> None:
    service = IngestionService(settings, documents, model_manager)
    await service.process_document(
        user,
        access_token,
        document_id,
        filename,
        mime_type,
        data,
    )

    if not settings.memory_auto_extract_documents:
        return
    configured_model = (
        settings.ollama_model if settings.llm_provider == "ollama" else settings.groq_model
    )
    if not configured_model:
        return

    try:
        doc = await documents.get_document(user, access_token, document_id)
        if doc is None or doc.status != "completed":
            return
        chunk_rows = await documents._request(
            "GET",
            "/rest/v1/document_chunks",
            user,
            access_token,
            params={
                "select": "id,chunk_index,content,page_number",
                "document_id": f"eq.{document_id}",
                "user_id": f"eq.{user.id}",
                "order": "chunk_index.asc",
            },
        )
        chunks = [
            ExtractionChunkInput(
                content=str(row.get("content") or ""),
                chunk_id=UUID(str(row["id"])) if row.get("id") else None,
                page_number=row.get("page_number"),
            )
            for row in (chunk_rows if isinstance(chunk_rows, list) else [])
            if str(row.get("content") or "").strip()
        ]
        if not chunks:
            return
        content_hash = compute_content_hash([c.content for c in chunks])
        mem_service = MemoryService(settings)
        existing = await mem_service.find_completed_job_by_hash(
            user, access_token, "document", document_id, content_hash
        )
        if existing is not None:
            return
        job = await mem_service.create_extraction_job(
            user,
            access_token,
            source_type="document",
            source_id=document_id,
            content_hash=content_hash,
        )
        if job.status == "pending":
            extractor = KnowledgeExtractionService(create_llm_provider(settings))
            await mem_service.run_document_extraction_job(
                user,
                access_token,
                job_id=job.id,
                document_id=document_id,
                document_title=filename,
                chunks=chunks,
                extractor=extractor,
            )
    except Exception as error:
        logger.warning(
            "Automatic document memory extraction skipped for %s: %s",
            document_id,
            type(error).__name__,
        )
