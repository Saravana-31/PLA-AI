from typing import Any

import httpx

from app.core.config import Settings
from app.core.security import VerifiedUser


class SupabaseRestError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        self.status_code = status_code
        super().__init__(message)


class SupabaseRestService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def request(
        self,
        method: str,
        path: str,
        user: VerifiedUser,
        access_token: str,
        *,
        params: dict[str, str] | None = None,
        json: Any | None = None,
        content: bytes | None = None,
        headers: dict[str, str] | None = None,
        prefer: str | None = None,
    ) -> Any:
        base_url = str(self._settings.supabase_url or "").rstrip("/")
        publishable_key = self._settings.supabase_publishable_key
        if not base_url or not publishable_key:
            raise SupabaseRestError("Document storage is not configured.", 503)

        request_headers = {
            "apikey": publishable_key,
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            **(headers or {}),
        }
        if json is not None:
            request_headers.setdefault("Content-Type", "application/json")
        if prefer:
            request_headers["Prefer"] = prefer
        timeout = (
            self._settings.storage_timeout_seconds
            if path.startswith("/storage/")
            else self._settings.http_timeout_seconds
        )
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=False,
            ) as client:
                response = await client.request(
                    method,
                    f"{base_url}{path}",
                    params=params,
                    headers=request_headers,
                    json=json,
                    content=content,
                )
        except httpx.HTTPError as error:
            raise SupabaseRestError("Supabase document service is unavailable.", 502) from error

        if response.status_code in {401, 403}:
            raise SupabaseRestError("Document access was denied by Supabase.", 403)
        if response.status_code == 404:
            raise SupabaseRestError("Document was not found.", 404)
        if response.status_code == 409:
            raise SupabaseRestError("A document with this content already exists.", 409)
        if response.is_error:
            raise SupabaseRestError("Supabase document request failed.", 502)
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return None
