from typing import Any

import httpx

from app.core.config import Settings
from app.core.security import VerifiedUser

APPEND_CONVERSATION_EXCHANGE_PATH = "/rest/v1/rpc/append_conversation_exchange"


class SupabaseRestError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 502,
        *,
        upstream_status_code: int | None = None,
        upstream_code: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.upstream_status_code = upstream_status_code
        self.upstream_code = upstream_code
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
        return await _send_request(
            self._settings,
            method,
            path,
            base_url,
            request_headers,
            params=params,
            json=json,
            content=content,
            prefer=prefer,
        )


class SupabaseServiceRoleClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def append_conversation_exchange(self, payload: dict[str, Any]) -> Any:
        service_role_key = self._settings.supabase_service_role_key
        if service_role_key is None:
            raise SupabaseRestError("SUPABASE_SERVICE_ROLE_KEY is not configured.", 503)

        key = service_role_key.get_secret_value().strip()
        if not key:
            raise SupabaseRestError("SUPABASE_SERVICE_ROLE_KEY is not configured.", 503)
        base_url = str(self._settings.supabase_url or "").rstrip("/")
        if not base_url:
            raise SupabaseRestError("SUPABASE_URL is not configured.", 503)

        request_headers = {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
        }
        return await _send_request(
            self._settings,
            "POST",
            APPEND_CONVERSATION_EXCHANGE_PATH,
            base_url,
            request_headers,
            params=None,
            json=payload,
            content=None,
            prefer=None,
        )


async def _send_request(
    settings: Settings,
    method: str,
    path: str,
    base_url: str,
    request_headers: dict[str, str],
    *,
    params: dict[str, str] | None,
    json: Any | None,
    content: bytes | None,
    prefer: str | None,
) -> Any:
    if json is not None:
        request_headers.setdefault("Content-Type", "application/json")
    if prefer:
        request_headers["Prefer"] = prefer
    timeout = (
        settings.storage_timeout_seconds
        if path.startswith("/storage/")
        else settings.http_timeout_seconds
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
        raise SupabaseRestError(
            "Supabase document service is unavailable.",
            502,
            upstream_code=type(error).__name__,
        ) from error

    if response.status_code in {401, 403}:
        raise SupabaseRestError(
            "Document access was denied by Supabase.",
            response.status_code,
            upstream_status_code=response.status_code,
            upstream_code=_upstream_error_code(response),
        )
    if response.status_code == 404:
        raise SupabaseRestError(
            "Document was not found.",
            404,
            upstream_status_code=404,
            upstream_code=_upstream_error_code(response),
        )
    if response.status_code == 409:
        raise SupabaseRestError(
            "A document with this content already exists.",
            409,
            upstream_status_code=409,
            upstream_code=_upstream_error_code(response),
        )
    if response.is_error:
        raise SupabaseRestError(
            "Supabase document request failed.",
            502,
            upstream_status_code=response.status_code,
            upstream_code=_upstream_error_code(response),
        )
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return None


def _upstream_error_code(response: httpx.Response) -> str | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    code = payload.get("code")
    return code[:80] if isinstance(code, str) else None
