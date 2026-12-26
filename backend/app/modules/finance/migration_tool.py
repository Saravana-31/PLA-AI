from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Mapping, Sequence
from uuid import UUID, uuid4

from app.schemas.finance_migration import (
    DryRunMigrationReport,
    IdentityMappingEntry,
    NormalizedBudgetAllocationRecord,
    NormalizedBudgetRecord,
    NormalizedGoalRecord,
    NormalizedTransactionRecord,
    RawFirebaseExport,
    ReconciliationResult,
    RollbackPreview,
)

MONEY_QUANTUM = Decimal("0.01")


class MigrationValidationError(ValueError):
    pass


def to_decimal_money(value: Any) -> Decimal:
    """Convert raw numeric/string input into quantized Decimal(0.01) without float drift."""
    if isinstance(value, bool) or value is None:
        raise MigrationValidationError("Monetary value cannot be null or boolean.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except InvalidOperation as error:
        raise MigrationValidationError(f"Invalid monetary value: {value!r}") from error
    if not dec.is_finite():
        raise MigrationValidationError("Monetary value must be finite.")
    return dec.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def parse_utc_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise MigrationValidationError("Timestamp string is required.")
    cleaned = value.strip()
    try:
        parsed = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except ValueError as error:
        raise MigrationValidationError(f"Invalid ISO timestamp: {value!r}") from error
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def build_verified_mapping_index(
    entries: Sequence[IdentityMappingEntry],
) -> dict[str, UUID]:
    """Build explicit firebase_uid -> supabase_user_id map, rejecting duplicates/ambiguity."""
    mapping: dict[str, UUID] = {}
    for entry in entries:
        uid = entry.firebase_uid.strip()
        if uid in mapping and mapping[uid] != entry.supabase_user_id:
            raise MigrationValidationError(
                f"Ambiguous identity mapping for firebase_uid {uid!r}."
            )
        mapping[uid] = entry.supabase_user_id
    return mapping


def transform_firebase_export(
    export: RawFirebaseExport,
    mappings: Sequence[IdentityMappingEntry],
    *,
    import_job_id: UUID | None = None,
) -> DryRunMigrationReport:
    """Offline dry-run transformer and reconciler for SmartSpend Firestore exports.

    - Rejects any unmapped firebase_uid (never falls back to unverified email matching).
    - Preserves identical transactions using deterministic source_record_key:
      'firebase:<doc_id>:<array_index>'.
    - Reconciles sum(income) - sum(expense) against Firestore stored totalAmount.
    """
    job_id = import_job_id or uuid4()
    uid_map = build_verified_mapping_index(mappings)

    transactions: list[NormalizedTransactionRecord] = []
    budgets: list[NormalizedBudgetRecord] = []
    goals: list[NormalizedGoalRecord] = []
    reconciliations: list[ReconciliationResult] = []
    rejected: list[str] = []

    for doc_id, doc_data in export.transactions.items():
        if doc_id not in uid_map:
            rejected.append(f"transactions/{doc_id}: unmapped firebase_uid")
            continue
        user_id = uid_map[doc_id]
        raw_items = doc_data.get("transactions")
        if not isinstance(raw_items, list):
            rejected.append(f"transactions/{doc_id}: missing transactions array")
            continue

        stored_total = to_decimal_money(doc_data.get("totalAmount", "0"))
        computed_income = Decimal("0.00")
        computed_expense = Decimal("0.00")
        skipped_invalid = 0

        for idx, item in enumerate(raw_items):
            if not isinstance(item, Mapping):
                skipped_invalid += 1
                rejected.append(f"transactions/{doc_id}[{idx}]: non-object entry")
                continue
            raw_type = str(item.get("type") or "").strip().lower()
            if raw_type not in {"income", "expense"}:
                skipped_invalid += 1
                rejected.append(f"transactions/{doc_id}[{idx}]: invalid type {raw_type!r}")
                continue
            try:
                amount = to_decimal_money(item.get("amount"))
                if amount <= Decimal("0.00"):
                    raise MigrationValidationError("Amount must be positive.")
                occurred_at = parse_utc_timestamp(item.get("date") or item.get("createdAt"))
            except MigrationValidationError as error:
                skipped_invalid += 1
                rejected.append(f"transactions/{doc_id}[{idx}]: {error}")
                continue

            category_name = str(item.get("category") or "Other").strip()[:80] or "Other"
            description = (
                str(item["description"]).strip()[:500]
                if isinstance(item.get("description"), str) and item["description"].strip()
                else None
            )
            if raw_type == "income":
                computed_income += amount
            else:
                computed_expense += amount

            transactions.append(
                NormalizedTransactionRecord(
                    user_id=user_id,
                    type="income" if raw_type == "income" else "expense",
                    amount=amount,
                    currency="INR",
                    category_name=category_name,
                    description=description,
                    occurred_at=occurred_at,
                    source_document_id=doc_id,
                    source_item_index=idx,
                    source_record_key=f"firebase:{doc_id}:{idx}",
                    import_job_id=job_id,
                )
            )

        computed_balance = (computed_income - computed_expense).quantize(MONEY_QUANTUM)
        drift = (stored_total - computed_balance).quantize(MONEY_QUANTUM)
        reconciliations.append(
            ReconciliationResult(
                firebase_uid=doc_id,
                supabase_user_id=user_id,
                stored_total_amount=stored_total,
                computed_income=computed_income,
                computed_expense=computed_expense,
                computed_balance=computed_balance,
                drift=drift,
                is_balanced=(drift == Decimal("0.00")),
                skipped_invalid_records=skipped_invalid,
            )
        )

    for doc_id, budget_data in export.budgets.items():
        if doc_id not in uid_map:
            rejected.append(f"budgets/{doc_id}: unmapped firebase_uid")
            continue
        user_id = uid_map[doc_id]
        try:
            total_budget = to_decimal_money(budget_data.get("totalBudget"))
            if total_budget <= Decimal("0.00"):
                raise MigrationValidationError("Budget totalBudget must be positive.")
        except MigrationValidationError as error:
            rejected.append(f"budgets/{doc_id}: {error}")
            continue

        allocations: list[NormalizedBudgetAllocationRecord] = []
        raw_categories = budget_data.get("categories")
        if isinstance(raw_categories, list):
            for cat in raw_categories:
                if not isinstance(cat, Mapping):
                    continue
                cat_name = str(cat.get("name") or "").strip()[:80]
                if not cat_name:
                    continue
                pct = to_decimal_money(cat.get("percentage", "0"))
                alloc_amt = to_decimal_money(cat.get("amount", "0"))
                allocations.append(
                    NormalizedBudgetAllocationRecord(
                        user_id=user_id,
                        category_name=cat_name,
                        percentage=pct,
                        allocated_amount=alloc_amt,
                    )
                )

        budgets.append(
            NormalizedBudgetRecord(
                user_id=user_id,
                name="Imported SmartSpend Budget",
                total_amount=total_budget,
                currency="INR",
                plan_metadata={"plan": budget_data.get("plan")},
                source_record_key=f"firebase:budget:{doc_id}",
                import_job_id=job_id,
                allocations=allocations,
            )
        )

    for doc_id, user_data in export.users.items():
        raw_goals = user_data.get("financialGoals")
        if not isinstance(raw_goals, list) or not raw_goals:
            continue
        if doc_id not in uid_map:
            rejected.append(f"users/{doc_id}.financialGoals: unmapped firebase_uid")
            continue
        user_id = uid_map[doc_id]
        for idx, goal in enumerate(raw_goals):
            if isinstance(goal, str) and goal.strip():
                title = goal.strip()[:160]
                target_amount = Decimal("0.00")
                current_amount = Decimal("0.00")
                target_date: date | None = None
                meta: dict[str, Any] = {}
            elif isinstance(goal, Mapping):
                title = str(goal.get("title") or goal.get("name") or "").strip()[:160]
                if not title:
                    rejected.append(f"users/{doc_id}.financialGoals[{idx}]: missing title")
                    continue
                target_amount = to_decimal_money(goal.get("targetAmount", "0"))
                current_amount = to_decimal_money(goal.get("currentAmount", "0"))
                raw_target_date = goal.get("targetDate")
                target_date = None
                if isinstance(raw_target_date, str) and raw_target_date.strip():
                    try:
                        target_date = date.fromisoformat(raw_target_date.strip()[:10])
                    except ValueError:
                        target_date = None
                meta = {k: v for k, v in goal.items() if k not in {"title", "name", "targetAmount", "currentAmount", "targetDate"}}
            else:
                rejected.append(f"users/{doc_id}.financialGoals[{idx}]: unsupported format")
                continue

            goals.append(
                NormalizedGoalRecord(
                    user_id=user_id,
                    title=title,
                    target_amount=target_amount,
                    current_amount=current_amount,
                    currency="INR",
                    target_date=target_date,
                    source_record_key=f"firebase:goal:{doc_id}:{idx}",
                    import_job_id=job_id,
                    metadata=meta,
                )
            )

    return DryRunMigrationReport(
        import_job_id=job_id,
        transactions=transactions,
        budgets=budgets,
        goals=goals,
        reconciliations=reconciliations,
        rejected_records=rejected,
    )


def preview_rollback(
    *,
    import_job_id: UUID,
    user_id: UUID,
    transaction_rows: Sequence[Mapping[str, Any]],
    budget_rows: Sequence[Mapping[str, Any]],
    goal_rows: Sequence[Mapping[str, Any]],
    explicit_approval: bool = False,
) -> RollbackPreview:
    """Inspect imported records for post-migration modifications before generating rollback SQL.

    If any imported record has `modified_after_import == True` or `updated_at > created_at`,
    `requires_explicit_approval` is True and destructive SQL statements are withheld unless
    `explicit_approval=True` is passed.
    """

    def _is_modified(row: Mapping[str, Any]) -> bool:
        if bool(row.get("modified_after_import")):
            return True
        created = row.get("created_at")
        updated = row.get("updated_at")
        if created is not None and updated is not None and updated > created:
            return True
        return False

    mod_tx = [
        UUID(str(r["id"]))
        for r in transaction_rows
        if str(r.get("import_job_id")) == str(import_job_id) and _is_modified(r)
    ]
    mod_budgets = [
        UUID(str(r["id"]))
        for r in budget_rows
        if str(r.get("import_job_id")) == str(import_job_id) and _is_modified(r)
    ]
    mod_goals = [
        UUID(str(r["id"]))
        for r in goal_rows
        if str(r.get("import_job_id")) == str(import_job_id) and _is_modified(r)
    ]

    total_tx = sum(1 for r in transaction_rows if str(r.get("import_job_id")) == str(import_job_id))
    total_budgets = sum(1 for r in budget_rows if str(r.get("import_job_id")) == str(import_job_id))
    total_goals = sum(1 for r in goal_rows if str(r.get("import_job_id")) == str(import_job_id))

    requires_approval = bool(mod_tx or mod_budgets or mod_goals)
    sql_statements: list[str] = []
    if not requires_approval or explicit_approval:
        sql_statements = [
            "BEGIN;",
            f"DELETE FROM public.finance_transactions WHERE user_id = '{user_id}' AND import_job_id = '{import_job_id}';",
            f"DELETE FROM public.finance_budgets WHERE user_id = '{user_id}' AND import_job_id = '{import_job_id}';",
            f"DELETE FROM public.finance_goals WHERE user_id = '{user_id}' AND import_job_id = '{import_job_id}';",
            f"UPDATE public.finance_import_jobs SET status = 'rolled_back', rolled_back_at = now() WHERE id = '{import_job_id}' AND user_id = '{user_id}';",
            "COMMIT;",
        ]

    return RollbackPreview(
        import_job_id=import_job_id,
        user_id=user_id,
        total_transactions=total_tx,
        total_budgets=total_budgets,
        total_goals=total_goals,
        modified_transaction_ids=mod_tx,
        modified_budget_ids=mod_budgets,
        modified_goal_ids=mod_goals,
        requires_explicit_approval=requires_approval,
        approved=(not requires_approval) or explicit_approval,
        sql_statements=sql_statements,
    )
