import logging
from uuid import UUID

from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.modules.documents.document_service import DocumentService
from app.rag.chunking.chunker import chunk_pages
from app.rag.embeddings.embedding_service import EmbeddingService, content_token_limit
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.extraction.identifier_extractor import (
    detect_text_languages,
    extract_identifiers_from_chunk,
    extract_structured_rows_from_pages,
)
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
            raw_pages = await run_in_threadpool(self._extract, data, mime_type)
            page_numbers = [page.page_number for page in raw_pages if page.page_number is not None]
            total_pages = max(page_numbers, default=None)
            scanned_pages = [
                page.page_number
                for page in raw_pages
                if getattr(page, "is_scanned_like", False) and page.page_number is not None
            ]
            extraction_warnings: list[str] = []
            if scanned_pages:
                extraction_warnings.append(
                    f"Pages {', '.join(str(p) for p in scanned_pages[:10])} appear image-based with limited selectable text."
                )

            pages = clean_pages(raw_pages)
            detected_languages = detect_text_languages(pages)
            tables_by_page = {
                page.page_number: tuple(getattr(page, "tables", ()) or ())
                for page in pages
                if page.page_number is not None
            }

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
            chunk_id_map = await self._documents.replace_chunks(
                user, access_token, document_id, records
            )
            chunk_id_by_index = chunk_id_map if isinstance(chunk_id_map, dict) else {}

            structured_row_id_map: dict[tuple[int, int, int], str] = {}
            if hasattr(self._documents, "replace_structured_rows"):
                structured_rows = extract_structured_rows_from_pages(
                    pages,
                    user_id=str(user.id),
                    document_id=str(document_id),
                    chunks=chunks,
                    chunk_id_by_index=chunk_id_by_index,
                )
                if structured_rows:
                    structured_row_id_map = await self._documents.replace_structured_rows(
                        user,
                        access_token,
                        document_id,
                        structured_rows,
                    )

            if hasattr(self._documents, "replace_identifiers"):
                identifier_records: list[dict[str, object]] = []
                seen_ident_keys: set[tuple[str, str, int, str]] = set()
                for chunk in chunks:
                    chunk_pages_list = chunk.page_numbers or (
                        [chunk.page_number] if chunk.page_number is not None else []
                    )
                    page_tables = tuple(
                        table
                        for p in chunk_pages_list
                        for table in tables_by_page.get(p, ())
                    )
                    extracted_items = extract_identifiers_from_chunk(
                        chunk.chunk_index,
                        chunk.content,
                        chunk.page_number,
                        page_tables=page_tables,
                    )
                    chunk_id = chunk_id_by_index.get(chunk.chunk_index)
                    for item in extracted_items:
                        dedup_key = (
                            item.identifier_type,
                            item.normalized_value,
                            item.page_number or 0,
                            chunk_id or str(chunk.chunk_index),
                        )
                        if dedup_key in seen_ident_keys:
                            continue
                        seen_ident_keys.add(dedup_key)
                        structured_row_id = None
                        if (
                            item.page_number is not None
                            and item.table_index is not None
                            and item.row_index is not None
                        ):
                            structured_row_id = structured_row_id_map.get(
                                (item.page_number, item.table_index, item.row_index)
                            )
                        record_payload: dict[str, object] = {
                            "user_id": str(user.id),
                            "document_id": str(document_id),
                            "chunk_id": chunk_id,
                            "identifier_type": item.identifier_type,
                            "identifier_value": item.identifier_value,
                            "normalized_value": item.normalized_value,
                            "associated_label": item.associated_label,
                            "associated_value": item.associated_value,
                            "page_number": item.page_number,
                            "context_text": item.context_text,
                            "metadata": item.metadata,
                        }
                        if structured_row_id_map or item.hall_number or item.section_heading:
                            record_payload["section_heading"] = item.section_heading
                            record_payload["hall_number"] = item.hall_number
                            record_payload["normalized_hall_number"] = item.normalized_hall_number
                            record_payload["structured_row_id"] = structured_row_id
                        identifier_records.append(record_payload)
                await self._documents.replace_identifiers(
                    user,
                    access_token,
                    document_id,
                    identifier_records,
                )

            if hasattr(self._documents, "update_document_metadata"):
                await self._documents.update_document_metadata(
                    user,
                    access_token,
                    document_id,
                    detected_languages=detected_languages,
                    extraction_warnings=extraction_warnings,
                )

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
            if hasattr(self._documents, "replace_identifiers"):
                try:
                    await self._documents.replace_identifiers(user, access_token, document_id, [])
                except Exception:
                    logger.exception("Could not remove partial document identifiers for %s", document_id)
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
