import os
from uuid import uuid4

import httpx
import pytest


def _supabase_env():
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    anon_key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    user_a_jwt = os.getenv("TEST_USER_A_JWT", "").strip()
    user_b_jwt = os.getenv("TEST_USER_B_JWT", "").strip()
    user_a_id = os.getenv("TEST_USER_A_ID", "").strip()
    if not (url and anon_key and service_key and user_a_jwt and user_b_jwt and user_a_id):
        return None
    return {
        "url": url,
        "anon_key": anon_key,
        "service_key": service_key,
        "user_a_jwt": user_a_jwt,
        "user_b_jwt": user_b_jwt,
        "user_a_id": user_a_id,
    }


@pytest.mark.integration
def test_finance_rls_isolation_and_identity_mapping_write_restriction():
    """Real Supabase PostgreSQL RLS integration test.

    Requires SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SERVICE_ROLE_KEY,
    TEST_USER_A_JWT, TEST_USER_B_JWT, and TEST_USER_A_ID in the environment.
    """
    env = _supabase_env()
    if env is None:
        pytest.skip(
            "Live Supabase integration env vars (TEST_USER_A_JWT, TEST_USER_B_JWT, etc.) not configured."
        )

    headers_a = {
        "apikey": env["anon_key"],
        "Authorization": f"Bearer {env['user_a_jwt']}",
        "Content-Type": "application/json",
    }
    headers_b = {
        "apikey": env["anon_key"],
        "Authorization": f"Bearer {env['user_b_jwt']}",
        "Content-Type": "application/json",
    }
    headers_service = {
        "apikey": env["service_key"],
        "Authorization": f"Bearer {env['service_key']}",
        "Content-Type": "application/json",
    }

    with httpx.Client(timeout=15.0) as client:
        # 1. Authenticated user A must NOT be able to insert into finance_identity_mappings
        denied = client.post(
            f"{env['url']}/rest/v1/finance_identity_mappings",
            headers=headers_a,
            json={
                "firebase_uid": f"fb-{uuid4()}",
                "user_id": env["user_a_id"],
                "verified_by": "self_attempt",
            },
        )
        assert denied.status_code in {401, 403}

        # 2. User A inserts a transaction, User B must not see it
        tx_resp = client.post(
            f"{env['url']}/rest/v1/finance_transactions",
            headers={**headers_a, "Prefer": "return=representation"},
            json={
                "user_id": env["user_a_id"],
                "category_name": "Food",
                "type": "expense",
                "amount": "125.50",
                "currency": "INR",
                "occurred_at": "2026-12-26T10:00:00Z",
            },
        )
        assert tx_resp.status_code == 201
        tx_id = tx_resp.json()[0]["id"]
        try:
            read_b = client.get(
                f"{env['url']}/rest/v1/finance_transactions?id=eq.{tx_id}",
                headers=headers_b,
            )
            assert read_b.status_code == 200
            assert read_b.json() == []
        finally:
            client.delete(
                f"{env['url']}/rest/v1/finance_transactions?id=eq.{tx_id}",
                headers=headers_service,
            )
