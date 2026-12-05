from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.dependencies import AuthenticatedRequest, get_authenticated_request
from app.schemas.profile import ProfileResponse, ProfileUpdate
from app.services.profile_service import ProfileNotFoundError, ProfileServiceError

router = APIRouter(tags=["profile"])


@router.get("", response_model=ProfileResponse)
async def get_profile(
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> ProfileResponse:
    try:
        profile = await request.app.state.profile_service.get_profile(
            authenticated.user,
            authenticated.access_token,
        )
    except ProfileNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except ProfileServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=error.public_message) from error
    return profile


@router.patch("", response_model=ProfileResponse)
async def update_profile(
    update: ProfileUpdate,
    request: Request,
    authenticated: AuthenticatedRequest = Depends(get_authenticated_request),
) -> ProfileResponse:
    try:
        profile = await request.app.state.profile_service.update_profile(
            authenticated.user,
            authenticated.access_token,
            update,
        )
    except ProfileNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except ProfileServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=error.public_message) from error
    return profile
