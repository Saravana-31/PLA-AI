import asyncio

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.security import JWKSCache, verify_access_token
from app.core.security import JWKSUnavailableError
from tests.conftest import create_token


def test_legacy_hs256_token_is_verified_by_supabase_auth(test_settings, monkeypatch):
    calls = {}

    class FakeResponse:
        status_code = 200
        is_error = False

        @staticmethod
        def json():
            return {"id": "verified-hs-user", "email": "hmac@example.com"}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url, *, headers):
            calls["url"] = url
            calls["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr("app.core.security.httpx.AsyncClient", lambda **_kwargs: FakeClient())
    token = jwt.encode(
        {"sub": "ignored-until-remote-verification"},
        "test-signing-key-that-is-at-least-32-bytes",
        algorithm="HS256",
    )
    user = asyncio.run(
        verify_access_token(token, test_settings, JWKSCache(test_settings))
    )

    assert user.id == "verified-hs-user"
    assert calls["url"].endswith("/auth/v1/user")
    assert calls["headers"]["Authorization"] == f"Bearer {token}"
    assert calls["headers"]["apikey"] == "sb_publishable_test"


def test_missing_authorization_is_rejected(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_invalid_jwt_is_rejected(client):
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 401


def test_expired_jwt_is_rejected(client):
    token = create_token(client.private_key, expires_in=-10)
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


def test_wrong_audience_is_rejected(client):
    token = create_token(client.private_key, audience="unauthorized")
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


def test_wrong_issuer_is_rejected(client):
    token = create_token(client.private_key, issuer="https://another-project.example/auth/v1")
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


def test_valid_jwt_returns_verified_identity(client):
    token = create_token(client.private_key)
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json() == {
        "id": "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223",
        "email": "test@example.com",
        "authenticated": True,
    }


def test_validate_endpoint_returns_verified_identity(client):
    token = create_token(client.private_key)
    response = client.get("/api/v1/auth/validate", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json()["authenticated"] is True


def test_invalid_signature_is_rejected(client):
    rogue_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(
        {
            "sub": "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "email": "test@example.com",
            "aud": "authenticated",
            "iss": "https://project.example.supabase.co/auth/v1",
            "exp": 4_102_444_800,
            "iat": 1_767_600_000,
        },
        rogue_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    response = client.get("/api/v1/auth/validate", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


def test_legacy_token_rejected_by_supabase_with_bad_request_is_unauthorized(
    client,
    test_settings,
    monkeypatch,
):
    class FakeResponse:
        status_code = 400
        is_error = True

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr("app.core.security.httpx.AsyncClient", lambda **_kwargs: FakeClient())
    token = jwt.encode({"sub": "ignored-until-remote-verification"}, "a" * 40, algorithm="HS256")
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


def test_jwks_verification_outage_remains_service_unavailable(client, caplog):
    class UnavailableJWKS:
        async def get_signing_key(self, _kid, _algorithm):
            raise JWKSUnavailableError("Could not retrieve Supabase signing keys.")

    client.app.state.jwks_cache = UnavailableJWKS()
    token = create_token(client.private_key)
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 503
    assert "verification_unavailable" in caplog.text
    assert token not in caplog.text
