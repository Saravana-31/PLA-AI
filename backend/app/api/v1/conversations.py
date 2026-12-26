from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status

from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.modules.conversations.conversation_service import ConversationServiceError
from app.modules.memory.extraction_service import compute_content_hash
from app.schemas.conversation import (
    ConversationCreate,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummary,
    MessageCreate,
    SendMessageResponse,
)

router = APIRouter(tags=["conversations"])


@router.post("", response_model=ConversationSummary, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    request: Request,
    payload: ConversationCreate | None = None,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> ConversationSummary:
    try:
        return await request.app.state.conversation_service.create_conversation(
            authenticated.user,
            authenticated.access_token,
            payload.title if payload else None,
            payload.id if payload else None,
        )
    except ConversationServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> ConversationListResponse:
    try:
        items = await request.app.state.conversation_service.list_conversations(
            authenticated.user,
            authenticated.access_token,
        )
    except ConversationServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    return ConversationListResponse(items=items)


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> ConversationDetailResponse:
    try:
        conversation = await request.app.state.conversation_service.get_conversation(
            authenticated.user,
            authenticated.access_token,
            conversation_id,
        )
    except ConversationServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation was not found.")
    return conversation


@router.post(
    "/{conversation_id}/messages",
    response_model=SendMessageResponse,
)
async def send_message(
    conversation_id: UUID,
    payload: MessageCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> SendMessageResponse:
    try:
        service = request.app.state.conversation_service
        if payload.filters is None:
            result = await service.send_message(
                authenticated.user,
                authenticated.access_token,
                conversation_id,
                payload.request_id,
                payload.content,
            )
        else:
            result = await service.send_message(
                authenticated.user,
                authenticated.access_token,
                conversation_id,
                payload.request_id,
                payload.content,
                filters=payload.filters,
            )
        user_message, message, sources, retrieval = result
    except ConversationServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    settings = request.app.state.settings
    if getattr(settings, "memory_auto_extract_conversations", False):
        mem_service = getattr(request.app.state, "memory_service", None)
        extractor = getattr(request.app.state, "knowledge_extraction_service", None)
        if mem_service is not None and extractor is not None:
            async def _extract_user_message() -> None:
                job = await mem_service.create_extraction_job(
                    authenticated.user,
                    authenticated.access_token,
                    source_type="conversation",
                    source_id=user_message.id,
                    content_hash=compute_content_hash([user_message.content]),
                )
                if job.status == "pending":
                    await mem_service.run_conversation_extraction_job(
                        authenticated.user,
                        authenticated.access_token,
                        job_id=job.id,
                        conversation_id=conversation_id,
                        message_id=user_message.id,
                        message_content=user_message.content,
                        extractor=extractor,
                    )

            background_tasks.add_task(_extract_user_message)

    return SendMessageResponse(
        user_message=user_message,
        message=message,
        sources=sources,
        retrieval=retrieval,
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> Response:
    try:
        deleted = await request.app.state.conversation_service.delete_conversation(
            authenticated.user,
            authenticated.access_token,
            conversation_id,
        )
    except ConversationServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation was not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
