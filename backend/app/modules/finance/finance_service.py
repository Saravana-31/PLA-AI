from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import UUID

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.schemas.finance import (
    BudgetAllocationUtilization,
    BudgetCreate,
    BudgetListResponse,
    BudgetResponse,
    BudgetUpdate,
    CategoryBreakdownItem,
    CategoryCreate,
    CategoryListResponse,
    CategoryResponse,
    CategoryUpdate,
    CsvImportRequest,
    CsvImportResponse,
    CsvPreviewRow,
    FinanceAlert,
    FinanceAlertsResponse,
    FinanceDashboardResponse,
    GoalCreate,
    GoalListResponse,
    GoalResponse,
    GoalUpdate,
    MonthlySummaryItem,
    TransactionCreate,
    TransactionListResponse,
    TransactionResponse,
    TransactionType,
    TransactionUpdate,
)
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

MONEY_QUANTUM = Decimal("0.01")
CATEGORY_COLUMNS = "id,user_id,name,kind,is_system,created_at,updated_at"
TRANSACTION_COLUMNS = (
    "id,user_id,category_id,category_name,type,amount,currency,"
    "description,source,occurred_at,created_at,updated_at"
)
BUDGET_COLUMNS = (
    "id,user_id,name,total_amount,currency,period_start,period_end,"
    "is_active,created_at,updated_at"
)
ALLOCATION_COLUMNS = "id,user_id,budget_id,category_name,percentage,allocated_amount"
GOAL_COLUMNS = (
    "id,user_id,title,target_amount,current_amount,currency,target_date,"
    "status,created_at,updated_at"
)


class FinanceServiceError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        self.status_code = status_code
        super().__init__(message)


