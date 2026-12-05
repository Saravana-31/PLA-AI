from typing import Any

import httpx

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.schemas.profile import ProfileResponse, ProfileUpdate

PROFILE_COLUMNS = "id,display_name,avatar_url,created_at,updated_at"


class ProfileServiceError(Exception):
    def __init__(self, public_message: str, status_code: int) -> None:
        self.public_message = public_message
        self.status_code = status_code
        super().__init__(public_message)


class ProfileNotFoundError(ProfileServiceError):
    def __init__(self) -> None:
        super().__init__("Profile was not found.", 404)


class ProfileService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def get_profile(self, user: VerifiedUser, access_token: str) -> ProfileResponse:
        response = await self._request_profile(
            user,
            access_token,
            method="GET",
            params={"select": PROFILE_COLUMNS, "id": f"eq.{user.id}"},
        )
        return self._parse_profile_response(response, user)

    async def update_profile(
        self,
        user: VerifiedUser,
        access_token: str,
        update: ProfileUpdate,
    ) -> ProfileResponse:
        payload = update.model_dump(mode="json", exclude_unset=True)
        response = await self._request_profile(
            user,
            access_token,
            method="PATCH",
            params={"select": PROFILE_COLUMNS, "id": f"eq.{user.id}"},
            json=payload,
            prefer="return=representation",
        )
        return self._parse_profile_response(response, user)

    async def _request_profile(
        self,
        user: VerifiedUser,
        access_token: str,
        *,
        method: str,
        params: dict[str, str],
        json: dict[str, Any] | None = None,
        prefer: str | None = None,
    ) -> httpx.Response:
        base_url = str(self._settings.supabase_url or "").rstrip("/")
        publishable_key = self._settings.supabase_publishable_key
        if not base_url or not publishable_key:
            raise ProfileServiceError("Profile service is not configured.", 503)

        headers = {
            "apikey": publishable_key,
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }
        if json is not None:
            headers["Content-Type"] = "application/json"
        if prefer:
            headers["Prefer"] = prefer
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.http_timeout_seconds,
                follow_redirects=False,
            ) as client:
                response = await client.request(
                    method,
                    f"{base_url}/rest/v1/profiles",
                    params=params,
                    headers=headers,
                    json=json,
                )
        except httpx.HTTPError as error:
            raise ProfileServiceError("Profile service is temporarily unavailable.", 502) from error

        if response.status_code == 404:
            raise ProfileNotFoundError()
        if response.status_code in {401, 403}:
            raise ProfileServiceError("Profile access was denied.", 403)
        if response.is_error:
            raise ProfileServiceError("Profile service request failed.", 502)
        return response

    @staticmethod
    def _parse_profile_response(response: httpx.Response, user: VerifiedUser) -> ProfileResponse:
        try:
            payload = response.json()
        except ValueError as error:
            raise ProfileServiceError("Profile service returned an invalid response.", 502) from error

        if not isinstance(payload, list) or not payload:
            raise ProfileNotFoundError()
        record = payload[0]
        if not isinstance(record, dict):
            raise ProfileServiceError("Profile service returned an invalid response.", 502)
        if record.get("id") != user.id:
            raise ProfileServiceError("Profile ownership validation failed.", 502)
        try:
            return ProfileResponse.model_validate(record)
        except ValueError as error:
            raise ProfileServiceError("Profile service returned invalid profile data.", 502) from error
