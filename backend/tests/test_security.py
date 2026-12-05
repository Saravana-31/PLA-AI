import asyncio

from app.core.config import Settings
from app.core.security import JWKSCache


def test_jwks_cache_reuses_keys_and_refreshes_after_rotation(test_settings: Settings, monkeypatch):
    requests = 0

    class FakeResponse:
        def __init__(self, keys):
            self._keys = keys

        @staticmethod
        def raise_for_status():
            return None

        def json(self):
            return {"keys": self._keys}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, _url):
            nonlocal requests
            requests += 1
            keys = [{"kid": "old-key", "alg": "RS256", "use": "sig"}]
            if requests > 1:
                keys.append({"kid": "new-key", "alg": "RS256", "use": "sig"})
            return FakeResponse(keys)

    monkeypatch.setattr("app.core.security.httpx.AsyncClient", lambda **_kwargs: FakeClient())
    monkeypatch.setattr("app.core.security.time.monotonic", lambda: 100.0)
    cache = JWKSCache(test_settings)

    async def verify_cache_behavior():
        old_key = await cache.get_signing_key("old-key", "RS256")
        repeated_key = await cache.get_signing_key("old-key", "RS256")
        rotated_key = await cache.get_signing_key("new-key", "RS256")
        return old_key, repeated_key, rotated_key

    old_key, repeated_key, rotated_key = asyncio.run(verify_cache_behavior())

    assert old_key == repeated_key
    assert rotated_key["kid"] == "new-key"
    assert requests == 2
