from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    status: str


class AuthenticatedUserResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    email: str | None
    authenticated: bool
