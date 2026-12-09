import hashlib
import logging
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.schemas.document import DocumentResponse
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService
from app.modules.documents.storage_service import StorageService

logger = logging.getLogger(__name__)

DOCUMENT_COLUMNS = (
    "id,user_id,filename,mime_type,file_size,status,total_pages,total_chunks,"
    "error_message,created_at,updated_at,storage_path,file_hash"
)


class DocumentServiceError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        self.status_code = status_code
        super().__init__(message)


def safe_filename(filename: str) -> str:
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    normalized = unicodedata.normalize("NFC", basename)
    safe = re.sub(r"[^\w .()\-]", "_", normalized, flags=re.UNICODE).strip(" .")
    if safe in {"", ".", ".."}:
        raise ValueError("A valid filename is required.")
    return safe[:180]


def sha256_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class DocumentService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._rest = SupabaseRestService(settings)
        self._storage = StorageService(settings)

    async def find_duplicate(
        self,
        user: VerifiedUser,
        access_token: str,
        file_hash: str,
    ) -> DocumentResponse | None:
        records = await self._request(
            "GET",
            "/rest/v1/documents",
            user,
            access_token,
            params={
                "select": DOCUMENT_COLUMNS,
                "user_id": f"eq.{user.id}",
                "file_hash": f"eq.{file_hash}",
                "limit": "1",
            },
        )
        return self._response_from_records(records, user)

    async def create_upload(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        filename: str,
        mime_type: str,
        data: bytes,
        file_hash: str,
    ) -> DocumentResponse:
        document_id = uuid4()
        stored_filename = safe_filename(filename)
        storage_path = f"{user.id}/{document_id}/{stored_filename}"
        stored = False
        record_created = False
        try:
            await self._storage.upload(user, access_token, storage_path, data, mime_type)
            stored = True
            await self._request(
                "POST",
                "/rest/v1/documents",
                user,
                access_token,
                json={
                    "id": str(document_id),
                    "user_id": str(user.id),
                    "filename": stored_filename,
                    "storage_path": storage_path,
                    "mime_type": mime_type,
                    "file_size": len(data),
                    "file_hash": file_hash,
                    "status": "uploaded",
                    "total_chunks": 0,
                },
                prefer="return=minimal",
            )
            record_created = True
            await self._request(
                "POST",
                "/rest/v1/ingestion_jobs",
                user,
                access_token,
                json={
                    "document_id": str(document_id),
                    "user_id": str(user.id),
                    "status": "uploaded",
                },
                prefer="return=minimal",
            )
            document = await self.get_document(user, access_token, document_id)
            if document is None:
                raise DocumentServiceError("Uploaded document record could not be loaded.", 502)
            return document
        except SupabaseRestError as error:
            await self._cleanup_failed_upload(
                user, access_token, storage_path, document_id, stored, record_created
            )
            raise DocumentServiceError(str(error), error.status_code) from error
        except Exception:
            await self._cleanup_failed_upload(
                user, access_token, storage_path, document_id, stored, record_created
            )
            raise

    async def list_documents(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> list[DocumentResponse]:
        records = await self._request(
            "GET",
            "/rest/v1/documents",
            user,
            access_token,
            params={
                "select": DOCUMENT_COLUMNS,
                "user_id": f"eq.{user.id}",
                "order": "created_at.desc",
            },
        )
        if not isinstance(records, list):
            raise DocumentServiceError("Document service returned an invalid response.")
        return [self._parse_document(record, user) for record in records]

    async def get_document(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
    ) -> DocumentResponse | None:
        records = await self._request(
            "GET",
            "/rest/v1/documents",
            user,
            access_token,
            params={
                "select": DOCUMENT_COLUMNS,
                "id": f"eq.{document_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        result = self._response_from_records(records, user)
        return result

    async def set_processing(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
    ) -> None:
        await self._update_document(
            user,
            access_token,
            document_id,
            {"status": "processing", "error_message": None},
        )
        await self._update_job(
            user,
            access_token,
            document_id,
            {
                "status": "processing",
                "started_at": datetime.now(timezone.utc).isoformat(),
                "error_message": None,
            },
        )

    async def complete_document(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        *,
        total_pages: int | None,
        total_chunks: int,
    ) -> None:
        await self._update_document(
            user,
            access_token,
            document_id,
            {
                "status": "completed",
                "total_pages": total_pages,
                "total_chunks": total_chunks,
                "error_message": None,
            },
        )
        await self._update_job(
            user,
            access_token,
            document_id,
            {
                "status": "completed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "error_message": None,
            },
        )

    async def fail_document(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        error_message: str,
    ) -> None:
        await self._update_document(
            user,
            access_token,
            document_id,
            {"status": "failed", "error_message": error_message[:500]},
        )
        await self._update_job(
            user,
            access_token,
            document_id,
            {
                "status": "failed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "error_message": error_message[:500],
            },
        )

    async def replace_chunks(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        chunks: list[dict[str, Any]],
    ) -> dict[int, str]:
        filter_params = {
            "document_id": f"eq.{document_id}",
            "user_id": f"eq.{user.id}",
        }
        await self._request(
            "DELETE",
            "/rest/v1/document_chunks",
            user,
            access_token,
            params=filter_params,
            prefer="return=minimal",
        )
        chunk_id_by_index: dict[int, str] = {}
        for offset in range(0, len(chunks), 32):
            created = await self._request(
                "POST",
                "/rest/v1/document_chunks",
                user,
                access_token,
                params={"select": "id,chunk_index"},
                json=chunks[offset : offset + 32],
                prefer="return=representation",
            )
            if isinstance(created, list):
                for row in created:
                    if (
                        isinstance(row, dict)
                        and isinstance(row.get("chunk_index"), int)
                        and isinstance(row.get("id"), str)
                    ):
                        chunk_id_by_index[row["chunk_index"]] = row["id"]
        return chunk_id_by_index

    async def replace_structured_rows(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        rows: list[dict[str, Any]],
    ) -> dict[tuple[int, int, int], str]:
        filter_params = {
            "document_id": f"eq.{document_id}",
            "user_id": f"eq.{user.id}",
        }
        try:
            await self._request(
                "DELETE",
                "/rest/v1/document_structured_rows",
                user,
                access_token,
                params=filter_params,
                prefer="return=minimal",
            )
            row_id_map: dict[tuple[int, int, int], str] = {}
            for offset in range(0, len(rows), 200):
                created = await self._request(
                    "POST",
                    "/rest/v1/document_structured_rows",
                    user,
                    access_token,
                    params={"select": "id,page_number,table_index,row_index"},
                    json=rows[offset : offset + 200],
                    prefer="return=representation",
                )
                if isinstance(created, list):
                    for item in created:
                        if (
                            isinstance(item, dict)
                            and isinstance(item.get("id"), str)
                            and isinstance(item.get("page_number"), int)
                            and isinstance(item.get("table_index"), int)
                            and isinstance(item.get("row_index"), int)
                        ):
                            row_id_map[
                                (item["page_number"], item["table_index"], item["row_index"])
                            ] = item["id"]
            return row_id_map
        except DocumentServiceError as error:
            if error.status_code in {404, 400}:
                logger.info(
                    "document_structured_rows table is unavailable; skipping structured row persistence for %s.",
                    document_id,
                )
                return {}
            raise

    async def replace_identifiers(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        identifiers: list[dict[str, Any]],
    ) -> None:
        filter_params = {
            "document_id": f"eq.{document_id}",
            "user_id": f"eq.{user.id}",
        }
        try:
            await self._request(
                "DELETE",
                "/rest/v1/document_identifiers",
                user,
                access_token,
                params=filter_params,
                prefer="return=minimal",
            )
            for offset in range(0, len(identifiers), 200):
                await self._request(
                    "POST",
                    "/rest/v1/document_identifiers",
                    user,
                    access_token,
                    json=identifiers[offset : offset + 200],
                    prefer="return=minimal",
                )
        except DocumentServiceError as error:
            if error.status_code == 400 and identifiers:
                stripped = [
                    {
                        key: value
                        for key, value in item.items()
                        if key
                        not in {
                            "section_heading",
                            "hall_number",
                            "normalized_hall_number",
                            "structured_row_id",
                        }
                    }
                    for item in identifiers
                ]
                try:
                    for offset in range(0, len(stripped), 64):
                        await self._request(
                            "POST",
                            "/rest/v1/document_identifiers",
                            user,
                            access_token,
                            json=stripped[offset : offset + 64],
                            prefer="return=minimal",
                        )
                    logger.info(
                        "Persisted identifiers without migration 202612080003 hall columns for %s.",
                        document_id,
                    )
                    return
                except DocumentServiceError as retry_error:
                    if retry_error.status_code == 404:
                        return
                    raise
            if error.status_code == 404:
                logger.warning(
                    "document_identifiers table is unavailable; identifier indexing skipped until migration 202612080002 is applied."
                )
                return
            raise

    async def update_document_metadata(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        *,
        detected_languages: list[str],
        extraction_warnings: list[str],
    ) -> None:
        try:
            await self._update_document(
                user,
                access_token,
                document_id,
                {
                    "detected_languages": detected_languages,
                    "extraction_warnings": extraction_warnings,
                },
            )
        except DocumentServiceError as error:
            if error.status_code in {404, 502}:
                logger.warning(
                    "Document metadata columns unavailable; skipping metadata update until migration 202612080002 is applied."
                )
                return
            raise

    async def delete_document(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
    ) -> bool:
        record = await self._get_raw_document(user, access_token, document_id)
        if record is None:
            return False
        storage_path = record.get("storage_path")
        if not isinstance(storage_path, str) or not storage_path.startswith(f"{user.id}/"):
            raise DocumentServiceError("Document ownership validation failed.", 502)
        await self._storage.delete(user, access_token, storage_path)
        await self._request(
            "DELETE",
            "/rest/v1/documents",
            user,
            access_token,
            params={"id": f"eq.{document_id}", "user_id": f"eq.{user.id}"},
            prefer="return=minimal",
        )
        return True

    async def _get_raw_document(
        self, user: VerifiedUser, access_token: str, document_id: UUID
    ) -> dict[str, Any] | None:
        records = await self._request(
            "GET",
            "/rest/v1/documents",
            user,
            access_token,
            params={
                "select": "id,user_id,storage_path",
                "id": f"eq.{document_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        if not isinstance(records, list) or not records:
            return None
        record = records[0]
        if not isinstance(record, dict) or record.get("user_id") != str(user.id):
            raise DocumentServiceError("Document ownership validation failed.", 502)
        return record

    async def _update_document(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        payload: dict[str, Any],
    ) -> None:
        await self._request(
            "PATCH",
            "/rest/v1/documents",
            user,
            access_token,
            params={"id": f"eq.{document_id}", "user_id": f"eq.{user.id}"},
            json=payload,
            prefer="return=minimal",
        )

    async def _update_job(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
        payload: dict[str, Any],
    ) -> None:
        await self._request(
            "PATCH",
            "/rest/v1/ingestion_jobs",
            user,
            access_token,
            params={"document_id": f"eq.{document_id}", "user_id": f"eq.{user.id}"},
            json=payload,
            prefer="return=minimal",
        )

    async def _cleanup_failed_upload(
        self,
        user: VerifiedUser,
        access_token: str,
        storage_path: str,
        document_id: UUID,
        stored: bool,
        record_created: bool,
    ) -> None:
        if record_created:
            try:
                await self._request(
                    "DELETE",
                    "/rest/v1/documents",
                    user,
                    access_token,
                    params={"id": f"eq.{document_id}", "user_id": f"eq.{user.id}"},
                    prefer="return=minimal",
                )
            except Exception:
                logger.exception("Could not remove incomplete document record %s", document_id)
        if stored:
            try:
                await self._storage.delete(user, access_token, storage_path)
            except Exception:
                logger.exception("Could not remove incomplete document object %s", document_id)

    async def _request(
        self,
        method: str,
        path: str,
        user: VerifiedUser,
        access_token: str,
        *,
        params: dict[str, str] | None = None,
        json: Any | None = None,
        prefer: str | None = None,
    ) -> Any:
        try:
            return await self._rest.request(
                method,
                path,
                user,
                access_token,
                params=params,
                json=json,
                prefer=prefer,
            )
        except SupabaseRestError as error:
            raise DocumentServiceError(str(error), error.status_code) from error

    @classmethod
    def _response_from_records(
        cls, records: Any, user: VerifiedUser
    ) -> DocumentResponse | None:
        if not isinstance(records, list) or not records:
            return None
        return cls._parse_document(records[0], user)

    @staticmethod
    def _parse_document(record: Any, user: VerifiedUser) -> DocumentResponse:
        if not isinstance(record, dict) or record.get("user_id") != str(user.id):
            raise DocumentServiceError("Document ownership validation failed.", 502)
        try:
            return DocumentResponse.model_validate(record)
        except ValueError as error:
            raise DocumentServiceError("Document service returned invalid document data.", 502) from error

