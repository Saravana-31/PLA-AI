from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TransactionType = Literal["income", "expense"]
GoalStatus = Literal["active", "completed", "archived"]


def _validate_currency(value: str) -> str:
    cleaned = value.strip().upper()
    if len(cleaned) != 3 or not cleaned.isalpha():
        raise ValueError("Currency must be a 3-letter ISO-4217 code.")
    return cleaned


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    kind: TransactionType

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Category name is required.")
        return value.strip()


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    kind: TransactionType | None = None


class CategoryResponse(BaseModel):
    id: UUID
    user_id: UUID | None = None
    name: str
    kind: TransactionType
    is_system: bool
    created_at: datetime
    updated_at: datetime


class CategoryListResponse(BaseModel):
    items: list[CategoryResponse]


class TransactionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: TransactionType
    amount: Decimal = Field(gt=Decimal("0"))
    currency: str = Field(default="INR", min_length=3, max_length=3)
    category_id: UUID | None = None
    category_name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    occurred_at: datetime

    @field_validator("currency")
    @classmethod
    def _check_currency(cls, value: str) -> str:
        return _validate_currency(value)

    @model_validator(mode="after")
    def _require_category(self) -> "TransactionCreate":
        if self.category_id is None and not (self.category_name and self.category_name.strip()):
            raise ValueError("Either category_id or category_name is required.")
        return self


class TransactionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: TransactionType | None = None
    amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    category_id: UUID | None = None
    category_name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    occurred_at: datetime | None = None

    @field_validator("currency")
    @classmethod
    def _check_currency(cls, value: str | None) -> str | None:
        return _validate_currency(value) if value is not None else None


class TransactionResponse(BaseModel):
    id: UUID
    user_id: UUID
    category_id: UUID | None = None
    category_name: str
    type: TransactionType
    amount: Decimal
    currency: str
    description: str | None = None
    source: str
    occurred_at: datetime
    created_at: datetime
    updated_at: datetime


class TransactionListResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    limit: int
    offset: int


class MonthlySummaryItem(BaseModel):
    month: str
    income: Decimal
    expense: Decimal
    net: Decimal


class CategoryBreakdownItem(BaseModel):
    category_name: str
    amount: Decimal
    percentage: Decimal


class FinanceDashboardResponse(BaseModel):
    currency: str = "INR"
    current_balance: Decimal
    total_income: Decimal
    total_expenses: Decimal
    monthly_summary: list[MonthlySummaryItem]
    category_breakdown: list[CategoryBreakdownItem]
    recent_transactions: list[TransactionResponse]


class BudgetAllocationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_name: str = Field(min_length=1, max_length=80)
    percentage: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    allocated_amount: Decimal | None = Field(default=None, ge=Decimal("0"))


class BudgetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="Monthly Budget", min_length=1, max_length=120)
    total_amount: Decimal = Field(gt=Decimal("0"))
    currency: str = Field(default="INR", min_length=3, max_length=3)
    period_start: date | None = None
    period_end: date | None = None
    is_active: bool = True
    allocations: list[BudgetAllocationInput] = Field(default_factory=list, max_length=30)

    @field_validator("currency")
    @classmethod
    def _check_currency(cls, value: str) -> str:
        return _validate_currency(value)

    @model_validator(mode="after")
    def _validate_budget(self) -> "BudgetCreate":
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("period_end cannot precede period_start.")
        total_pct = sum((a.percentage for a in self.allocations), Decimal("0"))
        if total_pct > Decimal("100"):
            raise ValueError("Total allocation percentage cannot exceed 100%.")
        return self


class BudgetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    total_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    period_start: date | None = None
    period_end: date | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _validate_dates(self) -> "BudgetUpdate":
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("period_end cannot precede period_start.")
        return self


class BudgetAllocationUtilization(BaseModel):
    id: UUID | None = None
    category_name: str
    percentage: Decimal
    allocated_amount: Decimal
    spent_amount: Decimal
    remaining_amount: Decimal
    percentage_used: Decimal


class BudgetResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    total_amount: Decimal
    currency: str
    period_start: date | None = None
    period_end: date | None = None
    is_active: bool
    spent_amount: Decimal
    remaining_amount: Decimal
    percentage_used: Decimal
    allocations: list[BudgetAllocationUtilization] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class BudgetListResponse(BaseModel):
    items: list[BudgetResponse]


class GoalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=160)
    target_amount: Decimal = Field(ge=Decimal("0"))
    current_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    currency: str = Field(default="INR", min_length=3, max_length=3)
    target_date: date | None = None
    status: GoalStatus = "active"

    @field_validator("currency")
    @classmethod
    def _check_currency(cls, value: str) -> str:
        return _validate_currency(value)


class GoalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=160)
    target_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    current_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    target_date: date | None = None
    status: GoalStatus | None = None


class GoalResponse(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    target_amount: Decimal
    current_amount: Decimal
    progress_percentage: Decimal
    currency: str
    target_date: date | None = None
    status: GoalStatus
    created_at: datetime
    updated_at: datetime


class GoalListResponse(BaseModel):
    items: list[GoalResponse]


AlertSeverity = Literal["warning", "critical"]
AlertType = Literal["budget_exceeded", "budget_warning", "savings_shortfall"]


class FinanceAlert(BaseModel):
    id: str
    budget_id: UUID
    budget_name: str
    category_name: str
    alert_type: AlertType
    severity: AlertSeverity
    currency: str
    allocated_amount: Decimal
    actual_amount: Decimal
    difference_amount: Decimal
    percentage_used: Decimal
    message: str
    period_start: date | None = None
    period_end: date | None = None


class FinanceAlertsResponse(BaseModel):
    items: list[FinanceAlert]


class CsvColumnMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date_column: str | None = None
    description_column: str | None = None
    amount_column: str | None = None
    debit_column: str | None = None
    credit_column: str | None = None
    type_column: str | None = None
    category_column: str | None = None
    reference_column: str | None = None


class CsvImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv_content: str = Field(min_length=1, max_length=5_000_000)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    dry_run: bool = False
    column_mapping: CsvColumnMapping | None = None


class CsvPreviewRow(BaseModel):
    row_number: int
    occurred_at: datetime
    type: TransactionType
    amount: Decimal
    currency: str
    category_name: str
    description: str
    source_record_key: str
    is_duplicate: bool = False


class CsvImportResponse(BaseModel):
    job_id: UUID | None = None
    status: str
    detected_headers: list[str]
    suggested_mapping: CsvColumnMapping
    total_rows: int
    valid_rows: int
    imported_rows: int
    skipped_duplicates: int
    skipped_invalid: int
    total_income: Decimal
    total_expense: Decimal
    preview_rows: list[CsvPreviewRow]
    errors: list[str]


