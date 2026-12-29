from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.finance import FinanceAlert

TaskStatus = Literal["todo", "in_progress", "done", "dismissed"]
TaskPriority = Literal["low", "medium", "high", "urgent"]
TaskCategory = Literal[
    "general",
    "bill_reminder",
    "document_action",
    "goal_followup",
    "personal",
]
TaskSourceType = Literal["manual", "document", "finance", "assistant"]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    category: TaskCategory = "general"
    due_date: date | None = None
    source_type: TaskSourceType = "manual"
    source_document_id: UUID | None = None
    source_excerpt: str | None = Field(default=None, max_length=500)
    amount: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    currency: str | None = Field(default=None, min_length=3, max_length=8)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task title is required.")
        return cleaned


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    category: TaskCategory | None = None
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task title cannot be blank.")
        return cleaned


class TaskResponse(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    notes: str | None = None
    status: TaskStatus
    priority: TaskPriority
    category: TaskCategory
    due_date: date | None = None
    source_type: TaskSourceType
    source_document_id: UUID | None = None
    source_excerpt: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int


class DocumentExtractTasksRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID


class DocumentExtractTasksResponse(BaseModel):
    document_id: UUID
    document_title: str
    extracted_count: int
    items: list[TaskResponse]


class TodayBriefingResponse(BaseModel):
    date: date
    pending_memory_reviews: int
    budget_alerts_count: int
    budget_alerts: list[FinanceAlert]
    due_today_tasks: list[TaskResponse]
    overdue_tasks: list[TaskResponse]
    upcoming_tasks: list[TaskResponse]
    open_tasks_count: int
    summary_line: str
