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
