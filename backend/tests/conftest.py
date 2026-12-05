from collections.abc import Iterator

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


class TestJWKSCache:
    def __init__(self, jwk: dict[str, object] | None = None) -> None:
        self.jwk = jwk

    async def get_signing_key(self, kid: str, algorithm: str) -> dict[str, object]:
        if self.jwk is None or self.jwk.get("kid") != kid or self.jwk.get("alg") != algorithm:
            from app.core.security import TokenVerificationError

            raise TokenVerificationError("Signing key was not found.")
        return self.jwk


@pytest.fixture
def rsa_keys() -> tuple[str, dict[str, object]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    jwk.update({"kid": "test-key", "alg": "RS256", "use": "sig"})
    return private_key, jwk


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        SUPABASE_URL="https://project.example.supabase.co",
        SUPABASE_PUBLISHABLE_KEY="sb_publishable_test",
        SUPABASE_JWT_ISSUER="https://project.example.supabase.co/auth/v1",
        SUPABASE_JWT_AUDIENCE="authenticated",
    )


@pytest.fixture
def client(test_settings: Settings, rsa_keys: tuple[str, dict[str, object]]) -> Iterator[TestClient]:
    private_key, jwk = rsa_keys
    app = create_app(test_settings, jwks_cache=TestJWKSCache(jwk))
    with TestClient(app) as test_client:
        test_client.private_key = private_key
        yield test_client


def create_token(
    private_key: rsa.RSAPrivateKey,
    *,
    subject: str = "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223",
    expires_in: int = 300,
    audience: str = "authenticated",
    issuer: str = "https://project.example.supabase.co/auth/v1",
) -> str:
    import time

    now = int(time.time())
    return jwt.encode(
        {
            "sub": subject,
            "email": "test@example.com",
            "aud": audience,
            "iss": issuer,
            "iat": now,
            "exp": now + expires_in,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
