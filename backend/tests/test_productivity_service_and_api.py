from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.productivity import router as productivity_router
from app.core.config import Settings
from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.core.security import VerifiedUser
from app.modules.productivity.productivity_service import ProductivityService
from app.modules.productivity.task_extractor import extract_tasks_from_text
from app.schemas.finance import FinanceAlert, FinanceAlertsResponse
from app.schemas.productivity import TaskCreate


def _task_row(
    user_id: str,
    *,
    title: str = "Pay electricity bill",
    status: str = "todo",
    priority: str = "high",
    category: str = "bill_reminder",
    due_date: str | None = None,
    amount: str | None = "1250.00",
    currency: str | None = "INR",
) -> dict:
    now = "2027-01-01T00:00:00+00:00"
    return {
        "id": str(uuid4()),
        "user_id": user_id,
        "title": title,
        "notes": None,
        "status": status,
        "priority": priority,
        "category": category,
        "due_date": due_date,
        "source_type": "manual",
        "source_document_id": None,
        "source_excerpt": None,
        "amount": amount,
        "currency": currency,
        "completed_at": now if status == "done" else None,
        "created_at": now,
        "updated_at": now,
    }


def test_task_extractor_parses_bill_due_dates_and_action_items():
    text = (
        "Purpose\n"
        "clear dates, amounts, priorities and action items.\n"
        "• One project task with an owner and deadline\n"
        "Bill number: NES-EL-260127 Billing period: 01 Dec 2026 – 31 Dec 2026\n"
        "Invoice date: 29 December 2026\n"
        "Payment due date: 08 January 2027\n"
        "| ID | Action item | Owner | Deadline | Priority |\n"
        "Amount Payable: Rs. 1,250.00 due by 2027-01-20\n"
        "Reminder: Please pay the total amount ofI1,390.00 on or before 08 January 2027.\n"
        "Action item: Complete broadband payment by 05 January 2027. Priority: Medium.\n"
        "| ACT-01 | Verify document upload and text extraction. | Engineering | 02 Jan 2027 | High |\n"
        "Follow-up: The QA lead must circulate a short test summary no later than 08 January\n"
        "2027.\n"
        "TODO: Submit semester registration form before 25 Jan 2027\n"
    )
    items = extract_tasks_from_text(text, document_title="Jan Bills")
    assert len(items) == 6
    assert items[0].category == "bill_reminder"
    assert items[0].due_date == date(2027, 1, 20)
    assert items[0].amount == Decimal("1250.00")
    assert items[0].currency == "INR"
    assert items[1].amount == Decimal("1390.00")
    assert items[1].currency == "INR"
    assert items[1].due_date == date(2027, 1, 8)
    assert items[2].priority == "medium"
    assert items[3].title.startswith("ACT-01")
    assert items[3].due_date == date(2027, 1, 2)
    assert items[4].due_date == date(2027, 1, 8)
    assert items[5].category == "document_action"
    assert items[5].due_date == date(2027, 1, 25)


@pytest.mark.anyio
async def test_productivity_service_crud_extract_and_today_briefing():
    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    today = date.today()
    yesterday = (today - timedelta(days=1)).isoformat()
    doc_id = uuid4()

    rest = AsyncMock()
    finance_service = AsyncMock()
    memory_service = AsyncMock()

    finance_service.get_budget_alerts.return_value = FinanceAlertsResponse(
        items=[
            FinanceAlert(
                id="b1:wants:budget_exceeded",
                budget_id=uuid4(),
                budget_name="Monthly",
                category_name="Wants",
                alert_type="budget_exceeded",
                severity="critical",
                currency="INR",
                allocated_amount=Decimal("1000.00"),
                actual_amount=Decimal("1500.00"),
                difference_amount=Decimal("500.00"),
                percentage_used=Decimal("150.00"),
                message="Wants exceeded.",
            )
        ]
    )
    mem_res = AsyncMock()
    mem_res.total = 3
    memory_service.list_memories.return_value = mem_res

    service = ProductivityService(
        Settings(),
        rest=rest,
        finance_service=finance_service,
        memory_service=memory_service,
    )

    # Create task
    rest.request.return_value = [_task_row(user.id, due_date=today.isoformat())]
    created = await service.create_task(
        user,
        "tok",
        TaskCreate(title="Pay electricity bill", category="bill_reminder", due_date=today),
    )
    assert created.title == "Pay electricity bill"

    # Extract from document
    rest.request.side_effect = [
        [{"id": str(doc_id), "filename": "Utility Bill"}],
        [{"content": "Amount due Rs. 850.00 due by 2027-02-05", "chunk_index": 0}],
        [],  # existing tasks
        [_task_row(user.id, title="Utility Bill: Amount due Rs. 850.00 due by 2027-02-05", due_date="2027-02-05", amount="850.00")],
    ]
    extracted = await service.extract_tasks_from_document(user, "tok", doc_id)
    assert extracted.extracted_count == 1
    assert extracted.items[0].amount == Decimal("850.00")

    # Today's Briefing
    rest.request.side_effect = [
        [
            _task_row(user.id, title="Overdue bill", due_date=yesterday),
            _task_row(user.id, title="Due today", due_date=today.isoformat()),
        ]
    ]
    briefing = await service.get_today_briefing(user, "tok")
    assert briefing.pending_memory_reviews == 3
    assert briefing.budget_alerts_count == 1
    assert len(briefing.overdue_tasks) == 1
    assert len(briefing.due_today_tasks) == 1
    assert "overdue" in briefing.summary_line.casefold()


def test_productivity_api_endpoints():
    user = VerifiedUser(id=str(uuid4()), email="user@example.com")
    mock_service = AsyncMock()
    task = _task_row(user.id)

    from app.schemas.productivity import (
        TaskListResponse,
        TaskResponse,
        TodayBriefingResponse,
    )

    mock_service.list_tasks.return_value = TaskListResponse(
        items=[TaskResponse.model_validate(task)],
        total=1,
    )
    mock_service.create_task.return_value = TaskResponse.model_validate(task)
    mock_service.update_task.return_value = TaskResponse.model_validate({**task, "status": "done"})
    mock_service.delete_task.return_value = True
    mock_service.get_today_briefing.return_value = TodayBriefingResponse(
        date=date.today(),
        pending_memory_reviews=2,
        budget_alerts_count=1,
        budget_alerts=[],
        due_today_tasks=[],
        overdue_tasks=[],
        upcoming_tasks=[],
        open_tasks_count=1,
        summary_line="Today's focus: 1 budget/savings alert, 2 memory reviews.",
    )

    app = FastAPI()
    app.include_router(productivity_router, prefix="/api/v1/productivity")
    app.state.productivity_service = mock_service
    app.dependency_overrides[get_authenticated_request] = lambda: AuthenticatedRequest(
        user=user, access_token="tok"
    )
    client = TestClient(app)

    assert client.get("/api/v1/productivity/briefing").status_code == 200
    assert client.get("/api/v1/productivity/tasks").json()["total"] == 1
    assert client.post("/api/v1/productivity/tasks", json={"title": "Test task"}).status_code == 201
    assert client.patch(f"/api/v1/productivity/tasks/{task['id']}", json={"status": "done"}).json()["status"] == "done"
    assert client.delete(f"/api/v1/productivity/tasks/{task['id']}").status_code == 204
