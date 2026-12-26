from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from app.modules.finance.migration_tool import (
    MigrationValidationError,
    build_verified_mapping_index,
    preview_rollback,
    to_decimal_money,
    transform_firebase_export,
)
from app.schemas.finance_migration import IdentityMappingEntry, RawFirebaseExport

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "infrastructure"
    / "database"
    / "migrations"
    / "202612260002_create_personal_finance.sql"
)


def test_finance_migration_sql_has_rls_numeric_and_privileged_mapping_policies():
    sql = MIGRATION_PATH.read_text(encoding="utf-8").lower()
    for table in (
        "public.finance_identity_mappings",
        "public.finance_import_jobs",
        "public.finance_categories",
        "public.finance_transactions",
        "public.finance_budgets",
        "public.finance_budget_allocations",
        "public.finance_goals",
    ):
        assert f"alter table {table} enable row level security;" in sql

    assert "numeric(14, 2)" in sql
    assert "grant select on table public.finance_identity_mappings to authenticated;" in sql
    assert "grant select, insert, update, delete on table public.finance_identity_mappings to service_role;" in sql
    assert "mark_finance_record_modified_after_import()" in sql
    assert "finance_transactions_user_source_key_unique" in sql


def test_decimal_precision_and_identity_mapping_validation():
    assert to_decimal_money("123.455") == Decimal("123.46")
    assert to_decimal_money(100) == Decimal("100.00")
    with pytest.raises(MigrationValidationError):
        to_decimal_money(True)

    u1, u2 = uuid4(), uuid4()
    with pytest.raises(MigrationValidationError):
        build_verified_mapping_index(
            [
                IdentityMappingEntry(firebase_uid="fb1", supabase_user_id=u1, verified_by="admin"),
                IdentityMappingEntry(firebase_uid="fb1", supabase_user_id=u2, verified_by="admin"),
            ]
        )


def test_transform_preserves_identical_transactions_and_reconciles_balance():
    user_id = uuid4()
    job_id = uuid4()
    export = RawFirebaseExport(
        users={
            "fb_user_1": {
                "email": "user@example.com",
                "financialGoals": [
                    {"title": "Emergency Fund", "targetAmount": "50000.00", "currentAmount": "10000.00"}
                ],
            },
            "fb_unmapped": {"email": "unmapped@example.com", "financialGoals": ["Car"]},
        },
        transactions={
            "fb_user_1": {
                "totalAmount": 850.50,
                "transactions": [
                    {
                        "type": "Income",
                        "amount": 1000.50,
                        "category": "Income-Allowance",
                        "date": "2026-12-01T10:00:00Z",
                    },
                    # Two legitimate identical expenses on the same timestamp
                    {
                        "type": "Expense",
                        "amount": 75.00,
                        "category": "Food",
                        "date": "2026-12-01T12:00:00Z",
                    },
                    {
                        "type": "Expense",
                        "amount": 75.00,
                        "category": "Food",
                        "date": "2026-12-01T12:00:00Z",
                    },
                ],
            },
            "fb_unmapped": {
                "totalAmount": 100,
                "transactions": [{"type": "Income", "amount": 100, "date": "2026-12-01T10:00:00Z"}],
            },
        },
        budgets={
            "fb_user_1": {
                "totalBudget": 10000,
                "categories": [{"name": "Needs", "percentage": 40, "amount": 4000}],
            }
        },
    )
    mappings = [
        IdentityMappingEntry(
            firebase_uid="fb_user_1",
            supabase_user_id=user_id,
            verified_by="admin_cli",
        )
    ]

    report = transform_firebase_export(export, mappings, import_job_id=job_id)

    assert len(report.transactions) == 3
    assert report.transactions[1].source_record_key == "firebase:fb_user_1:1"
    assert report.transactions[2].source_record_key == "firebase:fb_user_1:2"
    assert len(report.budgets) == 1
    assert len(report.goals) == 1
    assert report.goals[0].title == "Emergency Fund"
    assert len(report.reconciliations) == 1
    recon = report.reconciliations[0]
    assert recon.computed_income == Decimal("1000.50")
    assert recon.computed_expense == Decimal("150.00")
    assert recon.computed_balance == Decimal("850.50")
    assert recon.is_balanced is True
    assert any("fb_unmapped" in item for item in report.rejected_records)


def test_reconciliation_detects_drift():
    user_id = uuid4()
    export = RawFirebaseExport(
        transactions={
            "fb_1": {
                "totalAmount": 500,
                "transactions": [
                    {"type": "Income", "amount": 400, "date": "2026-12-01T10:00:00Z"}
                ],
            }
        }
    )
    report = transform_firebase_export(
        export,
        [IdentityMappingEntry(firebase_uid="fb_1", supabase_user_id=user_id, verified_by="admin")],
    )
    assert report.reconciliations[0].is_balanced is False
    assert report.reconciliations[0].drift == Decimal("100.00")


def test_safe_rollback_blocks_modified_records_until_explicitly_approved():
    job_id = uuid4()
    user_id = uuid4()
    tx_id = uuid4()
    now = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
    later = datetime(2026, 12, 26, 11, 0, tzinfo=timezone.utc)

    blocked = preview_rollback(
        import_job_id=job_id,
        user_id=user_id,
        transaction_rows=[
            {
                "id": str(tx_id),
                "import_job_id": str(job_id),
                "modified_after_import": True,
                "created_at": now,
                "updated_at": later,
            }
        ],
        budget_rows=[],
        goal_rows=[],
        explicit_approval=False,
    )
    assert blocked.requires_explicit_approval is True
    assert blocked.approved is False
    assert blocked.modified_transaction_ids == [tx_id]
    assert blocked.sql_statements == []

    approved = preview_rollback(
        import_job_id=job_id,
        user_id=user_id,
        transaction_rows=[
            {
                "id": str(tx_id),
                "import_job_id": str(job_id),
                "modified_after_import": True,
                "created_at": now,
                "updated_at": later,
            }
        ],
        budget_rows=[],
        goal_rows=[],
        explicit_approval=True,
    )
    assert approved.approved is True
    assert any("DELETE FROM public.finance_transactions" in s for s in approved.sql_statements)
