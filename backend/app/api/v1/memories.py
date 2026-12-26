from datetime import datetime
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)

from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.modules.memory.extraction_service import (
    ExtractionChunkInput,
    compute_content_hash,
)
from app.modules.memory.memory_service import MemoryServiceError
from app.schemas.memory import (
    ConflictResolutionRequest,
    ExtractionJobResponse,
    KnowledgeEntityDetail,
    MemoryEntityListResponse,
    MemoryFactDetail,
    MemoryListResponse,
    MemoryUpdateRequest,
    SourceType,
    TriggerConversationExtractionRequest,
    TriggerDocumentExtractionRequest,
    VerificationStatus,
)

router = APIRouter(tags=["memories"])


@router.get("", response_model=MemoryListResponse)
async def list_memories(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    category: str | None = Query(default=None, max_length=80),
    entity_type: str | None = Query(default=None, max_length=64),
    verification_status: VerificationStatus | None = Query(default=None),
    source_type: SourceType | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> MemoryListResponse:
    try:
        return await request.app.state.memory_service.list_memories(
            authenticated.user,
            authenticated.access_token,
            limit=limit,
            offset=offset,
            category=category,
            entity_type=entity_type,
            verification_status=verification_status,
            source_type=source_type,
            search=search,
            date_from=date_from,
            date_to=date_to,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.get("/entities", response_model=MemoryEntityListResponse)
async def list_entities(
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    entity_type: str | None = Query(default=None, max_length=64),
    search: str | None = Query(default=None, max_length=120),
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> MemoryEntityListResponse:
    try:
        return await request.app.state.memory_service.list_entities(
            authenticated.user,
            authenticated.access_token,
            limit=limit,
            offset=offset,
            entity_type=entity_type,
            search=search,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.get("/entities/{entity_id}", response_model=KnowledgeEntityDetail)
async def get_entity(
    entity_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> KnowledgeEntityDetail:
    try:
        entity = await request.app.state.memory_service.get_entity(
            authenticated.user,
            authenticated.access_token,
            entity_id,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if entity is None:
        raise HTTPException(status_code=404, detail="Knowledge entity was not found.")
    return entity


@router.get("/extraction-jobs/{job_id}", response_model=ExtractionJobResponse)
async def get_extraction_job(
    job_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> ExtractionJobResponse:
    try:
        job = await request.app.state.memory_service.get_extraction_job(
            authenticated.user,
            authenticated.access_token,
            job_id,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if job is None:
        raise HTTPException(status_code=404, detail="Extraction job was not found.")
    return job


@router.post("/extract/document", response_model=ExtractionJobResponse, status_code=202)
async def trigger_document_extraction(
    payload: TriggerDocumentExtractionRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> ExtractionJobResponse:
    doc_service = request.app.state.document_service
    mem_service = request.app.state.memory_service
    extractor = request.app.state.knowledge_extraction_service

    document = await doc_service.get_document(
        authenticated.user, authenticated.access_token, payload.document_id
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document was not found.")
    if document.status != "completed":
        raise HTTPException(
            status_code=409, detail="Document must finish ingestion before extracting memories."
        )

    chunk_rows = await doc_service._request(
        "GET",
        "/rest/v1/document_chunks",
        authenticated.user,
        authenticated.access_token,
        params={
            "select": "id,chunk_index,content,page_number",
            "document_id": f"eq.{payload.document_id}",
            "user_id": f"eq.{authenticated.user.id}",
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
        raise HTTPException(status_code=400, detail="Document has no indexed text chunks.")

    content_hash = compute_content_hash([c.content for c in chunks])
    if not payload.force:
        existing_job = await mem_service.find_completed_job_by_hash(
            authenticated.user,
            authenticated.access_token,
            "document",
            payload.document_id,
            content_hash,
        )
        if existing_job is not None:
            return existing_job

    job = await mem_service.create_extraction_job(
        authenticated.user,
        authenticated.access_token,
        source_type="document",
        source_id=payload.document_id,
        content_hash=content_hash,
    )
    if job.status == "pending":
        background_tasks.add_task(
            mem_service.run_document_extraction_job,
            authenticated.user,
            authenticated.access_token,
            job_id=job.id,
            document_id=payload.document_id,
            document_title=document.filename,
            chunks=chunks,
            extractor=extractor,
        )
    return job


@router.post("/extract/conversation", response_model=ExtractionJobResponse, status_code=202)
async def trigger_conversation_extraction(
    payload: TriggerConversationExtractionRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> ExtractionJobResponse:
    conv_service = request.app.state.conversation_service
    mem_service = request.app.state.memory_service
    extractor = request.app.state.knowledge_extraction_service

    conversation = await conv_service.get_conversation(
        authenticated.user, authenticated.access_token, payload.conversation_id
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation was not found.")

    user_messages = [m for m in conversation.messages if m.role == "user"]
    if payload.message_id is not None:
        target = next((m for m in user_messages if m.id == payload.message_id), None)
    else:
        target = user_messages[-1] if user_messages else None
    if target is None:
        raise HTTPException(status_code=400, detail="No user message found for extraction.")

    content_hash = compute_content_hash([target.content])
    job = await mem_service.create_extraction_job(
        authenticated.user,
        authenticated.access_token,
        source_type="conversation",
        source_id=target.id,
        content_hash=content_hash,
    )
    if job.status == "pending":
        background_tasks.add_task(
            mem_service.run_conversation_extraction_job,
            authenticated.user,
            authenticated.access_token,
            job_id=job.id,
            conversation_id=payload.conversation_id,
            message_id=target.id,
            message_content=target.content,
            extractor=extractor,
        )
    return job


@router.post("/conflicts/{conflict_group_id}/resolve", response_model=MemoryFactDetail)
async def resolve_conflict(
    conflict_group_id: UUID,
    payload: ConflictResolutionRequest,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> MemoryFactDetail:
    try:
        resolved = await request.app.state.memory_service.resolve_conflict(
            authenticated.user,
            authenticated.access_token,
            conflict_group_id,
            payload,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if resolved is None:
        raise HTTPException(status_code=404, detail="Conflict group was not found.")
    return resolved


@router.get("/{memory_id}", response_model=MemoryFactDetail)
async def get_memory(
    memory_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> MemoryFactDetail:
    try:
        memory = await request.app.state.memory_service.get_memory(
            authenticated.user,
            authenticated.access_token,
            memory_id,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory was not found.")
    return memory


@router.patch("/{memory_id}/confirm", response_model=MemoryFactDetail)
async def confirm_memory(
    memory_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> MemoryFactDetail:
    try:
        memory = await request.app.state.memory_service.confirm_memory(
            authenticated.user,
            authenticated.access_token,
            memory_id,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory was not found.")
    return memory


@router.patch("/{memory_id}/reject", response_model=MemoryFactDetail)
async def reject_memory(
    memory_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> MemoryFactDetail:
    try:
        memory = await request.app.state.memory_service.reject_memory(
            authenticated.user,
            authenticated.access_token,
            memory_id,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory was not found.")
    return memory


@router.patch("/{memory_id}/archive", response_model=MemoryFactDetail)
async def archive_memory(
    memory_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> MemoryFactDetail:
    try:
        memory = await request.app.state.memory_service.archive_memory(
            authenticated.user,
            authenticated.access_token,
            memory_id,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory was not found.")
    return memory


@router.patch("/{memory_id}", response_model=MemoryFactDetail)
async def update_memory(
    memory_id: UUID,
    payload: MemoryUpdateRequest,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> MemoryFactDetail:
    try:
        memory = await request.app.state.memory_service.update_memory(
            authenticated.user,
            authenticated.access_token,
            memory_id,
            payload,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory was not found.")
    return memory


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> Response:
    try:
        deleted = await request.app.state.memory_service.delete_memory(
            authenticated.user,
            authenticated.access_token,
            memory_id,
        )
    except MemoryServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory was not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
