from app.core.config import Settings
from app.core.security import JWKSCache, VerifiedUser, verify_access_token


class AuthService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def verify_access_token(self, token: str, jwks_cache: JWKSCache) -> VerifiedUser:
        return await verify_access_token(token, self._settings, jwks_cache)