def _q(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _pct(part: Decimal, whole: Decimal) -> Decimal:
    if whole <= Decimal("0"):
        return Decimal("0.00")
    return ((part / whole) * Decimal("100")).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class FinanceService:
    def __init__(
        self,
        settings: Settings,
        rest: SupabaseRestService | None = None,
    ) -> None:
        self._settings = settings
        self._rest = rest or SupabaseRestService(settings)

    # --- Categories ---
    async def list_categories(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> CategoryListResponse:
        rows = await self._request(
            "GET",
            "/rest/v1/finance_categories",
            user,
            access_token,
            params={
                "select": CATEGORY_COLUMNS,
                "or": f"(is_system.eq.true,user_id.eq.{user.id})",
                "order": "is_system.desc,name.asc",
            },
        )
        items = [CategoryResponse.model_validate(r) for r in (rows if isinstance(rows, list) else [])]
        return CategoryListResponse(items=items)

    async def create_category(
        self,
        user: VerifiedUser,
        access_token: str,
        payload: CategoryCreate,
    ) -> CategoryResponse:
        rows = await self._request(
            "POST",
            "/rest/v1/finance_categories",
            user,
            access_token,
            json={
                "user_id": user.id,
                "name": payload.name.strip(),
                "kind": payload.kind,
                "is_system": False,
            },
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            raise FinanceServiceError("Could not create category.")
        return CategoryResponse.model_validate(rows[0])

    async def update_category(
        self,
        user: VerifiedUser,
        access_token: str,
        category_id: UUID,
        payload: CategoryUpdate,
    ) -> CategoryResponse | None:
        existing = await self._get_category_row(user, access_token, category_id)
        if existing is None:
            return None
        if existing.get("is_system") or str(existing.get("user_id")) != user.id:
            raise FinanceServiceError("System or non-owned categories cannot be modified.", 403)

        updates: dict[str, Any] = {}
        if payload.name is not None:
            updates["name"] = payload.name.strip()
        if payload.kind is not None:
            updates["kind"] = payload.kind
        if not updates:
            return CategoryResponse.model_validate(existing)

        rows = await self._request(
            "PATCH",
            "/rest/v1/finance_categories",
            user,
            access_token,
            params={"id": f"eq.{category_id}", "user_id": f"eq.{user.id}", "is_system": "eq.false"},
            json=updates,
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            return None
        return CategoryResponse.model_validate(rows[0])

    async def delete_category(
        self,
        user: VerifiedUser,
        access_token: str,
        category_id: UUID,
    ) -> bool:
        existing = await self._get_category_row(user, access_token, category_id)
        if existing is None:
            return False
        if existing.get("is_system") or str(existing.get("user_id")) != user.id:
            raise FinanceServiceError("System or non-owned categories cannot be deleted.", 403)

        rows = await self._request(
            "DELETE",
            "/rest/v1/finance_categories",
            user,
            access_token,
            params={"id": f"eq.{category_id}", "user_id": f"eq.{user.id}", "is_system": "eq.false"},
            prefer="return=representation",
        )
        return isinstance(rows, list) and len(rows) > 0

    # --- Transactions ---
    async def create_transaction(
        self,
        user: VerifiedUser,
        access_token: str,
        payload: TransactionCreate,
    ) -> TransactionResponse:
        resolved_cat_id: UUID | None = None
        resolved_cat_name = (payload.category_name or "").strip()

        if payload.category_id is not None:
            cat = await self._get_category_row(user, access_token, payload.category_id)
            if cat is None or (not cat.get("is_system") and str(cat.get("user_id")) != user.id):
                raise FinanceServiceError("Category was not found.", 404)
            resolved_cat_id = UUID(str(cat["id"]))
            resolved_cat_name = str(cat["name"])

        rows = await self._request(
            "POST",
            "/rest/v1/finance_transactions",
            user,
            access_token,
            json={
                "user_id": user.id,
                "category_id": str(resolved_cat_id) if resolved_cat_id else None,
                "category_name": resolved_cat_name,
                "type": payload.type,
                "amount": str(_q(payload.amount)),
                "currency": payload.currency,
                "description": payload.description.strip() if payload.description else None,
                "source": "manual",
                "occurred_at": payload.occurred_at.isoformat(),
            },
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            raise FinanceServiceError("Could not create transaction.")
        return TransactionResponse.model_validate(rows[0])

    async def get_transaction(
        self,
        user: VerifiedUser,
        access_token: str,
        transaction_id: UUID,
    ) -> TransactionResponse | None:
        rows = await self._request(
            "GET",
            "/rest/v1/finance_transactions",
            user,
            access_token,
            params={
                "select": TRANSACTION_COLUMNS,
                "id": f"eq.{transaction_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        return TransactionResponse.model_validate(rows[0])

    async def list_transactions(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        limit: int = 20,
        offset: int = 0,
        transaction_type: TransactionType | None = None,
        category_name: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> TransactionListResponse:
        rows = await self._load_user_transactions(
            user,
            access_token,
            transaction_type=transaction_type,
            category_name=category_name,
            search=search,
            date_from=date_from,
            date_to=date_to,
        )
        return TransactionListResponse(
            items=rows[offset : offset + limit],
            total=len(rows),
            limit=limit,
            offset=offset,
        )

    async def update_transaction(
        self,
        user: VerifiedUser,
        access_token: str,
        transaction_id: UUID,
        payload: TransactionUpdate,
    ) -> TransactionResponse | None:
        existing = await self.get_transaction(user, access_token, transaction_id)
        if existing is None:
            return None

        updates: dict[str, Any] = {}
        if payload.type is not None:
            updates["type"] = payload.type
        if payload.amount is not None:
            updates["amount"] = str(_q(payload.amount))
        if payload.currency is not None:
            updates["currency"] = payload.currency
        if payload.description is not None:
            updates["description"] = payload.description.strip() or None
        if payload.occurred_at is not None:
            updates["occurred_at"] = payload.occurred_at.isoformat()
        if payload.category_id is not None:
            cat = await self._get_category_row(user, access_token, payload.category_id)
            if cat is None or (not cat.get("is_system") and str(cat.get("user_id")) != user.id):
                raise FinanceServiceError("Category was not found.", 404)
            updates["category_id"] = str(cat["id"])
            updates["category_name"] = str(cat["name"])
        elif payload.category_name is not None:
            updates["category_name"] = payload.category_name.strip()

        if not updates:
            return existing

        rows = await self._request(
            "PATCH",
            "/rest/v1/finance_transactions",
            user,
            access_token,
            params={"id": f"eq.{transaction_id}", "user_id": f"eq.{user.id}"},
            json=updates,
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            return None
        return TransactionResponse.model_validate(rows[0])

    async def delete_transaction(
        self,
        user: VerifiedUser,
        access_token: str,
        transaction_id: UUID,
    ) -> bool:
        rows = await self._request(
            "DELETE",
            "/rest/v1/finance_transactions",
            user,
            access_token,
            params={"id": f"eq.{transaction_id}", "user_id": f"eq.{user.id}"},
            prefer="return=representation",
        )
        return isinstance(rows, list) and len(rows) > 0

    # --- Dashboard & Analytics ---
    async def get_dashboard(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        recent_limit: int = 5,
    ) -> FinanceDashboardResponse:
        transactions = await self._load_user_transactions(
            user, access_token, date_from=date_from, date_to=date_to
        )
        total_income = Decimal("0.00")
        total_expenses = Decimal("0.00")
        monthly: dict[str, dict[str, Decimal]] = {}
        category_totals: dict[str, Decimal] = {}

        target_currency = transactions[0].currency if transactions else "INR"
        scoped_transactions = [tx for tx in transactions if tx.currency == target_currency]

        for tx in scoped_transactions:
            amt = _q(tx.amount)
            month_key = tx.occurred_at.strftime("%Y-%m")
            bucket = monthly.setdefault(
                month_key, {"income": Decimal("0.00"), "expense": Decimal("0.00")}
            )
            if tx.type == "income":
                total_income += amt
                bucket["income"] += amt
            else:
                total_expenses += amt
                bucket["expense"] += amt
                category_totals[tx.category_name] = (
                    category_totals.get(tx.category_name, Decimal("0.00")) + amt
                )

        monthly_summary = [
            MonthlySummaryItem(
                month=m,
                income=vals["income"],
                expense=vals["expense"],
                net=(vals["income"] - vals["expense"]).quantize(MONEY_QUANTUM),
            )
            for m, vals in sorted(monthly.items())
        ]
        category_breakdown = [
            CategoryBreakdownItem(
                category_name=cat,
                amount=amt,
                percentage=_pct(amt, total_expenses),
            )
            for cat, amt in sorted(category_totals.items(), key=lambda item: item[1], reverse=True)
        ]

        return FinanceDashboardResponse(
            currency=target_currency,
            current_balance=(total_income - total_expenses).quantize(MONEY_QUANTUM),
            total_income=total_income,
            total_expenses=total_expenses,
            monthly_summary=monthly_summary,
            category_breakdown=category_breakdown,
            recent_transactions=scoped_transactions[:recent_limit],
        )

    # --- Budgets ---
    async def create_budget(
        self,
        user: VerifiedUser,
        access_token: str,
        payload: BudgetCreate,
    ) -> BudgetResponse:
        total_amt = _q(payload.total_amount)
        alloc_payloads: list[dict[str, Any]] = []
        total_allocated = Decimal("0.00")
        for alloc in payload.allocations:
            amt = (
                _q(alloc.allocated_amount)
                if alloc.allocated_amount is not None
                else ((total_amt * alloc.percentage) / Decimal("100")).quantize(
                    MONEY_QUANTUM, rounding=ROUND_HALF_UP
                )
            )
            total_allocated += amt
            alloc_payloads.append(
                {
                    "category_name": alloc.category_name.strip(),
                    "percentage": str(_q(alloc.percentage)),
                    "allocated_amount": str(amt),
                }
            )
        if total_allocated > total_amt:
            raise FinanceServiceError(
                "Total allocated amount cannot exceed budget total_amount.", 400
            )

        created = await self._request(
            "POST",
            "/rest/v1/rpc/create_finance_budget_with_allocations",
            user,
            access_token,
            json={
                "p_name": payload.name.strip(),
                "p_total_amount": str(total_amt),
                "p_currency": payload.currency,
                "p_period_start": payload.period_start.isoformat() if payload.period_start else None,
                "p_period_end": payload.period_end.isoformat() if payload.period_end else None,
                "p_is_active": payload.is_active,
                "p_allocations": alloc_payloads,
            },
        )
        if not isinstance(created, dict) or "id" not in created:
            raise FinanceServiceError("Could not create budget.")
        transactions = await self._load_user_transactions(user, access_token)
        return self._build_budget_response(created, created.get("allocations") or [], transactions)

    async def list_budgets(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> BudgetListResponse:
        budget_rows = await self._request(
            "GET",
            "/rest/v1/finance_budgets",
            user,
            access_token,
            params={
                "select": BUDGET_COLUMNS,
                "user_id": f"eq.{user.id}",
                "order": "created_at.desc",
            },
        )
        if not isinstance(budget_rows, list) or not budget_rows:
            return BudgetListResponse(items=[])
        alloc_rows = await self._request(
            "GET",
            "/rest/v1/finance_budget_allocations",
            user,
            access_token,
            params={"select": ALLOCATION_COLUMNS, "user_id": f"eq.{user.id}"},
        )
        allocs_by_budget: dict[str, list[dict[str, Any]]] = {}
        for row in (alloc_rows if isinstance(alloc_rows, list) else []):
            allocs_by_budget.setdefault(str(row["budget_id"]), []).append(row)

        transactions = await self._load_user_transactions(user, access_token)
        items = [
            self._build_budget_response(
                b, allocs_by_budget.get(str(b["id"]), []), transactions
            )
            for b in budget_rows
        ]
        return BudgetListResponse(items=items)

    async def get_budget(
        self,
        user: VerifiedUser,
        access_token: str,
        budget_id: UUID,
    ) -> BudgetResponse | None:
        rows = await self._request(
            "GET",
            "/rest/v1/finance_budgets",
            user,
            access_token,
            params={
                "select": BUDGET_COLUMNS,
                "id": f"eq.{budget_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        allocs = await self._request(
            "GET",
            "/rest/v1/finance_budget_allocations",
            user,
            access_token,
            params={
                "select": ALLOCATION_COLUMNS,
                "budget_id": f"eq.{budget_id}",
                "user_id": f"eq.{user.id}",
            },
        )
        transactions = await self._load_user_transactions(user, access_token)
        return self._build_budget_response(
            rows[0], allocs if isinstance(allocs, list) else [], transactions
        )

    async def update_budget(
        self,
        user: VerifiedUser,
        access_token: str,
        budget_id: UUID,
        payload: BudgetUpdate,
    ) -> BudgetResponse | None:
        existing = await self.get_budget(user, access_token, budget_id)
        if existing is None:
            return None
        effective_start = payload.period_start if payload.period_start is not None else existing.period_start
        effective_end = payload.period_end if payload.period_end is not None else existing.period_end
        if effective_start and effective_end and effective_end < effective_start:
            raise FinanceServiceError("period_end cannot precede period_start.", 400)
        updates: dict[str, Any] = {}
        if payload.name is not None:
            updates["name"] = payload.name.strip()
        if payload.total_amount is not None:
            updates["total_amount"] = str(_q(payload.total_amount))
        if payload.period_start is not None:
            updates["period_start"] = payload.period_start.isoformat()
        if payload.period_end is not None:
            updates["period_end"] = payload.period_end.isoformat()
        if payload.is_active is not None:
            updates["is_active"] = payload.is_active
        if updates:
            await self._request(
                "PATCH",
                "/rest/v1/finance_budgets",
                user,
                access_token,
                params={"id": f"eq.{budget_id}", "user_id": f"eq.{user.id}"},
                json=updates,
                prefer="return=minimal",
            )
        return await self.get_budget(user, access_token, budget_id)

    async def delete_budget(
        self,
        user: VerifiedUser,
        access_token: str,
        budget_id: UUID,
    ) -> bool:
        rows = await self._request(
            "DELETE",
            "/rest/v1/finance_budgets",
            user,
            access_token,
            params={"id": f"eq.{budget_id}", "user_id": f"eq.{user.id}"},
            prefer="return=representation",
        )
        return isinstance(rows, list) and len(rows) > 0

    # --- Goals ---
    async def create_goal(
        self,
        user: VerifiedUser,
        access_token: str,
        payload: GoalCreate,
    ) -> GoalResponse:
        rows = await self._request(
            "POST",
            "/rest/v1/finance_goals",
            user,
            access_token,
            json={
                "user_id": user.id,
                "title": payload.title.strip(),
                "target_amount": str(_q(payload.target_amount)),
                "current_amount": str(_q(payload.current_amount)),
                "currency": payload.currency,
                "target_date": payload.target_date.isoformat() if payload.target_date else None,
                "status": payload.status,
            },
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            raise FinanceServiceError("Could not create goal.")
        return self._build_goal_response(rows[0])

    async def list_goals(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> GoalListResponse:
        rows = await self._request(
            "GET",
            "/rest/v1/finance_goals",
            user,
            access_token,
            params={
                "select": GOAL_COLUMNS,
                "user_id": f"eq.{user.id}",
                "order": "updated_at.desc",
            },
        )
        items = [self._build_goal_response(r) for r in (rows if isinstance(rows, list) else [])]
        return GoalListResponse(items=items)

    async def get_goal(
        self,
        user: VerifiedUser,
        access_token: str,
        goal_id: UUID,
    ) -> GoalResponse | None:
        rows = await self._request(
            "GET",
            "/rest/v1/finance_goals",
            user,
            access_token,
            params={
                "select": GOAL_COLUMNS,
                "id": f"eq.{goal_id}",
                "user_id": f"eq.{user.id}",
                "limit": "1",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        return self._build_goal_response(rows[0])

    async def update_goal(
        self,
        user: VerifiedUser,
        access_token: str,
        goal_id: UUID,
        payload: GoalUpdate,
    ) -> GoalResponse | None:
        existing = await self.get_goal(user, access_token, goal_id)
        if existing is None:
            return None
        updates: dict[str, Any] = {}
        if payload.title is not None:
            updates["title"] = payload.title.strip()
        if payload.target_amount is not None:
            updates["target_amount"] = str(_q(payload.target_amount))
        if payload.current_amount is not None:
            updates["current_amount"] = str(_q(payload.current_amount))
        if payload.target_date is not None:
            updates["target_date"] = payload.target_date.isoformat()
        if payload.status is not None:
            updates["status"] = payload.status
        if not updates:
            return existing
        rows = await self._request(
            "PATCH",
            "/rest/v1/finance_goals",
            user,
            access_token,
            params={"id": f"eq.{goal_id}", "user_id": f"eq.{user.id}"},
            json=updates,
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            return None
        return self._build_goal_response(rows[0])

    async def delete_goal(
        self,
        user: VerifiedUser,
        access_token: str,
        goal_id: UUID,
    ) -> bool:
        rows = await self._request(
            "DELETE",
            "/rest/v1/finance_goals",
            user,
            access_token,
            params={"id": f"eq.{goal_id}", "user_id": f"eq.{user.id}"},
            prefer="return=representation",
        )
        return isinstance(rows, list) and len(rows) > 0

    # --- Helpers ---
    async def _get_category_row(
        self,
        user: VerifiedUser,
        access_token: str,
        category_id: UUID,
    ) -> dict[str, Any] | None:
        rows = await self._request(
            "GET",
            "/rest/v1/finance_categories",
            user,
            access_token,
            params={
                "select": CATEGORY_COLUMNS,
                "id": f"eq.{category_id}",
                "limit": "1",
            },
        )
        if not isinstance(rows, list) or not rows:
            return None
        return rows[0]

    async def _load_user_transactions(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        transaction_type: TransactionType | None = None,
        category_name: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[TransactionResponse]:
        params: dict[str, str] = {
            "select": TRANSACTION_COLUMNS,
            "user_id": f"eq.{user.id}",
            "order": "occurred_at.desc,created_at.desc",
        }
        if transaction_type:
            params["type"] = f"eq.{transaction_type}"

        rows = await self._request(
            "GET",
            "/rest/v1/finance_transactions",
            user,
            access_token,
            params=params,
        )
        if not isinstance(rows, list):
            raise FinanceServiceError("Finance service returned an invalid response.")
        parsed = [TransactionResponse.model_validate(r) for r in rows]

        def _utc(dt: datetime) -> datetime:
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

        if category_name and category_name.strip():
            cat_term = category_name.strip().casefold()
            parsed = [
                t
                for t in parsed
                if cat_term in t.category_name.casefold()
                or (t.description is not None and cat_term in t.description.casefold())
            ]
        if search and search.strip():
            search_term = search.strip().casefold()
            parsed = [
                t
                for t in parsed
                if search_term in t.category_name.casefold()
                or (t.description is not None and search_term in t.description.casefold())
            ]
        if date_from:
            norm_from = _utc(date_from)
            parsed = [t for t in parsed if _utc(t.occurred_at) >= norm_from]
        if date_to:
            norm_to = _utc(date_to)
            parsed = [t for t in parsed if _utc(t.occurred_at) <= norm_to]
        return parsed

    @staticmethod
    def _build_budget_response(
        budget_row: dict[str, Any],
        alloc_rows: list[dict[str, Any]],
        transactions: list[TransactionResponse],
    ) -> BudgetResponse:
        total_amt = _q(budget_row["total_amount"])
        p_start = (
            date.fromisoformat(str(budget_row["period_start"])[:10])
            if budget_row.get("period_start")
            else None
        )
        p_end = (
            date.fromisoformat(str(budget_row["period_end"])[:10])
            if budget_row.get("period_end")
            else None
        )

        needs_keywords = frozenset(
            {
                "food",
                "groceries",
                "grocery",
                "rent",
                "housing",
                "utilities",
                "electricity",
                "water",
                "internet",
                "health",
                "healthcare",
                "medical",
                "medicine",
                "transport",
                "commute",
                "fuel",
                "education",
                "insurance",
                "bills",
                "emi",
                "loan",
            }
        )
        alloc_names = {str(a["category_name"]).casefold() for a in alloc_rows}

        spent_by_cat: dict[str, Decimal] = {}
        total_spent = Decimal("0.00")
        period_income = Decimal("0.00")
        budget_currency = str(budget_row["currency"])

        for tx in transactions:
            if tx.currency != budget_currency:
                continue
            tx_date = tx.occurred_at.date()
            if p_start and tx_date < p_start:
                continue
            if p_end and tx_date > p_end:
                continue
            amt = _q(tx.amount)
            if tx.type == "income":
                period_income += amt
                continue

            total_spent += amt
            raw_key = tx.category_name.casefold()
            if raw_key in alloc_names and raw_key != "savings":
                target_key = raw_key
            elif "needs" in alloc_names or "wants" in alloc_names:
                is_need = raw_key in needs_keywords or any(kw in raw_key for kw in needs_keywords)
                if is_need and "needs" in alloc_names:
                    target_key = "needs"
                elif not is_need and "wants" in alloc_names:
                    target_key = "wants"
                elif "needs" in alloc_names:
                    target_key = "needs"
                else:
                    target_key = "wants"
            else:
                target_key = raw_key
            spent_by_cat[target_key] = spent_by_cat.get(target_key, Decimal("0.00")) + amt

        allocations: list[BudgetAllocationUtilization] = []
        for a in alloc_rows:
            cat_name = str(a["category_name"])
            cat_key = cat_name.casefold()
            alloc_amt = _q(a["allocated_amount"])
            if cat_key == "savings":
                retained = (
                    max(Decimal("0.00"), period_income - total_spent)
                    if period_income > Decimal("0.00")
                    else max(Decimal("0.00"), total_amt - total_spent)
                ).quantize(MONEY_QUANTUM)
                allocations.append(
                    BudgetAllocationUtilization(
                        id=a.get("id"),
                        category_name=cat_name,
                        percentage=_q(a["percentage"]),
                        allocated_amount=alloc_amt,
                        spent_amount=retained,
                        remaining_amount=max(Decimal("0.00"), alloc_amt - retained).quantize(
                            MONEY_QUANTUM
                        ),
                        percentage_used=_pct(retained, alloc_amt),
                    )
                )
            else:
                cat_spent = spent_by_cat.get(cat_key, Decimal("0.00"))
                allocations.append(
                    BudgetAllocationUtilization(
                        id=a.get("id"),
                        category_name=cat_name,
                        percentage=_q(a["percentage"]),
                        allocated_amount=alloc_amt,
                        spent_amount=cat_spent,
                        remaining_amount=(alloc_amt - cat_spent).quantize(MONEY_QUANTUM),
                        percentage_used=_pct(cat_spent, alloc_amt),
                    )
                )

        return BudgetResponse(
            id=budget_row["id"],
            user_id=budget_row["user_id"],
            name=budget_row["name"],
            total_amount=total_amt,
            currency=budget_row["currency"],
            period_start=p_start,
            period_end=p_end,
            is_active=budget_row["is_active"],
            spent_amount=total_spent,
            remaining_amount=(total_amt - total_spent).quantize(MONEY_QUANTUM),
            percentage_used=_pct(total_spent, total_amt),
            allocations=allocations,
            created_at=budget_row["created_at"],
            updated_at=budget_row["updated_at"],
        )

    async def get_budget_alerts(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> FinanceAlertsResponse:
        budgets_res = await self.list_budgets(user, access_token)
        alerts: list[FinanceAlert] = []
        for budget in budgets_res.items:
            if not budget.is_active:
                continue
            for alloc in budget.allocations:
                cat_key = alloc.category_name.casefold()
                if alloc.allocated_amount <= Decimal("0.00"):
                    continue
                if cat_key == "savings":
                    if alloc.spent_amount < alloc.allocated_amount:
                        shortfall = (alloc.allocated_amount - alloc.spent_amount).quantize(
                            MONEY_QUANTUM
                        )
                        severity = (
                            "critical"
                            if alloc.spent_amount <= Decimal("0.00")
                            or alloc.percentage_used < Decimal("50.00")
                            else "warning"
                        )
                        alerts.append(
                            FinanceAlert(
                                id=f"{budget.id}:savings:savings_shortfall",
                                budget_id=budget.id,
                                budget_name=budget.name,
                                category_name=alloc.category_name,
                                alert_type="savings_shortfall",
                                severity=severity,
                                currency=budget.currency,
                                allocated_amount=alloc.allocated_amount,
                                actual_amount=alloc.spent_amount,
                                difference_amount=shortfall,
                                percentage_used=alloc.percentage_used,
                                message=(
                                    f"Savings in '{budget.name}' dropped to {budget.currency} "
                                    f"{alloc.spent_amount:,.2f} vs planned {budget.currency} "
                                    f"{alloc.allocated_amount:,.2f} (short by {budget.currency} {shortfall:,.2f})."
                                ),
                                period_start=budget.period_start,
                                period_end=budget.period_end,
                            )
                        )
                else:
                    pct = alloc.percentage_used
                    if pct >= Decimal("100.00") or alloc.spent_amount > alloc.allocated_amount:
                        excess = max(
                            Decimal("0.00"), alloc.spent_amount - alloc.allocated_amount
                        ).quantize(MONEY_QUANTUM)
                        alerts.append(
                            FinanceAlert(
                                id=f"{budget.id}:{cat_key}:budget_exceeded",
                                budget_id=budget.id,
                                budget_name=budget.name,
                                category_name=alloc.category_name,
                                alert_type="budget_exceeded",
                                severity="critical",
                                currency=budget.currency,
                                allocated_amount=alloc.allocated_amount,
                                actual_amount=alloc.spent_amount,
                                difference_amount=excess,
                                percentage_used=pct,
                                message=(
                                    f"{alloc.category_name} spending in '{budget.name}' reached {pct}% "
                                    f"({budget.currency} {alloc.spent_amount:,.2f} / {budget.currency} "
                                    f"{alloc.allocated_amount:,.2f}), exceeding plan by {budget.currency} {excess:,.2f}."
                                ),
                                period_start=budget.period_start,
                                period_end=budget.period_end,
                            )
                        )
                    elif pct >= Decimal("80.00"):
                        remaining = max(
                            Decimal("0.00"), alloc.allocated_amount - alloc.spent_amount
                        ).quantize(MONEY_QUANTUM)
                        alerts.append(
                            FinanceAlert(
                                id=f"{budget.id}:{cat_key}:budget_warning",
                                budget_id=budget.id,
                                budget_name=budget.name,
                                category_name=alloc.category_name,
                                alert_type="budget_warning",
                                severity="warning",
                                currency=budget.currency,
                                allocated_amount=alloc.allocated_amount,
                                actual_amount=alloc.spent_amount,
                                difference_amount=remaining,
                                percentage_used=pct,
                                message=(
                                    f"{alloc.category_name} spending in '{budget.name}' is at {pct}% "
                                    f"({budget.currency} {alloc.spent_amount:,.2f} / {budget.currency} "
                                    f"{alloc.allocated_amount:,.2f}), with {budget.currency} {remaining:,.2f} left."
                                ),
                                period_start=budget.period_start,
                                period_end=budget.period_end,
                            )
                        )
        alerts.sort(key=lambda item: (0 if item.severity == "critical" else 1, item.budget_name, item.category_name))
        return FinanceAlertsResponse(items=alerts)

    async def import_csv_statement(
        self,
        user: VerifiedUser,
        access_token: str,
        payload: CsvImportRequest,
    ) -> CsvImportResponse:
        from app.modules.finance.csv_importer import parse_csv_statement

        parsed = parse_csv_statement(
            payload.csv_content,
            column_mapping=payload.column_mapping,
            default_currency=payload.currency,
        )
        return await self._commit_parsed_statement(
            user,
            access_token,
            parsed,
            currency=payload.currency,
            dry_run=payload.dry_run,
            statement_format="csv",
        )

    async def import_pdf_statement(
        self,
        user: VerifiedUser,
        access_token: str,
        pdf_bytes: bytes,
        *,
        currency: str = "INR",
        dry_run: bool = False,
        password: str | None = None,
    ) -> CsvImportResponse:
        from app.modules.finance.csv_importer import parse_pdf_statement_bytes

        parsed = parse_pdf_statement_bytes(
            pdf_bytes,
            default_currency=currency,
            password=password,
        )
        return await self._commit_parsed_statement(
            user,
            access_token,
            parsed,
            currency=currency,
            dry_run=dry_run,
            statement_format="pdf",
        )

    async def _commit_parsed_statement(
        self,
        user: VerifiedUser,
        access_token: str,
        parsed: Any,
        *,
        currency: str,
        dry_run: bool,
        statement_format: str,
    ) -> CsvImportResponse:
        existing_rows = await self._request(
            "GET",
            "/rest/v1/finance_transactions",
            user,
            access_token,
            params={
                "select": "source_record_key",
                "user_id": f"eq.{user.id}",
                "source_record_key": "not.is.null",
            },
        )
        existing_keys = {
            str(r["source_record_key"])
            for r in (existing_rows if isinstance(existing_rows, list) else [])
            if r.get("source_record_key")
        }

        seen_in_batch: set[str] = set()
        to_insert = []
        skipped_duplicates = 0
        preview_rows: list[CsvPreviewRow] = []
        total_income = Decimal("0.00")
        total_expense = Decimal("0.00")

        for row in parsed.rows:
            is_dup = row.source_record_key in existing_keys or row.source_record_key in seen_in_batch
            if is_dup:
                skipped_duplicates += 1
            else:
                seen_in_batch.add(row.source_record_key)
                to_insert.append(row)
                if row.tx_type == "income":
                    total_income += row.amount
                else:
                    total_expense += row.amount

            if len(preview_rows) < 20:
                preview_rows.append(
                    CsvPreviewRow(
                        row_number=row.row_number,
                        occurred_at=row.occurred_at,
                        type=row.tx_type,
                        amount=row.amount,
                        currency=row.currency,
                        category_name=row.category_name,
                        description=row.description,
                        source_record_key=row.source_record_key,
                        is_duplicate=is_dup,
                    )
                )

        skipped_invalid = max(0, parsed.total_rows - len(parsed.rows))
        if dry_run or not to_insert:
            return CsvImportResponse(
                job_id=None,
                status="dry_run" if dry_run else "completed",
                detected_headers=parsed.headers,
                suggested_mapping=parsed.suggested_mapping,
                total_rows=parsed.total_rows,
                valid_rows=len(parsed.rows),
                imported_rows=0,
                skipped_duplicates=skipped_duplicates,
                skipped_invalid=skipped_invalid,
                total_income=total_income.quantize(MONEY_QUANTUM),
                total_expense=total_expense.quantize(MONEY_QUANTUM),
                preview_rows=preview_rows,
                errors=parsed.errors,
            )

        job_rows = await self._request(
            "POST",
            "/rest/v1/finance_import_jobs",
            user,
            access_token,
            json={
                "user_id": user.id,
                "source_type": "csv",
                "status": "pending",
                "total_rows": parsed.total_rows,
                "imported_rows": 0,
                "skipped_duplicates": skipped_duplicates,
            },
            prefer="return=representation",
        )
        if not isinstance(job_rows, list) or not job_rows:
            raise FinanceServiceError("Could not create statement import job.", 500)
        job_id = job_rows[0]["id"]

        cat_res = await self.list_categories(user, access_token)
        cat_map = {
            (c.kind, c.name.casefold()): str(c.id)
            for c in cat_res.items
        }

        imported_count = 0
        chunk_size = 100
        for start in range(0, len(to_insert), chunk_size):
            batch = to_insert[start : start + chunk_size]
            payload_rows = [
                {
                    "user_id": user.id,
                    "category_id": cat_map.get((item.tx_type, item.category_name.casefold())),
                    "category_name": item.category_name,
                    "type": item.tx_type,
                    "amount": str(item.amount),
                    "currency": item.currency,
                    "description": item.description,
                    "source": "csv",
                    "source_record_key": item.source_record_key,
                    "import_job_id": str(job_id),
                    "occurred_at": item.occurred_at.isoformat(),
                }
                for item in batch
            ]
            await self._request(
                "POST",
                "/rest/v1/finance_transactions",
                user,
                access_token,
                json=payload_rows,
                prefer="return=minimal",
            )
            imported_count += len(batch)

        await self._request(
            "PATCH",
            "/rest/v1/finance_import_jobs",
            user,
            access_token,
            params={"id": f"eq.{job_id}", "user_id": f"eq.{user.id}"},
            json={
                "status": "completed",
                "imported_rows": imported_count,
                "skipped_duplicates": skipped_duplicates,
                "reconciliation_summary": {
                    "format": statement_format,
                    "total_income": str(total_income.quantize(MONEY_QUANTUM)),
                    "total_expense": str(total_expense.quantize(MONEY_QUANTUM)),
                    "currency": currency.upper(),
                },
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
            prefer="return=minimal",
        )

        return CsvImportResponse(
            job_id=job_id,
            status="completed",
            detected_headers=parsed.headers,
            suggested_mapping=parsed.suggested_mapping,
            total_rows=parsed.total_rows,
            valid_rows=len(parsed.rows),
            imported_rows=imported_count,
            skipped_duplicates=skipped_duplicates,
            skipped_invalid=skipped_invalid,
            total_income=total_income.quantize(MONEY_QUANTUM),
            total_expense=total_expense.quantize(MONEY_QUANTUM),
            preview_rows=preview_rows,
            errors=parsed.errors,
        )

    @staticmethod
    def _build_goal_response(row: dict[str, Any]) -> GoalResponse:
        target = _q(row["target_amount"])
        current = _q(row["current_amount"])
        return GoalResponse(
            id=row["id"],
            user_id=row["user_id"],
            title=row["title"],
            target_amount=target,
            current_amount=current,
            progress_percentage=_pct(current, target),
            currency=row["currency"],
            target_date=row.get("target_date"),
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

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
            raise FinanceServiceError(str(error), error.status_code) from error
