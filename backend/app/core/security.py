import asyncio
import time
from typing import Any

import httpx
import jwt
from fastapi import HTTPException, status
from jwt import InvalidTokenError
from pydantic import BaseModel

from app.core.config import Settings

ASYMMETRIC_ALGORITHMS = frozenset({"RS256", "ES256", "EdDSA"})


class VerifiedUser(BaseModel):
    id: str
    email: str | None = None


class TokenVerificationError(Exception):
    pass


class JWKSUnavailableError(Exception):
    pass


class JWKSCache:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._keys: list[dict[str, Any]] = []
        self._expires_at = 0.0
        self._last_forced_refresh_at = 0.0
        self._lock = asyncio.Lock()

    async def get_signing_key(self, kid: str, algorithm: str) -> dict[str, Any]:
        if self._expires_at <= time.monotonic():
            await self._refresh()

        match = self._find_key(kid, algorithm)
        if match is None:
            # A missing kid may indicate key rotation, so refresh even while the old set is cached.
            await self._refresh(force=True)
            match = self._find_key(kid, algorithm)
        if match is None:
            raise TokenVerificationError("Signing key was not found.")
        return match

    def _find_key(self, kid: str, algorithm: str) -> dict[str, Any] | None:
        return next(
            (
                key
                for key in self._keys
                if key.get("kid") == kid
                and key.get("use", "sig") == "sig"
                and key.get("alg", algorithm) == algorithm
            ),
            None,
        )

    async def _refresh(self, *, force: bool = False) -> None:
        async with self._lock:
            now = time.monotonic()
            if self._expires_at > now and not force:
                return
            if force and now - self._last_forced_refresh_at < 5:
                return
            jwks_url = self._settings.jwks_url
            if not jwks_url:
                raise JWKSUnavailableError("Supabase JWKS URL is not configured.")
            try:
                async with httpx.AsyncClient(
                    timeout=self._settings.http_timeout_seconds,
                    follow_redirects=False,
                ) as client:
                    response = await client.get(jwks_url)
                    response.raise_for_status()
                    payload = response.json()
            except (httpx.HTTPError, ValueError) as error:
                raise JWKSUnavailableError("Could not retrieve Supabase signing keys.") from error
            keys = payload.get("keys") if isinstance(payload, dict) else None
            if not isinstance(keys, list):
                raise JWKSUnavailableError("Supabase returned an invalid JWKS document.")
            self._keys = [key for key in keys if isinstance(key, dict)]
            self._expires_at = now + self._settings.jwks_cache_seconds
            if force:
                self._last_forced_refresh_at = now


async def verify_access_token(
    token: str,
    settings: Settings,
    jwks_cache: JWKSCache,
) -> VerifiedUser:
    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as error:
        raise TokenVerificationError("Invalid bearer token.") from error

    algorithm = header.get("alg")
    if algorithm == "HS256":
        return await _verify_legacy_hs256(token, settings)
    if algorithm not in ASYMMETRIC_ALGORITHMS:
        raise TokenVerificationError("Unsupported bearer token algorithm.")
    if not settings.jwt_issuer:
        raise JWKSUnavailableError("Supabase JWT issuer is not configured.")

    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise TokenVerificationError("Bearer token is missing a signing key identifier.")
    jwk_data = await jwks_cache.get_signing_key(kid, algorithm)

    try:
        signing_key = jwt.PyJWK.from_dict(jwk_data, algorithm=algorithm).key
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=[algorithm],
            audience=settings.supabase_jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except (jwt.PyJWTError, TypeError, ValueError) as error:
        raise TokenVerificationError("Bearer token verification failed.") from error

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise TokenVerificationError("Bearer token subject is invalid.")
    email = claims.get("email")
    return VerifiedUser(id=subject, email=email if isinstance(email, str) else None)


async def _verify_legacy_hs256(token: str, settings: Settings) -> VerifiedUser:
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise JWKSUnavailableError(
            "Legacy HS256 tokens require Supabase URL and publishable key for Auth verification."
        )
    try:
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds,
            follow_redirects=False,
        ) as client:
            response = await client.get(
                f"{str(settings.supabase_url).rstrip('/')}/auth/v1/user",
                headers={
                    "apikey": settings.supabase_publishable_key,
                    "Authorization": f"Bearer {token}",
                },
            )
    except httpx.HTTPError as error:
        raise JWKSUnavailableError("Supabase Auth could not verify the bearer token.") from error

    if response.status_code in {
        status.HTTP_400_BAD_REQUEST,
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
    }:
        raise TokenVerificationError("Bearer token verification failed.")
    if response.is_error:
        raise JWKSUnavailableError("Supabase Auth could not verify the bearer token.")
    try:
        payload = response.json()
        user_id = payload.get("id")
        email = payload.get("email")
    except (ValueError, AttributeError) as error:
        raise JWKSUnavailableError("Supabase Auth returned an invalid user response.") from error
    if not isinstance(user_id, str) or not user_id:
        raise TokenVerificationError("Bearer token subject is invalid.")
    return VerifiedUser(id=user_id, email=email if isinstance(email, str) else None)


def unauthorized_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required or bearer token is invalid.",
        headers={"WWW-Authenticate": "Bearer"},
    )
