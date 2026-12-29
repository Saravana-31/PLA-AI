from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.core.security import VerifiedUser
from app.main import create_app
from app.modules.finance.finance_service import FinanceService, FinanceServiceError
from app.schemas.finance import (
    BudgetAllocationInput,
    BudgetCreate,
    CategoryUpdate,
    TransactionCreate,
)


def _tx_row(user_id: str, *, tx_type="expense", amount="100.00", category="Food", occurred_at="2026-12-10T10:00:00+00:00"):
    now = "2026-12-10T10:00:00+00:00"
    return {
        "id": str(uuid4()),
        "user_id": user_id,
        "category_id": None,
        "category_name": category,
        "type": tx_type,
        "amount": amount,
        "currency": "INR",
        "description": "Test item",
        "source": "manual",
        "occurred_at": occurred_at,
        "created_at": now,
        "updated_at": now,
    }


def test_finance_endpoints_require_authentication():
    app = create_app(Settings())
    client = TestClient(app)
    assert client.get("/api/v1/finance/dashboard").status_code == 401
    assert client.get("/api/v1/finance/transactions").status_code == 401
    assert client.post("/api/v1/finance/budgets", json={}).status_code == 401
    assert client.get("/api/v1/finance/goals").status_code == 401
    assert client.get("/api/v1/finance/categories").status_code == 401


