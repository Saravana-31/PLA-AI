import httpx
import pytest

from app.core.config import Settings
from app.rag.generation.providers import (
    OpenAICompatibleProvider,
    OllamaProvider,
    ProviderError,
    create_llm_provider,
)


class FakeResponse:
    def __init__(self, status_code: int, payload: object) -> None:
        self.status_code = status_code
        self.is_error = status_code >= 400
        self._payload = payload

    def json(self):
        return self._payload


class FakeClient:
    response = FakeResponse(
        200,
        {"choices": [{"message": {"content": '{"answer":"ok"}'}}]},
    )
    last_request: dict[str, object] | None = None

    def __init__(self, **_kwargs: object) -> None:
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]):
        type(self).last_request = {"url": url, "headers": headers, "json": json}
        return self.response


@pytest.mark.anyio
async def test_groq_provider_uses_only_configured_model_and_backend_api_key(monkeypatch):
    FakeClient.last_request = None
    FakeClient.response = FakeResponse(
        200,
        {"choices": [{"message": {"content": '{"answer":"ok"}'}}]},
    )
    monkeypatch.setattr("app.rag.generation.providers.httpx.AsyncClient", FakeClient)
    provider = create_llm_provider(
        Settings(LLM_PROVIDER="groq", GROQ_API_KEY="backend-secret", GROQ_MODEL="configured-model")
    )

    result = await provider.complete("system", "question")

    assert result == '{"answer":"ok"}'
    assert FakeClient.last_request is not None
    assert FakeClient.last_request["json"]["model"] == "configured-model"
    assert FakeClient.last_request["headers"]["Authorization"] == "Bearer backend-secret"
    assert FakeClient.last_request["url"] == "https://api.groq.com/openai/v1/chat/completions"


@pytest.mark.anyio
async def test_ollama_provider_uses_configured_model_without_api_key(monkeypatch):
    FakeClient.last_request = None
    FakeClient.response = FakeResponse(
        200,
        {"choices": [{"message": {"content": '{"answer":"ok"}'}}]},
    )
    monkeypatch.setattr("app.rag.generation.providers.httpx.AsyncClient", FakeClient)
    provider = OllamaProvider(
        Settings(
            LLM_PROVIDER="ollama",
            OLLAMA_BASE_URL="http://localhost:11434",
            OLLAMA_MODEL="local-configured-model",
        )
    )

    await provider.complete("system", "question")

    assert FakeClient.last_request is not None
    assert FakeClient.last_request["json"]["model"] == "local-configured-model"
    assert "Authorization" not in FakeClient.last_request["headers"]
    assert FakeClient.last_request["url"] == "http://localhost:11434/v1/chat/completions"


@pytest.mark.anyio
async def test_provider_maps_rate_limit_without_exposing_provider_response(monkeypatch):
    FakeClient.response = FakeResponse(429, {"error": "secret provider detail"})
    monkeypatch.setattr("app.rag.generation.providers.httpx.AsyncClient", FakeClient)
    provider = OpenAICompatibleProvider(
        endpoint="https://api.groq.com/openai/v1/chat/completions",
        model="configured-model",
        timeout=1,
        api_key="sensitive",
    )

    with pytest.raises(ProviderError, match="rate-limited") as error:
        await provider.complete("system", "question")

    assert "secret provider detail" not in str(error.value)
    assert "sensitive" not in str(error.value)


@pytest.mark.anyio
async def test_provider_maps_network_timeout_to_gateway_timeout(monkeypatch):
    class TimeoutClient(FakeClient):
        async def post(self, *_args: object, **_kwargs: object):
            raise httpx.TimeoutException("private transport detail")

    monkeypatch.setattr("app.rag.generation.providers.httpx.AsyncClient", TimeoutClient)
    provider = OpenAICompatibleProvider(
        endpoint="https://api.groq.com/openai/v1/chat/completions",
        model="configured-model",
        timeout=1,
        api_key="sensitive",
    )

    with pytest.raises(ProviderError, match="timed out") as error:
        await provider.complete("system", "question")

    assert error.value.status_code == 504
    assert "private transport detail" not in str(error.value)


@pytest.mark.anyio
async def test_groq_provider_requires_a_configured_model_and_api_key():
    provider = OpenAICompatibleProvider(
        endpoint="https://api.groq.com/openai/v1/chat/completions",
        model=None,
        timeout=1,
    )

    with pytest.raises(ProviderError, match="model is not set"):
        await provider.complete("system", "question")
