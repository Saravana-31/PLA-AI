from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class IdentityMappingEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    firebase_uid: str = Field(min_length=1, max_length=128)
    supabase_user_id: UUID
    verified_by: str = Field(min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


class RawFirebaseExport(BaseModel):
    """Offline JSON export of SmartSpend Firestore collections."""

    model_config = ConfigDict(extra="ignore")

    users: dict[str, dict[str, Any]] = Field(default_factory=dict)
    transactions: dict[str, dict[str, Any]] = Field(default_factory=dict)
    budgets: dict[str, dict[str, Any]] = Field(default_factory=dict)


class NormalizedTransactionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    type: Literal["income", "expense"]
    amount: Decimal
    currency: str = "INR"
    category_name: str
    description: str | None = None
    source: Literal["firebase_migration"] = "firebase_migration"
    occurred_at: datetime
    source_document_id: str
    source_item_index: int
    source_record_key: str
    import_job_id: UUID


class NormalizedBudgetAllocationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    category_name: str
    percentage: Decimal
    allocated_amount: Decimal


class NormalizedBudgetRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    name: str
    total_amount: Decimal
    currency: str = "INR"
    plan_metadata: dict[str, Any] = Field(default_factory=dict)
    source_record_key: str
    import_job_id: UUID
    allocations: list[NormalizedBudgetAllocationRecord] = Field(default_factory=list)


class NormalizedGoalRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    title: str
    target_amount: Decimal
    current_amount: Decimal = Decimal("0.00")
    currency: str = "INR"
    target_date: date | None = None
    status: Literal["active", "completed", "archived"] = "active"
    source_record_key: str
    import_job_id: UUID
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReconciliationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    firebase_uid: str
    supabase_user_id: UUID
    stored_total_amount: Decimal
    computed_income: Decimal
    computed_expense: Decimal
    computed_balance: Decimal
    drift: Decimal
    is_balanced: bool
    skipped_invalid_records: int = 0


class DryRunMigrationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    import_job_id: UUID
    transactions: list[NormalizedTransactionRecord] = Field(default_factory=list)
    budgets: list[NormalizedBudgetRecord] = Field(default_factory=list)
    goals: list[NormalizedGoalRecord] = Field(default_factory=list)
    reconciliations: list[ReconciliationResult] = Field(default_factory=list)
    rejected_records: list[str] = Field(default_factory=list)


class RollbackPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    import_job_id: UUID
    user_id: UUID
    total_transactions: int
    total_budgets: int
    total_goals: int
    modified_transaction_ids: list[UUID] = Field(default_factory=list)
    modified_budget_ids: list[UUID] = Field(default_factory=list)
    modified_goal_ids: list[UUID] = Field(default_factory=list)
    requires_explicit_approval: bool
    approved: bool = False
    sql_statements: list[str] = Field(default_factory=list)
