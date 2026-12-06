import logging
from uuid import UUID

from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.modules.documents.document_service import DocumentService
from app.rag.chunking.chunker import chunk_pages
from app.rag.embeddings.embedding_service import EmbeddingService, content_token_limit
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.extraction.pdf_extractor import DocumentExtractionError, ExtractedPage, extract_pdf
from app.rag.extraction.text_extractor import extract_text
from app.rag.preprocessing.text_cleaner import clean_pages

logger = logging.getLogger(__name__)


class IngestionService:
    def __init__(
        self,
        settings: Settings,
        document_service: DocumentService,
        model_manager: EmbeddingModelManager,
    ) -> None:
        self._settings = settings
        self._documents = document_service
        self._model_manager = model_manager

    async def process_document(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        filename: str,
        mime_type: str,
        data: bytes,
    ) -> None:
        try:
            await self._documents.set_processing(user, access_token, document_id)
            pages = await run_in_threadpool(self._extract, data, mime_type)
            page_numbers = [page.page_number for page in pages if page.page_number is not None]
            total_pages = max(page_numbers, default=None)
            pages = clean_pages(pages)
            embedding_service = EmbeddingService(self._settings, self._model_manager)
            model = await run_in_threadpool(self._model_manager.get_model)
            passage_token_limit = content_token_limit(model, "passage: ")
            chunk_size_tokens = min(self._settings.chunk_size_tokens, passage_token_limit)
            if self._settings.chunk_overlap_tokens >= chunk_size_tokens:
                raise ValueError(
                    "The configured chunk overlap must be smaller than the model's "
                    "available passage token limit."
                )
            chunks = await run_in_threadpool(
                chunk_pages,
                pages,
                model.tokenizer,
                chunk_size_tokens=chunk_size_tokens,
                chunk_overlap_tokens=self._settings.chunk_overlap_tokens,
            )
            if not chunks:
                raise DocumentExtractionError("The document contains no text to index.")
            vectors = await run_in_threadpool(
                embedding_service.embed_passages,
                [chunk.content for chunk in chunks],
            )
            records = [
                {
                    "document_id": str(document_id),
                    "user_id": str(user.id),
                    "chunk_index": chunk.chunk_index,
                    "content": chunk.content,
                    "embedding": "[" + ",".join(str(value) for value in vector) + "]",
                    "page_number": chunk.page_number,
                    "token_count": chunk.token_count,
                    "metadata": {"page_numbers": chunk.page_numbers},
                }
                for chunk, vector in zip(chunks, vectors, strict=True)
            ]
            await self._documents.replace_chunks(user, access_token, document_id, records)
            await self._documents.complete_document(
                user,
                access_token,
                document_id,
                total_pages=total_pages,
                total_chunks=len(chunks),
            )
        except Exception as error:
            logger.exception("Document ingestion failed for document %s", document_id)
            safe_message = (
                str(error)
                if isinstance(error, (DocumentExtractionError, ValueError, RuntimeError))
                else "Document processing failed. Try uploading the file again."
            )
            try:
                await self._documents.replace_chunks(user, access_token, document_id, [])
            except Exception:
                logger.exception("Could not remove partial document chunks for %s", document_id)
            try:
                await self._documents.fail_document(user, access_token, document_id, safe_message)
            except Exception:
                logger.exception("Could not mark document ingestion failure for %s", document_id)

    @staticmethod
    def _extract(data: bytes, mime_type: str) -> list[ExtractedPage]:
        if mime_type == "application/pdf":
            return extract_pdf(data)
        if mime_type == "text/plain":
            return extract_text(data)
        raise DocumentExtractionError("Unsupported document format.")
