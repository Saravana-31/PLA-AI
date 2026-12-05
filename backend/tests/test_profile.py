import asyncio
from datetime import datetime, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.security import VerifiedUser
from app.schemas.profile import ProfileResponse, ProfileUpdate
from app.services.profile_service import ProfileService, ProfileServiceError
from tests.conftest import create_token

USER_ID = "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223"


def test_profile_update_only_accepts_allowed_fields():
    update = ProfileUpdate.model_validate({"display_name": "  Ada  ", "avatar_url": None})

    assert update.model_dump(exclude_unset=True) == {"display_name": "Ada", "avatar_url": None}


@pytest.mark.parametrize("payload", [{"id": USER_ID}, {"created_at": "2026-01-01T00:00:00Z"}])
def test_profile_update_rejects_identity_and_timestamp_fields(payload):
    with pytest.raises(ValidationError):
        ProfileUpdate.model_validate(payload)


def test_profile_update_validates_avatar_and_requires_a_field():
    with pytest.raises(ValidationError):
        ProfileUpdate.model_validate({})
    with pytest.raises(ValidationError):
        ProfileUpdate.model_validate({"avatar_url": "javascript:alert(1)"})


def test_profile_response_requires_valid_database_record():
    record = {
        "id": USER_ID,
        "display_name": "Ada",
        "avatar_url": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    profile = ProfileResponse.model_validate(record)

    assert profile.id == UUID(USER_ID)


class FakeProfileService:
    def __init__(self) -> None:
        self.user_id = None
        self.update_payload = None

    async def get_profile(self, user: VerifiedUser, access_token: str) -> ProfileResponse:
        self.user_id = user.id
        return _profile(user.id)

    async def update_profile(
        self,
        user: VerifiedUser,
        access_token: str,
        update: ProfileUpdate,
    ) -> ProfileResponse:
        self.user_id = user.id
        self.update_payload = update.model_dump(exclude_unset=True)
        return _profile(user.id)


def _profile(user_id: str) -> ProfileResponse:
    now = datetime.now(timezone.utc)
    return ProfileResponse(
        id=user_id,
        display_name="Ada",
        avatar_url=None,
        created_at=now,
        updated_at=now,
    )


def test_profile_routes_derive_ownership_from_verified_jwt(client):
    fake_profile_service = FakeProfileService()
    client.app.state.profile_service = fake_profile_service
    token = create_token(client.private_key)

    response = client.patch(
        "/api/v1/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"display_name": "Updated"},
    )

    assert response.status_code == 200
    assert fake_profile_service.user_id == USER_ID
    assert fake_profile_service.update_payload == {"display_name": "Updated"}


def test_profile_route_rejects_client_supplied_owner_id(client):
    token = create_token(client.private_key)
    response = client.patch(
        "/api/v1/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"display_name": "Updated", "id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"},
    )

    assert response.status_code == 422


def test_profile_service_forwards_verified_user_token_and_limits_update(test_settings, monkeypatch):
    calls = {}
    user = VerifiedUser(id=USER_ID, email="test@example.com")

    class FakeResponse:
        status_code = 200
        is_error = False

        @staticmethod
        def json():
            return [
                {
                    "id": USER_ID,
                    "display_name": "Ada",
                    "avatar_url": None,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            ]

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def request(self, method, url, **kwargs):
            calls.update({"method": method, "url": url, **kwargs})
            return FakeResponse()

    monkeypatch.setattr("app.services.profile_service.httpx.AsyncClient", lambda **_kwargs: FakeClient())
    service = ProfileService(test_settings)
    update = ProfileUpdate.model_validate({"display_name": "Ada"})
    profile = asyncio.run(service.update_profile(user, "verified-access-token", update))

    assert profile.id == UUID(USER_ID)
    assert calls["params"]["id"] == f"eq.{USER_ID}"
    assert calls["headers"]["Authorization"] == "Bearer verified-access-token"
    assert calls["headers"]["apikey"] == "sb_publishable_test"
    assert "service_role" not in calls["headers"]["apikey"]
    assert calls["json"] == {"display_name": "Ada"}


def test_profile_service_rejects_upstream_record_for_another_user(test_settings, monkeypatch):
    other_user_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"

    class FakeResponse:
        status_code = 200
        is_error = False

        @staticmethod
        def json():
            return [
                {
                    "id": other_user_id,
                    "display_name": "Not this user",
                    "avatar_url": None,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            ]

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def request(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr("app.services.profile_service.httpx.AsyncClient", lambda **_kwargs: FakeClient())
    service = ProfileService(test_settings)

    with pytest.raises(ProfileServiceError, match="ownership validation failed"):
        asyncio.run(service.get_profile(VerifiedUser(id=USER_ID), "verified-access-token"))
