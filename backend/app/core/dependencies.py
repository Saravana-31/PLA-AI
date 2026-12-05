from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import (
    JWKSUnavailableError,
    TokenVerificationError,
    VerifiedUser,
    unauthorized_error,
    verify_access_token,
)

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedRequest:
    user: VerifiedUser
    access_token: str


async def get_authenticated_request(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedRequest:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized_error()

    try:
        user = await request.app.state.auth_service.verify_access_token(
            credentials.credentials,
            request.app.state.jwks_cache,
        )
    except TokenVerificationError as error:
        raise unauthorized_error() from error
    except JWKSUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication verification is temporarily unavailable.",
        ) from error
    return AuthenticatedRequest(user=user, access_token=credentials.credentials)
