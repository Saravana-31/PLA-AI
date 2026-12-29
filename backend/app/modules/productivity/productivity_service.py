from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.modules.productivity.task_extractor import extract_tasks_from_text
from app.schemas.finance import FinanceAlert
from app.schemas.productivity import (
    DocumentExtractTasksResponse,
    TaskCategory,
    TaskCreate,
    TaskListResponse,
    TaskResponse,
    TaskStatus,
    TaskUpdate,
    TodayBriefingResponse,
)
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService

TASK_COLUMNS = (
    "id,user_id,title,notes,status,priority,category,due_date,"
    "source_type,source_document_id,source_excerpt,amount,currency,"
    "completed_at,created_at,updated_at"
)


class ProductivityServiceError(Exception):
    def __init__(self, message: str, status_code: int = 500) -> None:
        self.status_code = status_code
        super().__init__(message)


class ProductivityService:
    def __init__(
        self,
        settings: Settings,
        *,
        rest: SupabaseRestService | None = None,
        finance_service: Any | None = None,
        memory_service: Any | None = None,
    ) -> None:
        self._settings = settings
        self._rest = rest or SupabaseRestService(settings)
        self._finance = finance_service
        self._memory = memory_service

    async def list_tasks(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        status: TaskStatus | None = None,
        category: TaskCategory | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> TaskListResponse:
        params: dict[str, str] = {
            "select": TASK_COLUMNS,
            "user_id": f"eq.{user.id}",
            "order": "due_date.asc.nullslast,created_at.desc",
        }
        if status:
            params["status"] = f"eq.{status}"
        if category:
            params["category"] = f"eq.{category}"
        rows = await self._request(
            "GET",
            "/rest/v1/productivity_tasks",
            user,
            access_token,
            params=params,
        )
        all_tasks = [self._to_task(row) for row in (rows if isinstance(rows, list) else [])]
        return TaskListResponse(
            items=all_tasks[offset : offset + limit],
            total=len(all_tasks),
        )

    async def create_task(
        self,
        user: VerifiedUser,
        access_token: str,
        payload: TaskCreate,
    ) -> TaskResponse:
        body: dict[str, Any] = {
            "user_id": user.id,
            "title": payload.title.strip(),
            "notes": payload.notes.strip() if payload.notes else None,
            "status": payload.status,
            "priority": payload.priority,
            "category": payload.category,
            "due_date": payload.due_date.isoformat() if payload.due_date else None,
            "source_type": payload.source_type,
            "source_document_id": (
                str(payload.source_document_id) if payload.source_document_id else None
            ),
            "source_excerpt": payload.source_excerpt,
            "amount": str(payload.amount.quantize(Decimal("0.01"))) if payload.amount is not None else None,
            "currency": payload.currency.strip().upper() if payload.currency else None,
            "completed_at": (
                datetime.now(timezone.utc).isoformat() if payload.status == "done" else None
            ),
        }
        rows = await self._request(
            "POST",
            "/rest/v1/productivity_tasks",
            user,
            access_token,
            json=body,
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            raise ProductivityServiceError("Task could not be created.", 500)
        return self._to_task(rows[0])

    async def update_task(
        self,
        user: VerifiedUser,
        access_token: str,
        task_id: UUID,
        payload: TaskUpdate,
    ) -> TaskResponse | None:
        updates: dict[str, Any] = {}
        if payload.title is not None:
            updates["title"] = payload.title.strip()
        if payload.notes is not None:
            updates["notes"] = payload.notes.strip() or None
        if payload.status is not None:
            updates["status"] = payload.status
            updates["completed_at"] = (
                datetime.now(timezone.utc).isoformat() if payload.status == "done" else None
            )
        if payload.priority is not None:
            updates["priority"] = payload.priority
        if payload.category is not None:
            updates["category"] = payload.category
        if payload.due_date is not None:
            updates["due_date"] = payload.due_date.isoformat()

        if not updates:
            rows = await self._request(
                "GET",
                "/rest/v1/productivity_tasks",
                user,
                access_token,
                params={"select": TASK_COLUMNS, "id": f"eq.{task_id}", "user_id": f"eq.{user.id}"},
            )
            if not isinstance(rows, list) or not rows:
                return None
            return self._to_task(rows[0])

        rows = await self._request(
            "PATCH",
            "/rest/v1/productivity_tasks",
            user,
            access_token,
            params={"id": f"eq.{task_id}", "user_id": f"eq.{user.id}"},
            json=updates,
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            return None
        return self._to_task(rows[0])

    async def delete_task(
        self,
        user: VerifiedUser,
        access_token: str,
        task_id: UUID,
    ) -> bool:
        rows = await self._request(
            "DELETE",
            "/rest/v1/productivity_tasks",
            user,
            access_token,
            params={"id": f"eq.{task_id}", "user_id": f"eq.{user.id}"},
            prefer="return=representation",
        )
        return isinstance(rows, list) and len(rows) > 0

    async def extract_tasks_from_document(
        self,
        user: VerifiedUser,
        access_token: str,
        document_id: UUID,
    ) -> DocumentExtractTasksResponse:
        docs = await self._request(
            "GET",
            "/rest/v1/documents",
            user,
            access_token,
            params={
                "select": "id,filename",
                "id": f"eq.{document_id}",
                "user_id": f"eq.{user.id}",
            },
        )
        if not isinstance(docs, list) or not docs:
            raise ProductivityServiceError("Document was not found.", 404)
        doc_title = str(docs[0].get("filename") or "Document")

        chunks = await self._request(
            "GET",
            "/rest/v1/document_chunks",
            user,
            access_token,
            params={
                "select": "content,chunk_index",
                "document_id": f"eq.{document_id}",
                "user_id": f"eq.{user.id}",
                "order": "chunk_index.asc",
                "limit": "40",
            },
        )
        combined_text = "\n".join(
            str(chunk.get("content") or "")
            for chunk in (chunks if isinstance(chunks, list) else [])
        )
        drafts = extract_tasks_from_text(combined_text, document_title=doc_title)
        if not drafts:
            return DocumentExtractTasksResponse(
                document_id=document_id,
                document_title=doc_title,
                extracted_count=0,
                items=[],
            )

        existing_res = await self.list_tasks(user, access_token, limit=200)
        existing_keys = {
            (
                t.title.casefold(),
                t.due_date,
                t.source_document_id,
            )
            for t in existing_res.items
        }

        created: list[TaskResponse] = []
        for draft in drafts:
            key = (draft.title.casefold(), draft.due_date, document_id)
            if key in existing_keys:
                continue
            task = await self.create_task(
                user,
                access_token,
                TaskCreate(
                    title=draft.title,
                    category=draft.category,
                    priority=draft.priority,
                    due_date=draft.due_date,
                    source_type="document",
                    source_document_id=document_id,
                    source_excerpt=draft.source_excerpt,
                    amount=draft.amount,
                    currency=draft.currency,
                ),
            )
            created.append(task)
            existing_keys.add(key)

        return DocumentExtractTasksResponse(
            document_id=document_id,
            document_title=doc_title,
            extracted_count=len(created),
            items=created,
        )

    async def get_today_briefing(
        self,
        user: VerifiedUser,
        access_token: str,
    ) -> TodayBriefingResponse:
        today = date.today()
        upcoming_cutoff = today + timedelta(days=7)

        tasks_res = await self.list_tasks(user, access_token, limit=200)
        open_tasks = [t for t in tasks_res.items if t.status in {"todo", "in_progress"}]
        due_today = [t for t in open_tasks if t.due_date == today]
        overdue = [t for t in open_tasks if t.due_date is not None and t.due_date < today]
        upcoming = [
            t
            for t in open_tasks
            if t.due_date is not None and today < t.due_date <= upcoming_cutoff
        ]

        pending_memories = 0
        if self._memory is not None:
            try:
                mem_res = await self._memory.list_memories(
                    user,
                    access_token,
                    verification_status="pending_review",
                    limit=1,
                )
                pending_memories = int(getattr(mem_res, "total", 0) or 0)
            except Exception:
                pending_memories = 0

        budget_alerts: list[FinanceAlert] = []
        if self._finance is not None:
            try:
                alerts_res = await self._finance.get_budget_alerts(user, access_token)
                budget_alerts = list(alerts_res.items)
            except Exception:
                budget_alerts = []

        parts: list[str] = []
        if overdue:
            parts.append(f"{len(overdue)} overdue task{'s' if len(overdue) != 1 else ''}")
        if due_today:
            parts.append(f"{len(due_today)} due today")
        if budget_alerts:
            parts.append(f"{len(budget_alerts)} budget/savings alert{'s' if len(budget_alerts) != 1 else ''}")
        if pending_memories:
            parts.append(f"{pending_memories} memory review{'s' if pending_memories != 1 else ''}")
        summary_line = (
            "Today's focus: " + ", ".join(parts) + "."
            if parts
            else "All clear for today — no overdue tasks, budget alerts, or pending reviews."
        )

        return TodayBriefingResponse(
            date=today,
            pending_memory_reviews=pending_memories,
            budget_alerts_count=len(budget_alerts),
            budget_alerts=budget_alerts,
            due_today_tasks=due_today,
            overdue_tasks=overdue,
            upcoming_tasks=upcoming,
            open_tasks_count=len(open_tasks),
            summary_line=summary_line,
        )

    @staticmethod
    def _to_task(row: dict[str, Any]) -> TaskResponse:
        raw_amount = row.get("amount")
        return TaskResponse(
            id=row["id"],
            user_id=row["user_id"],
            title=row["title"],
            notes=row.get("notes"),
            status=row["status"],
            priority=row["priority"],
            category=row["category"],
            due_date=row.get("due_date"),
            source_type=row["source_type"],
            source_document_id=row.get("source_document_id"),
            source_excerpt=row.get("source_excerpt"),
            amount=Decimal(str(raw_amount)).quantize(Decimal("0.01"))
            if raw_amount is not None
            else None,
            currency=row.get("currency"),
            completed_at=row.get("completed_at"),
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
            raise ProductivityServiceError(str(error), error.status_code) from error
