from fastapi import APIRouter, Depends

from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.schemas.auth import AuthenticatedUserResponse

router = APIRouter(tags=["authentication"])


@router.get("/me", response_model=AuthenticatedUserResponse)
async def get_current_user(
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> AuthenticatedUserResponse:
    return AuthenticatedUserResponse(
        id=authenticated.user.id,
        email=authenticated.user.email,
        authenticated=True,
    )


@router.get("/validate", response_model=AuthenticatedUserResponse)
async def validate_token(
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> AuthenticatedUserResponse:
    return AuthenticatedUserResponse(
        id=authenticated.user.id,
        email=authenticated.user.email,
        authenticated=True,
    )
