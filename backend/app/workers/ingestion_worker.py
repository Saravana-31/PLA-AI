from uuid import UUID

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.modules.documents.document_service import DocumentService
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.ingestion.ingestion_service import IngestionService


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
