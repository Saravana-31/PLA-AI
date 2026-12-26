from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.modules.finance.finance_service import FinanceServiceError
from app.schemas.finance import (
    BudgetCreate,
    BudgetListResponse,
    BudgetResponse,
    BudgetUpdate,
    CategoryCreate,
    CategoryListResponse,
    CategoryResponse,
    CategoryUpdate,
    FinanceDashboardResponse,
    GoalCreate,
    GoalListResponse,
    GoalResponse,
    GoalUpdate,
    TransactionCreate,
    TransactionListResponse,
    TransactionResponse,
    TransactionType,
    TransactionUpdate,
)

router = APIRouter(tags=["finance"])


@router.get("/dashboard", response_model=FinanceDashboardResponse)
async def get_dashboard(
    request: Request,
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    recent_limit: int = Query(default=5, ge=1, le=20),
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> FinanceDashboardResponse:
    try:
        return await request.app.state.finance_service.get_dashboard(
            authenticated.user,
            authenticated.access_token,
            date_from=date_from,
            date_to=date_to,
            recent_limit=recent_limit,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


# --- Categories ---
@router.get("/categories", response_model=CategoryListResponse)
async def list_categories(
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> CategoryListResponse:
    try:
        return await request.app.state.finance_service.list_categories(
            authenticated.user,
            authenticated.access_token,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> CategoryResponse:
    try:
        return await request.app.state.finance_service.create_category(
            authenticated.user,
            authenticated.access_token,
            payload,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: UUID,
    payload: CategoryUpdate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> CategoryResponse:
    try:
        category = await request.app.state.finance_service.update_category(
            authenticated.user,
            authenticated.access_token,
            category_id,
            payload,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if category is None:
        raise HTTPException(status_code=404, detail="Category was not found.")
    return category


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> Response:
    try:
        deleted = await request.app.state.finance_service.delete_category(
            authenticated.user,
            authenticated.access_token,
            category_id,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Category was not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Transactions ---
@router.get("/transactions", response_model=TransactionListResponse)
async def list_transactions(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    type: TransactionType | None = Query(default=None),
    category_name: str | None = Query(default=None, max_length=80),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> TransactionListResponse:
    try:
        return await request.app.state.finance_service.list_transactions(
            authenticated.user,
            authenticated.access_token,
            limit=limit,
            offset=offset,
            transaction_type=type,
            category_name=category_name,
            date_from=date_from,
            date_to=date_to,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.post("/transactions", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    payload: TransactionCreate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> TransactionResponse:
    try:
        return await request.app.state.finance_service.create_transaction(
            authenticated.user,
            authenticated.access_token,
            payload,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.get("/transactions/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> TransactionResponse:
    try:
        tx = await request.app.state.finance_service.get_transaction(
            authenticated.user,
            authenticated.access_token,
            transaction_id,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction was not found.")
    return tx


@router.patch("/transactions/{transaction_id}", response_model=TransactionResponse)
async def update_transaction(
    transaction_id: UUID,
    payload: TransactionUpdate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> TransactionResponse:
    try:
        tx = await request.app.state.finance_service.update_transaction(
            authenticated.user,
            authenticated.access_token,
            transaction_id,
            payload,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction was not found.")
    return tx


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    transaction_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> Response:
    try:
        deleted = await request.app.state.finance_service.delete_transaction(
            authenticated.user,
            authenticated.access_token,
            transaction_id,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Transaction was not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Budgets ---
@router.get("/budgets", response_model=BudgetListResponse)
async def list_budgets(
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> BudgetListResponse:
    try:
        return await request.app.state.finance_service.list_budgets(
            authenticated.user,
            authenticated.access_token,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.post("/budgets", response_model=BudgetResponse, status_code=status.HTTP_201_CREATED)
async def create_budget(
    payload: BudgetCreate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> BudgetResponse:
    try:
        return await request.app.state.finance_service.create_budget(
            authenticated.user,
            authenticated.access_token,
            payload,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.get("/budgets/{budget_id}", response_model=BudgetResponse)
async def get_budget(
    budget_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> BudgetResponse:
    try:
        budget = await request.app.state.finance_service.get_budget(
            authenticated.user,
            authenticated.access_token,
            budget_id,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if budget is None:
        raise HTTPException(status_code=404, detail="Budget was not found.")
    return budget


@router.patch("/budgets/{budget_id}", response_model=BudgetResponse)
async def update_budget(
    budget_id: UUID,
    payload: BudgetUpdate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> BudgetResponse:
    try:
        budget = await request.app.state.finance_service.update_budget(
            authenticated.user,
            authenticated.access_token,
            budget_id,
            payload,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if budget is None:
        raise HTTPException(status_code=404, detail="Budget was not found.")
    return budget


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_budget(
    budget_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> Response:
    try:
        deleted = await request.app.state.finance_service.delete_budget(
            authenticated.user,
            authenticated.access_token,
            budget_id,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Budget was not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Goals ---
@router.get("/goals", response_model=GoalListResponse)
async def list_goals(
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> GoalListResponse:
    try:
        return await request.app.state.finance_service.list_goals(
            authenticated.user,
            authenticated.access_token,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.post("/goals", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
async def create_goal(
    payload: GoalCreate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> GoalResponse:
    try:
        return await request.app.state.finance_service.create_goal(
            authenticated.user,
            authenticated.access_token,
            payload,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@router.get("/goals/{goal_id}", response_model=GoalResponse)
async def get_goal(
    goal_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> GoalResponse:
    try:
        goal = await request.app.state.finance_service.get_goal(
            authenticated.user,
            authenticated.access_token,
            goal_id,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal was not found.")
    return goal


@router.patch("/goals/{goal_id}", response_model=GoalResponse)
async def update_goal(
    goal_id: UUID,
    payload: GoalUpdate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> GoalResponse:
    try:
        goal = await request.app.state.finance_service.update_goal(
            authenticated.user,
            authenticated.access_token,
            goal_id,
            payload,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal was not found.")
    return goal


@router.delete("/goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(
    goal_id: UUID,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> Response:
    try:
        deleted = await request.app.state.finance_service.delete_goal(
            authenticated.user,
            authenticated.access_token,
            goal_id,
        )
    except FinanceServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Goal was not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
