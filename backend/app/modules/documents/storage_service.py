from urllib.parse import quote

import httpx

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.services.supabase_rest import SupabaseRestError, SupabaseRestService


class StorageService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._rest = SupabaseRestService(settings)

    async def upload(
        self,
        user: VerifiedUser,
        access_token: str,
        path: str,
        data: bytes,
        mime_type: str,
    ) -> None:
        bucket = quote(self._settings.document_storage_bucket, safe="")
        object_path = quote(path, safe="/")
        try:
            await self._rest.request(
                "POST",
                f"/storage/v1/object/{bucket}/{object_path}",
                user,
                access_token,
                content=data,
                headers={"Content-Type": mime_type, "x-upsert": "false"},
            )
        except SupabaseRestError as error:
            message = (
                "Private document storage is temporarily unavailable."
                if error.status_code >= 500
                else "Private document storage rejected the upload."
            )
            raise SupabaseRestError(message, error.status_code) from error

    async def delete(self, user: VerifiedUser, access_token: str, path: str) -> None:
        bucket = quote(self._settings.document_storage_bucket, safe="")
        try:
            await self._rest.request(
                "DELETE",
                f"/storage/v1/object/{bucket}",
                user,
                access_token,
                json={"prefixes": [path]},
            )
        except SupabaseRestError as error:
            if error.status_code != 404:
                raise