@pytest.mark.anyio
async def test_finance_service_dashboard_budget_utilization_and_goal_progress():
    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    other_user_id = str(uuid4())
    sys_cat_id = uuid4()
    other_cat_id = uuid4()
    budget_id = uuid4()
    now = "2026-12-10T10:00:00+00:00"

    rest = AsyncMock()
    service = FinanceService(Settings(), rest=rest)

    # 1. Cross-user category reference is rejected
    rest.request.return_value = [
        {"id": str(other_cat_id), "user_id": other_user_id, "name": "Secret", "kind": "expense", "is_system": False}
    ]
    with pytest.raises(FinanceServiceError) as exc_info:
        await service.create_transaction(
            user,
            "tok",
            TransactionCreate(
                type="expense",
                amount=Decimal("50.00"),
                category_id=other_cat_id,
                occurred_at=datetime.now(timezone.utc),
            ),
        )
    assert exc_info.value.status_code == 404

    # 2. System category cannot be modified or deleted
    rest.request.return_value = [
        {"id": str(sys_cat_id), "user_id": None, "name": "Food", "kind": "expense", "is_system": True, "created_at": now, "updated_at": now}
    ]
    with pytest.raises(FinanceServiceError) as cat_err:
        await service.update_category(user, "tok", sys_cat_id, CategoryUpdate(name="Renamed"))
    assert cat_err.value.status_code == 403
    with pytest.raises(FinanceServiceError) as del_err:
        await service.delete_category(user, "tok", sys_cat_id)
    assert del_err.value.status_code == 403

    # 3. Dashboard analytics with Decimal precision
    rest.request.return_value = [
        _tx_row(user.id, tx_type="income", amount="1000.00", category="Salary", occurred_at="2026-12-01T10:00:00+00:00"),
        _tx_row(user.id, tx_type="expense", amount="250.50", category="Food", occurred_at="2026-12-05T10:00:00+00:00"),
        _tx_row(user.id, tx_type="expense", amount="149.50", category="Travel", occurred_at="2026-11-20T10:00:00+00:00"),
    ]
    dashboard = await service.get_dashboard(user, "tok")
    assert dashboard.total_income == Decimal("1000.00")
    assert dashboard.total_expenses == Decimal("400.00")
    assert dashboard.current_balance == Decimal("600.00")
    assert len(dashboard.monthly_summary) == 2
    assert dashboard.category_breakdown[0].category_name == "Food"
    assert dashboard.category_breakdown[0].amount == Decimal("250.50")

    # 4. Budget utilization calculation
    rest.request.side_effect = [
        [
            {
                "id": str(budget_id),
                "user_id": user.id,
                "name": "Dec Budget",
                "total_amount": "1000.00",
                "currency": "INR",
                "period_start": "2026-12-01",
                "period_end": "2026-12-31",
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
        ],
        [
            {
                "id": str(uuid4()),
                "user_id": user.id,
                "budget_id": str(budget_id),
                "category_name": "Food",
                "percentage": "50.00",
                "allocated_amount": "500.00",
            }
        ],
        [
            _tx_row(user.id, tx_type="expense", amount="250.00", category="Food", occurred_at="2026-12-05T10:00:00+00:00"),
            # Outside Dec period -> excluded from Dec budget utilization
            _tx_row(user.id, tx_type="expense", amount="100.00", category="Food", occurred_at="2026-11-15T10:00:00+00:00"),
        ],
    ]
    budgets = await service.list_budgets(user, "tok")
    assert len(budgets.items) == 1
    b = budgets.items[0]
    assert b.spent_amount == Decimal("250.00")
    assert b.remaining_amount == Decimal("750.00")
    assert b.percentage_used == Decimal("25.00")
    assert b.allocations[0].spent_amount == Decimal("250.00")
    assert b.allocations[0].percentage_used == Decimal("50.00")

    # 5. Goal progress calculation
    rest.request.side_effect = None
    rest.request.return_value = [
        {
            "id": str(uuid4()),
            "user_id": user.id,
            "title": "Laptop",
            "target_amount": "80000.00",
            "current_amount": "20000.00",
            "currency": "INR",
            "target_date": "2027-06-01",
            "status": "active",
            "created_at": now,
            "updated_at": now,
        }
    ]
    goals = await service.list_goals(user, "tok")
    assert goals.items[0].progress_percentage == Decimal("25.00")


def test_budget_validation_rejects_over_100_percent():
    with pytest.raises(ValueError):
        BudgetCreate(
            name="Invalid",
            total_amount=Decimal("1000"),
            allocations=[
                BudgetAllocationInput(category_name="A", percentage=Decimal("60")),
                BudgetAllocationInput(category_name="B", percentage=Decimal("50")),
            ],
        )


def test_finance_api_crud_and_pagination():
    app = create_app(Settings())
    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    app.dependency_overrides[get_authenticated_request] = lambda: AuthenticatedRequest(
        user=user, access_token="tok"
    )

    tx_id = uuid4()
    now = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
    mock_rest = AsyncMock()
    app.state.finance_service = FinanceService(Settings(), rest=mock_rest)
    client = TestClient(app)

    # Create transaction
    mock_rest.request.return_value = [
        _tx_row(user.id, tx_type="expense", amount="320.50", category="Food", occurred_at=now.isoformat())
    ]
    create_resp = client.post(
        "/api/v1/finance/transactions",
        json={
            "type": "expense",
            "amount": "320.50",
            "currency": "INR",
            "category_name": "Food",
            "occurred_at": now.isoformat(),
        },
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["amount"] == "320.50"

    # List with pagination
    mock_rest.request.return_value = [
        _tx_row(user.id, amount="100.00"),
        _tx_row(user.id, amount="200.00"),
        _tx_row(user.id, amount="300.00"),
    ]
    list_resp = client.get("/api/v1/finance/transactions?limit=2&offset=1")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 3
    assert len(list_resp.json()["items"]) == 2

    # 404 on missing transaction
    mock_rest.request.return_value = []
    assert client.get(f"/api/v1/finance/transactions/{tx_id}").status_code == 404

    # Delete transaction
    mock_rest.request.return_value = [{"id": str(tx_id)}]
    assert client.delete(f"/api/v1/finance/transactions/{tx_id}").status_code == 204


def test_budget_atomic_rpc_migration_is_security_invoker_and_restricted():
    from pathlib import Path

    sql = (
        Path(__file__).resolve().parents[2]
        / "infrastructure"
        / "database"
        / "migrations"
        / "202612260003_finance_budget_atomic_rpc.sql"
    ).read_text(encoding="utf-8").lower()
    assert "security invoker" in sql
    assert "set search_path = ''" in sql
    assert "revoke all on function public.create_finance_budget_with_allocations" in sql
    assert "to authenticated;" in sql


def test_all_19_finance_endpoints_and_edge_cases():
    app = create_app(Settings())
    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    app.dependency_overrides[get_authenticated_request] = lambda: AuthenticatedRequest(
        user=user, access_token="tok"
    )
    mock_rest = AsyncMock()
    app.state.finance_service = FinanceService(Settings(), rest=mock_rest)
    client = TestClient(app)

    now = "2026-12-10T10:00:00+00:00"
    cat_id = str(uuid4())
    tx_id = str(uuid4())
    budget_id = str(uuid4())
    goal_id = str(uuid4())

    # Dashboard
    mock_rest.request.return_value = [
        _tx_row(user.id, tx_type="income", amount="500.00", category="Salary"),
        _tx_row(user.id, tx_type="expense", amount="100.00", category="Food"),
        # Different currency should not be mixed into INR dashboard totals
        {**_tx_row(user.id, tx_type="expense", amount="999.00", category="Travel"), "currency": "USD"},
    ]
    dash_resp = client.get("/api/v1/finance/dashboard")
    assert dash_resp.status_code == 200
    assert dash_resp.json()["current_balance"] == "400.00"

    # Categories: list, create, update, delete
    mock_rest.request.return_value = [
        {"id": cat_id, "user_id": user.id, "name": "Snacks", "kind": "expense", "is_system": False, "created_at": now, "updated_at": now}
    ]
    assert client.get("/api/v1/finance/categories").status_code == 200
    assert client.post("/api/v1/finance/categories", json={"name": "Snacks", "kind": "expense"}).status_code == 201
    mock_rest.request.side_effect = [
        [{"id": cat_id, "user_id": user.id, "name": "Snacks", "kind": "expense", "is_system": False, "created_at": now, "updated_at": now}],
        [{"id": cat_id, "user_id": user.id, "name": "Dining", "kind": "expense", "is_system": False, "created_at": now, "updated_at": now}],
    ]
    assert client.patch(f"/api/v1/finance/categories/{cat_id}", json={"name": "Dining"}).status_code == 200
    mock_rest.request.side_effect = [
        [{"id": cat_id, "user_id": user.id, "name": "Dining", "kind": "expense", "is_system": False, "created_at": now, "updated_at": now}],
        [{"id": cat_id}],
    ]
    assert client.delete(f"/api/v1/finance/categories/{cat_id}").status_code == 204
    mock_rest.request.side_effect = None

    # Transactions: get by id, update
    mock_rest.request.return_value = [_tx_row(user.id, amount="120.00")]
    assert client.get(f"/api/v1/finance/transactions/{tx_id}").status_code == 200
    mock_rest.request.side_effect = [
        [_tx_row(user.id, amount="120.00")],
        [_tx_row(user.id, amount="150.00")],
    ]
    upd_tx = client.patch(f"/api/v1/finance/transactions/{tx_id}", json={"amount": "150.00"})
    assert upd_tx.status_code == 200
    assert upd_tx.json()["amount"] == "150.00"
    mock_rest.request.side_effect = None

    # Budgets: create, list, get, update (including partial-date validation), delete
    budget_row = {
        "id": budget_id,
        "user_id": user.id,
        "name": "Dec Budget",
        "total_amount": "1000.00",
        "currency": "INR",
        "period_start": "2026-12-01",
        "period_end": "2026-12-31",
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    mock_rest.request.side_effect = [
        {**budget_row, "allocations": []},
        [],
    ]
    assert client.post(
        "/api/v1/finance/budgets",
        json={"name": "Dec Budget", "total_amount": "1000.00", "allocations": []},
    ).status_code == 201

    mock_rest.request.side_effect = [[budget_row], [], []]
    assert client.get(f"/api/v1/finance/budgets/{budget_id}").status_code == 200

    # Partial-date update where period_end < existing period_start must fail with 400
    mock_rest.request.side_effect = [[budget_row], [], []]
    bad_budget_upd = client.patch(
        f"/api/v1/finance/budgets/{budget_id}",
        json={"period_end": "2026-11-01"},
    )
    assert bad_budget_upd.status_code == 400

    mock_rest.request.side_effect = [[budget_row], [], [], None, [budget_row], [], []]
    assert client.patch(f"/api/v1/finance/budgets/{budget_id}", json={"name": "Updated"}).status_code == 200
    mock_rest.request.side_effect = None
    mock_rest.request.return_value = [{"id": budget_id}]
    assert client.delete(f"/api/v1/finance/budgets/{budget_id}").status_code == 204

    # Goals: create, get, update, delete
    goal_row = {
        "id": goal_id,
        "user_id": user.id,
        "title": "Trip",
        "target_amount": "10000.00",
        "current_amount": "2500.00",
        "currency": "INR",
        "target_date": "2027-01-01",
        "status": "active",
        "created_at": now,
        "updated_at": now,
    }
    mock_rest.request.return_value = [goal_row]
    assert client.post("/api/v1/finance/goals", json={"title": "Trip", "target_amount": "10000.00"}).status_code == 201
    assert client.get(f"/api/v1/finance/goals/{goal_id}").status_code == 200
    mock_rest.request.side_effect = [[goal_row], [{**goal_row, "current_amount": "5000.00"}]]
    upd_goal = client.patch(f"/api/v1/finance/goals/{goal_id}", json={"current_amount": "5000.00"})
    assert upd_goal.status_code == 200
    assert upd_goal.json()["progress_percentage"] == "50.00"
    mock_rest.request.side_effect = None
    mock_rest.request.return_value = [{"id": goal_id}]
    assert client.delete(f"/api/v1/finance/goals/{goal_id}").status_code == 204


def test_bill_extract_endpoint():
    import fitz

    app = create_app(Settings())
    unauth_client = TestClient(app)
    assert (
        unauth_client.post(
            "/api/v1/finance/bills/extract",
            files={"file": ("receipt.txt", b"Total 10", "text/plain")},
        ).status_code
        == 401
    )

    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    app.dependency_overrides[get_authenticated_request] = lambda: AuthenticatedRequest(
        user=user, access_token="tok"
    )
    client = TestClient(app)

    # TXT bill extraction succeeds
    txt_resp = client.post(
        "/api/v1/finance/bills/extract",
        files={"file": ("receipt.txt", b"Fresh Mart\nGRAND TOTAL Rs. 450.00\n2026-12-20", "text/plain")},
    )
    assert txt_resp.status_code == 200
    assert "450.00" in txt_resp.json()["extracted_text"]

    # Valid PDF bill extraction succeeds
    pdf_doc = fitz.open()
    page = pdf_doc.new_page()
    page.insert_text((72, 72), "Electric Bill\nAmount Payable: Rs. 1250.00")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()
    pdf_resp = client.post(
        "/api/v1/finance/bills/extract",
        files={"file": ("bill.pdf", pdf_bytes, "application/pdf")},
    )
    assert pdf_resp.status_code == 200
    assert "1250.00" in pdf_resp.json()["extracted_text"]

    # Empty, oversized, malformed PDF, binary TXT, and image OCR rejection
    assert (
        client.post(
            "/api/v1/finance/bills/extract",
            files={"file": ("empty.txt", b"", "text/plain")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/finance/bills/extract",
            files={"file": ("huge.txt", b"a" * (10 * 1024 * 1024 + 5), "text/plain")},
        ).status_code
        == 413
    )
    assert (
        client.post(
            "/api/v1/finance/bills/extract",
            files={"file": ("bad.pdf", b"%PDF-corrupt", "application/pdf")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/finance/bills/extract",
            files={"file": ("bin.txt", b"abc\x00def", "text/plain")},
        ).status_code
        == 400
    )
    img_resp = client.post(
        "/api/v1/finance/bills/extract",
        files={"file": ("receipt.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert img_resp.status_code == 422


@pytest.mark.anyio
async def test_transaction_search_and_monthly_needs_wants_savings_budget_deduction():
    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    budget_id = uuid4()
    now = "2027-01-01T00:00:00+00:00"
    rest = AsyncMock()
    service = FinanceService(Settings(), rest=rest)

    # 1. Case-insensitive partial search across category_name and description
    rest.request.return_value = [
        {**_tx_row(user.id, tx_type="expense", amount="120.00", category="Food"), "description": "Lunch at cafe"},
        {**_tx_row(user.id, tx_type="expense", amount="80.00", category="Travel"), "description": "Metro ticket"},
    ]
    by_cat = await service.list_transactions(user, "tok", category_name="food")
    assert by_cat.total == 1
    assert by_cat.items[0].category_name == "Food"

    by_desc = await service.list_transactions(user, "tok", search="metro")
    assert by_desc.total == 1
    assert by_desc.items[0].category_name == "Travel"

    # 2. Monthly budget (2027-01-01 to 2027-01-31): Needs, Wants, and Savings reflection
    rest.request.side_effect = [
        [
            {
                "id": str(budget_id),
                "user_id": user.id,
                "name": "Jan 2027 Plan",
                "total_amount": "2000.00",
                "currency": "INR",
                "period_start": "2027-01-01",
                "period_end": "2027-01-31",
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
        ],
        [
            {"id": str(uuid4()), "user_id": user.id, "budget_id": str(budget_id), "category_name": "Needs", "percentage": "50.00", "allocated_amount": "1000.00"},
            {"id": str(uuid4()), "user_id": user.id, "budget_id": str(budget_id), "category_name": "Wants", "percentage": "30.00", "allocated_amount": "600.00"},
            {"id": str(uuid4()), "user_id": user.id, "budget_id": str(budget_id), "category_name": "Savings", "percentage": "20.00", "allocated_amount": "400.00"},
        ],
        [
            _tx_row(user.id, tx_type="income", amount="2000.00", category="Salary", occurred_at="2027-01-02T10:00:00+00:00"),
            _tx_row(user.id, tx_type="expense", amount="300.00", category="Food", occurred_at="2027-01-10T10:00:00+00:00"),
            _tx_row(user.id, tx_type="expense", amount="200.00", category="Shopping", occurred_at="2027-01-15T10:00:00+00:00"),
            # Outside Jan 2027 -> must NOT deduct from Jan budget
            _tx_row(user.id, tx_type="expense", amount="999.00", category="Food", occurred_at="2027-02-01T10:00:00+00:00"),
        ],
    ]
    budgets = await service.list_budgets(user, "tok")
    jan = budgets.items[0]
    assert jan.spent_amount == Decimal("500.00")
    assert jan.remaining_amount == Decimal("1500.00")
    by_alloc = {a.category_name: a for a in jan.allocations}
    assert by_alloc["Needs"].spent_amount == Decimal("300.00")
    assert by_alloc["Needs"].remaining_amount == Decimal("700.00")
    assert by_alloc["Wants"].spent_amount == Decimal("200.00")
    assert by_alloc["Wants"].remaining_amount == Decimal("400.00")
    # Remaining income (2000 - 500 = 1500) reflected in Savings
    assert by_alloc["Savings"].spent_amount == Decimal("1500.00")


@pytest.mark.anyio
async def test_budget_alerts_needs_wants_exceed_and_savings_shortfall():
    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    budget_id = uuid4()
    now = "2027-01-01T00:00:00+00:00"
    rest = AsyncMock()
    service = FinanceService(Settings(), rest=rest)

    rest.request.side_effect = [
        [
            {
                "id": str(budget_id),
                "user_id": user.id,
                "name": "Jan 2027 Plan",
                "total_amount": "2000.00",
                "currency": "INR",
                "period_start": "2027-01-01",
                "period_end": "2027-01-31",
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
        ],
        [
            {"id": str(uuid4()), "user_id": user.id, "budget_id": str(budget_id), "category_name": "Needs", "percentage": "50.00", "allocated_amount": "1000.00"},
            {"id": str(uuid4()), "user_id": user.id, "budget_id": str(budget_id), "category_name": "Wants", "percentage": "30.00", "allocated_amount": "600.00"},
            {"id": str(uuid4()), "user_id": user.id, "budget_id": str(budget_id), "category_name": "Savings", "percentage": "20.00", "allocated_amount": "400.00"},
        ],
        [
            _tx_row(user.id, tx_type="income", amount="2000.00", category="Salary", occurred_at="2027-01-02T10:00:00+00:00"),
            _tx_row(user.id, tx_type="expense", amount="1150.00", category="Groceries", occurred_at="2027-01-10T10:00:00+00:00"),
            _tx_row(user.id, tx_type="expense", amount="500.00", category="Shopping", occurred_at="2027-01-15T10:00:00+00:00"),
        ],
    ]
    alerts_res = await service.get_budget_alerts(user, "tok")
    by_cat = {a.category_name: a for a in alerts_res.items}
    assert by_cat["Needs"].alert_type == "budget_exceeded"
    assert by_cat["Needs"].severity == "critical"
    assert by_cat["Needs"].difference_amount == Decimal("150.00")
    assert by_cat["Wants"].alert_type == "budget_warning"
    assert by_cat["Wants"].severity == "warning"
    # Income 2000 - spent 1650 = 350 retained < 400 planned savings
    assert by_cat["Savings"].alert_type == "savings_shortfall"
    assert by_cat["Savings"].actual_amount == Decimal("350.00")
    assert by_cat["Savings"].difference_amount == Decimal("50.00")

    # Verify /api/v1/finance/alerts endpoint
    from fastapi import FastAPI
    from app.api.v1.finance import router as finance_router

    mock_service = AsyncMock()
    mock_service.get_budget_alerts.return_value = alerts_res
    app = FastAPI()
    app.include_router(finance_router, prefix="/api/v1/finance")
    app.state.finance_service = mock_service
    app.dependency_overrides[get_authenticated_request] = lambda: AuthenticatedRequest(
        user=user, access_token="tok"
    )
    client = TestClient(app)
    resp = client.get("/api/v1/finance/alerts")
    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 3


def test_nl_transaction_parser_and_finance_query_detection():
    from app.modules.finance.nl_parser import is_finance_query, parse_transaction_intent

    draft = parse_transaction_intent(
        "I spent ₹240 on metro",
        available_categories=["Food", "Transport", "Utilities"],
    )
    assert draft is not None
    assert draft.type == "expense"
    assert draft.amount == "240.00"
    assert draft.currency == "INR"
    assert draft.category_name == "Transport"
    assert draft.description == "metro"

    income_draft = parse_transaction_intent("Earned 5000 from freelance client")
    assert income_draft is not None
    assert income_draft.type == "income"
    assert income_draft.amount == "5000.00"
    assert income_draft.category_name == "Freelance"

    # Questions must NOT trigger transaction creation drafts
    assert parse_transaction_intent("How much did I spend on food?") is None
    assert parse_transaction_intent("Should I spend 500 on shoes?") is None
    assert is_finance_query("How much did I spend on food?") is True
    assert is_finance_query("What is my current balance?") is True


@pytest.mark.anyio
async def test_finance_aware_assistant_drafts_transaction_and_reads_finance_context():
    from app.modules.conversations.conversation_service import ConversationService
    from app.schemas.finance import CategoryListResponse, FinanceAlertsResponse

    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    conv_id = uuid4()
    req_id = uuid4()
    now = "2027-01-01T00:00:00+00:00"

    rest = AsyncMock()
    rest.request.side_effect = [
        [{"id": str(conv_id), "user_id": user.id, "title": "Finance chat", "created_at": now, "updated_at": now}],
        [],
        [],
    ]
    service_role_client = AsyncMock()
    service_role_client.append_conversation_exchange.return_value = [
        {
            "id": str(uuid4()),
            "user_id": user.id,
            "conversation_id": str(conv_id),
            "role": "user",
            "content": "I spent ₹240 on metro",
            "metadata": {},
            "created_at": now,
        },
        {
            "id": str(uuid4()),
            "user_id": user.id,
            "conversation_id": str(conv_id),
            "role": "assistant",
            "content": "I've drafted a expense of INR 240.00 for metro (Transport). Please review and confirm below to save it.",
            "metadata": {
                "sources": [],
                "retrieval": {
                    "result_count": 0,
                    "context_source_count": 0,
                    "top_k": 5,
                    "similarity_threshold": 0.3,
                    "sufficient_evidence": True,
                    "retrieval_mode": "hybrid",
                    "query_intent": "finance_log_draft",
                    "ambiguity_detected": False,
                },
                "proposed_transaction": {
                    "type": "expense",
                    "amount": "240.00",
                    "currency": "INR",
                    "category_name": "Transport",
                    "description": "metro",
                    "occurred_at": now,
                },
            },
            "created_at": now,
        },
    ]

    finance_service = AsyncMock()
    finance_service.list_categories.return_value = CategoryListResponse(items=[])
    finance_service.get_budget_alerts.return_value = FinanceAlertsResponse(items=[])

    provider = AsyncMock()
    model_manager = AsyncMock()
    svc = ConversationService(
        Settings(),
        model_manager,
        provider,
        rest=rest,
        service_role_client=service_role_client,
        finance_service=finance_service,
    )

    _, assistant_msg, _, _ = await svc.send_message(
        user,
        "tok",
        conv_id,
        req_id,
        "I spent ₹240 on metro",
    )
    assert assistant_msg.metadata.proposed_transaction is not None
    assert assistant_msg.metadata.proposed_transaction.amount == "240.00"
    assert assistant_msg.metadata.proposed_transaction.category_name == "Transport"
    # Never auto-creates transaction without explicit user confirmation
    finance_service.create_transaction.assert_not_called()


@pytest.mark.anyio
async def test_answer_generation_allows_finance_context_with_nonempty_sources_and_empty_source_ids():
    from app.rag.context_assembly import ContextSource
    from app.rag.generation.answer_service import AnswerGenerationService

    provider = AsyncMock()
    provider.complete.side_effect = [
        '{"answer":"Your current balance is INR 1500.00.","sufficient_evidence":true,"source_ids":[]}',
        '{"answer":"Your current balance is INR 1500.00.","sufficient_evidence":true,"source_ids":["personal_finance_context"]}',
    ]
    svc = AnswerGenerationService(provider)
    dummy_source = ContextSource(
        source_id="source_1",
        document_id=uuid4(),
        document_title="Notes.txt",
        page_number=1,
        page_numbers=[1],
        chunk_id=uuid4(),
        content="Unrelated document chunk",
    )
    finance_ctx = {"dashboard": {"balance": "1500.00", "currency": "INR"}}

    ans1, cited1 = await svc.generate(
        "What is my balance?",
        [],
        [dummy_source],
        finance_context=finance_ctx,
    )
    assert ans1.sufficient_evidence is True
    assert cited1 == []

    ans2, cited2 = await svc.generate(
        "What is my balance?",
        [],
        [dummy_source],
        finance_context=finance_ctx,
    )
    assert ans2.sufficient_evidence is True
    assert ans2.source_ids == []
    assert cited2 == []


@pytest.mark.anyio
async def test_csv_statement_parser_and_import_deduplication():
    from fastapi import FastAPI
    from app.api.v1.finance import router as finance_router
    from app.modules.finance.csv_importer import parse_csv_statement
    from app.schemas.finance import CsvImportRequest

    csv_text = (
        "Txn Date,Narration,Debit,Credit,Reference\n"
        "15/01/2026,UPI/SWIGGY/12345,240.00,,UTR1001\n"
        "16/01/2026,ACME CORP SALARY,,50000.00,UTR1002\n"
        "17/01/2026,UPI/ZEPTO GROCERIES,1250.50,,UTR1003\n"
    )
    parsed = parse_csv_statement(csv_text)
    assert parsed.total_rows == 3
    assert len(parsed.rows) == 3
    assert parsed.rows[0].tx_type == "expense"
    assert parsed.rows[0].category_name == "Food"
    assert parsed.rows[1].tx_type == "income"
    assert parsed.rows[1].category_name == "Salary"
    assert parsed.rows[2].category_name == "Groceries"

    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    job_id = uuid4()
    rest = AsyncMock()
    service = FinanceService(Settings(), rest=rest)

    # 1. Dry run with 1 pre-existing duplicate key
    rest.request.side_effect = [
        [{"source_record_key": parsed.rows[0].source_record_key}],
    ]
    dry_res = await service.import_csv_statement(
        user,
        "tok",
        CsvImportRequest(csv_content=csv_text, currency="INR", dry_run=True),
    )
    assert dry_res.status == "dry_run"
    assert dry_res.valid_rows == 3
    assert dry_res.skipped_duplicates == 1
    assert dry_res.imported_rows == 0
    assert dry_res.total_income == Decimal("50000.00")
    assert dry_res.total_expense == Decimal("1250.50")

    # 2. Live import skips duplicate and inserts 2 new rows
    rest.request.side_effect = [
        [{"source_record_key": parsed.rows[0].source_record_key}],  # existing keys
        [{"id": str(job_id)}],  # create job
        [],  # list_categories
        None,  # batch insert transactions
        None,  # update job completed
    ]
    live_res = await service.import_csv_statement(
        user,
        "tok",
        CsvImportRequest(csv_content=csv_text, currency="INR", dry_run=False),
    )
    assert live_res.status == "completed"
    assert live_res.job_id == job_id
    assert live_res.imported_rows == 2
    assert live_res.skipped_duplicates == 1

    # 3. API endpoint test
    mock_service = AsyncMock()
    mock_service.import_csv_statement.return_value = live_res
    app = FastAPI()
    app.include_router(finance_router, prefix="/api/v1/finance")
    app.state.finance_service = mock_service
    app.dependency_overrides[get_authenticated_request] = lambda: AuthenticatedRequest(
        user=user, access_token="tok"
    )
    client = TestClient(app)
    resp = client.post(
        "/api/v1/finance/import/csv",
        json={"csv_content": csv_text, "currency": "INR", "dry_run": False},
    )
    assert resp.status_code == 200
    assert resp.json()["imported_rows"] == 2


@pytest.mark.anyio
async def test_pdf_statement_parser_and_import_endpoint():
    import fitz
    from fastapi import FastAPI
    from app.api.v1.finance import router as finance_router
    from app.modules.finance.csv_importer import parse_pdf_statement_bytes

    pdf_doc = fitz.open()
    page = pdf_doc.new_page()
    page.insert_text(
        (40, 60),
        "HDFC BANK STATEMENT\n"
        "Date Narration Amount Balance\n"
        "15/01/2026 UPI/SWIGGY FOOD 240.00 DR 10,000.00\n"
        "16/01/2026 ACME SALARY CREDIT 50,000.00 CR 60,000.00\n"
        "17/01/2026 UPI/ZEPTO MART 1,250.50 58,749.50\n",
    )
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    parsed = parse_pdf_statement_bytes(pdf_bytes, default_currency="INR")
    assert len(parsed.rows) == 3
    assert parsed.rows[0].tx_type == "expense"
    assert parsed.rows[0].amount == Decimal("240.00")
    assert parsed.rows[0].category_name == "Food"
    assert parsed.rows[1].tx_type == "income"
    assert parsed.rows[1].amount == Decimal("50000.00")
    assert parsed.rows[1].category_name == "Salary"
    # Running balance dropped from 60000.00 to 58749.50 -> inferred expense
    assert parsed.rows[2].tx_type == "expense"
    assert parsed.rows[2].category_name == "Groceries"

    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    job_id = uuid4()
    rest = AsyncMock()
    rest.request.side_effect = [
        [],  # existing keys
        [{"id": str(job_id)}],  # import job
        [],  # list_categories
        None,  # insert transactions
        None,  # update job
    ]
    service = FinanceService(Settings(), rest=rest)
    app = FastAPI()
    app.include_router(finance_router, prefix="/api/v1/finance")
    app.state.finance_service = service
    app.dependency_overrides[get_authenticated_request] = lambda: AuthenticatedRequest(
        user=user, access_token="tok"
    )
    client = TestClient(app)
    resp = client.post(
        "/api/v1/finance/import/pdf",
        data={"currency": "INR", "dry_run": "false"},
        files={"file": ("statement_2026.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200
    assert resp.json()["imported_rows"] == 3


def test_pdf_statement_skips_brought_forward_and_detects_neft_cr_and_credit_interest():
    import fitz
    from app.modules.finance.csv_importer import parse_pdf_statement_bytes

    pdf_doc = fitz.open()
    page = pdf_doc.new_page()
    page.insert_text(
        (40, 60),
        "30-NOV-2025 B/F 18,750.76\n"
        "01-JAN-2026 31-DEC-2025 Credit Interest Capitalised 99.00 18,849.76\n"
        "30-MAY-2026 NEFT CR-IDIB000N174-Rajesh 90,000.00 111,000.00\n",
    )
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    parsed = parse_pdf_statement_bytes(pdf_bytes, default_currency="INR")
    assert len(parsed.rows) == 2
    assert parsed.rows[0].tx_type == "income"
    assert parsed.rows[0].amount == Decimal("99.00")
    assert parsed.rows[1].tx_type == "income"
    assert parsed.rows[1].amount == Decimal("90000.00")
