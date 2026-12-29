from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.modules.productivity.productivity_service import ProductivityServiceError
from app.schemas.productivity import (
    DocumentExtractTasksRequest,
    DocumentExtractTasksResponse,
    TaskCategory,
    TaskCreate,
    TaskListResponse,
    TaskResponse,
    TaskStatus,
    TaskUpdate,
    TodayBriefingResponse,
)

router = APIRouter(tags=["productivity"])


@router.get("/briefing", response_model=TodayBriefingResponse)
async def get_today_briefing(
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> TodayBriefingResponse:
    try:
        return await request.app.state.productivity_service.get_today_briefing(
            authenticated.user,
            authenticated.access_token,
        )
    except ProductivityServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.get("/tasks", response_model=TaskListResponse)
async def list_tasks(
    request: Request,
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    category: TaskCategory | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> TaskListResponse:
    try:
        return await request.app.state.productivity_service.list_tasks(
            authenticated.user,
            authenticated.access_token,
            status=task_status,
            category=category,
            limit=limit,
            offset=offset,
        )
    except ProductivityServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> TaskResponse:
    try:
        return await request.app.state.productivity_service.create_task(
            authenticated.user,
            authenticated.access_token,
            payload,
        )
    except ProductivityServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> TaskResponse:
    try:
        updated = await request.app.state.productivity_service.update_task(
            authenticated.user,
            authenticated.access_token,
            task_id,
            payload,
        )
    except ProductivityServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if updated is None:
        raise HTTPException(status_code=404, detail="Task was not found.")
    return updated


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> Response:
    try:
        deleted = await request.app.state.productivity_service.delete_task(
            authenticated.user,
            authenticated.access_token,
            task_id,
        )
    except ProductivityServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Task was not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/extract-from-document", response_model=DocumentExtractTasksResponse)
async def extract_tasks_from_document(
    payload: DocumentExtractTasksRequest,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> DocumentExtractTasksResponse:
    try:
        return await request.app.state.productivity_service.extract_tasks_from_document(
            authenticated.user,
            authenticated.access_token,
            payload.document_id,
        )
    except ProductivityServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
