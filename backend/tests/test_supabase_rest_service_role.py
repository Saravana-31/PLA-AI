import os
from pathlib import Path

import pytest

from app.core.config import Settings
from app.services.supabase_rest import SupabaseRestError, SupabaseServiceRoleClient


class FakeResponse:
    status_code = 200
    is_error = False
    content = b"[]"

    @staticmethod
    def json():
        return []


class FakeClient:
    last_request: dict[str, object] | None = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def request(self, method: str, url: str, **kwargs: object):
        type(self).last_request = {"method": method, "url": url, **kwargs}
        return FakeResponse()


@pytest.mark.anyio
async def test_service_role_client_uses_backend_secret_only_for_append_rpc(monkeypatch):
    FakeClient.last_request = None
    monkeypatch.setattr(
        "app.services.supabase_rest.httpx.AsyncClient",
        lambda **_kwargs: FakeClient(),
    )
    service = SupabaseServiceRoleClient(
        Settings(
            SUPABASE_URL="https://project.example.supabase.co",
            SUPABASE_SERVICE_ROLE_KEY="server-only-secret",
        )
    )

    await service.append_conversation_exchange(
        {"p_request_id": "request-id"},
    )

    assert FakeClient.last_request is not None
    assert FakeClient.last_request["method"] == "POST"
    assert FakeClient.last_request["url"].endswith("/rest/v1/rpc/append_conversation_exchange")
    assert FakeClient.last_request["headers"]["apikey"] == "server-only-secret"
    assert FakeClient.last_request["headers"]["Authorization"] == "Bearer server-only-secret"
    assert FakeClient.last_request["json"] == {"p_request_id": "request-id"}


@pytest.mark.anyio
async def test_service_role_client_fails_closed_without_request_when_secret_is_unset(monkeypatch):
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

    def unexpected_http_request(**_kwargs):
        pytest.fail("No HTTP client should be created without the service-role key.")

    monkeypatch.setattr(
        "app.services.supabase_rest.httpx.AsyncClient",
        unexpected_http_request,
    )
    service = SupabaseServiceRoleClient(
        Settings(
            _env_file=None,
            SUPABASE_URL="https://project.example.supabase.co",
            SUPABASE_PUBLISHABLE_KEY="sb_publishable_test",
        )
    )

    with pytest.raises(SupabaseRestError, match="not configured") as error:
        await service.append_conversation_exchange({})

    assert error.value.status_code == 503
    assert str(error.value) == "SUPABASE_SERVICE_ROLE_KEY is not configured."
    assert "server-only-secret" not in str(error.value)


def test_service_role_client_has_no_generic_request_method():
    service = SupabaseServiceRoleClient(
        Settings(
            SUPABASE_URL="https://project.example.supabase.co",
            SUPABASE_SERVICE_ROLE_KEY="server-only-secret",
        )
    )

    assert not hasattr(service, "request")


def test_service_role_credential_is_not_referenced_by_frontend_sources():
    repository_root = Path(__file__).resolve().parents[2]
    apps_root = repository_root / "apps"
    source_suffixes = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json"}
    excluded_directories = {"node_modules", ".next", ".expo", "dist", "build"}

    for current_directory, child_directories, file_names in os.walk(apps_root):
        child_directories[:] = [
            directory
            for directory in child_directories
            if directory not in excluded_directories
        ]
        for file_name in file_names:
            source_path = Path(current_directory) / file_name
            if source_path.suffix not in source_suffixes:
                continue
            source = source_path.read_text(encoding="utf-8")
            assert "SUPABASE_SERVICE_ROLE_KEY" not in source, str(source_path)
