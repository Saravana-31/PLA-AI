from pathlib import PurePosixPath
from uuid import UUID

import fitz
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response

from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.modules.documents.document_service import (
    DocumentServiceError,
    safe_filename,
    sha256_hash,
)
from app.schemas.document import DocumentListResponse, DocumentResponse, DocumentUploadResponse
from app.services.supabase_rest import SupabaseRestError
from app.workers.ingestion_worker import run_ingestion

router = APIRouter(tags=["documents"])
PDF_MIME = "application/pdf"
TEXT_MIME = "text/plain"
OCTET_STREAM = "application/octet-stream"


def validate_upload(filename: str, content_type: str | None, data: bytes) -> tuple[str, str]:
    try:
        clean_name = safe_filename(filename)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    extension = PurePosixPath(clean_name).suffix.lower()
    declared_type = (content_type or "").split(";", 1)[0].strip().lower()

    if not data:
        raise HTTPException(status_code=400, detail="The uploaded document is empty.")

    if extension == ".pdf":
        if declared_type not in {"", PDF_MIME, OCTET_STREAM}:
            raise HTTPException(status_code=415, detail="The file extension and MIME type do not match.")
        if b"%PDF-" not in data[:1024]:
            raise HTTPException(status_code=400, detail="The uploaded file is not a valid PDF.")
        try:
            with fitz.open(stream=data, filetype="pdf") as document:
                if document.needs_pass:
                    raise HTTPException(
                        status_code=400,
                        detail="Password-protected PDFs are not supported.",
                    )
                if document.page_count == 0:
                    raise HTTPException(status_code=400, detail="The PDF contains no pages.")
        except HTTPException:
            raise
        except (fitz.FileDataError, fitz.EmptyFileError, RuntimeError, ValueError) as error:
            raise HTTPException(status_code=400, detail="The uploaded PDF is malformed.") from error
        return clean_name, PDF_MIME

    if extension == ".txt":
        if declared_type not in {"", TEXT_MIME, OCTET_STREAM}:
            raise HTTPException(status_code=415, detail="The file extension and MIME type do not match.")
        try:
            decoded = data.decode("utf-8-sig", errors="strict")
        except UnicodeDecodeError as error:
            raise HTTPException(status_code=400, detail="Text files must use UTF-8 encoding.") from error
        if "\x00" in decoded:
            raise HTTPException(status_code=400, detail="The text file contains unsupported binary data.")
        if not decoded.strip():
            raise HTTPException(status_code=400, detail="The uploaded document contains no text.")
        return clean_name, TEXT_MIME

    raise HTTPException(status_code=415, detail="Only PDF and UTF-8 TXT documents are supported.")


def _raise_document_error(error: DocumentServiceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=str(error))


@router.post("/upload", response_model=DocumentUploadResponse, status_code=202)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> DocumentUploadResponse:
    settings = request.app.state.settings
    data = await file.read(settings.max_upload_size_bytes + 1)
    await file.close()
    if len(data) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.max_upload_size_bytes // (1024 * 1024)} MB upload limit.",
        )
    filename, mime_type = validate_upload(file.filename or "", file.content_type, data)
    file_hash = sha256_hash(data)
    service = request.app.state.document_service
    try:
        duplicate = await service.find_duplicate(
            authenticated.user,
            authenticated.access_token,
            file_hash,
        )
        if duplicate:
            return DocumentUploadResponse(document=duplicate, duplicate=True)

        document = await service.create_upload(
            authenticated.user,
            authenticated.access_token,
            filename=filename,
            mime_type=mime_type,
            data=data,
            file_hash=file_hash,
        )
    except DocumentServiceError as error:
        if error.status_code == 409:
            try:
                concurrent_duplicate = await service.find_duplicate(
                    authenticated.user,
                    authenticated.access_token,
                    file_hash,
                )
            except DocumentServiceError:
                concurrent_duplicate = None
            if concurrent_duplicate:
                return DocumentUploadResponse(document=concurrent_duplicate, duplicate=True)
        raise _raise_document_error(error) from error

    background_tasks.add_task(
        run_ingestion,
        settings,
        service,
        request.app.state.embedding_model_manager,
        authenticated.user,
        authenticated.access_token,
        document.id,
        document.filename,
        document.mime_type,
        data,
    )
    return DocumentUploadResponse(document=document)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> DocumentListResponse:
    try:
        items = await request.app.state.document_service.list_documents(
            authenticated.user,
            authenticated.access_token,
        )
    except DocumentServiceError as error:
        raise _raise_document_error(error) from error
    return DocumentListResponse(items=items)


@router.get("/{document_id}/status", response_model=DocumentResponse)
async def get_document_status(
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> DocumentResponse:
    return await _get_document(document_id, request, authenticated)


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> DocumentResponse:
    return await _get_document(document_id, request, authenticated)


async def _get_document(
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest,
) -> DocumentResponse:
    try:
        document = await request.app.state.document_service.get_document(
            authenticated.user,
            authenticated.access_token,
            document_id,
        )
    except DocumentServiceError as error:
        raise _raise_document_error(error) from error
    if document is None:
        raise HTTPException(status_code=404, detail="Document was not found.")
    return document


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> Response:
    try:
        deleted = await request.app.state.document_service.delete_document(
            authenticated.user,
            authenticated.access_token,
            document_id,
        )
    except DocumentServiceError as error:
        raise _raise_document_error(error) from error
    except SupabaseRestError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Document was not found.")
    return Response(status_code=204)
