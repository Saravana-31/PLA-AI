from collections.abc import Mapping
from typing import Any, Protocol

import httpx

from app.core.config import Settings


class ProviderError(Exception):
    def __init__(self, message: str, status_code: int = 503) -> None:
        self.status_code = status_code
        super().__init__(message)


class ChatCompletionProvider(Protocol):
    async def complete(self, system_prompt: str, user_prompt: str) -> str: ...


class OpenAICompatibleProvider:
    def __init__(
        self,
        *,
        endpoint: str,
        model: str | None,
        timeout: float,
        api_key: str | None = None,
    ) -> None:
        self._endpoint = endpoint
        self._model = model
        self._timeout = timeout
        self._api_key = api_key

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        if not self._model:
            raise ProviderError("The configured AI model is not set.", 503)
        if self._endpoint.startswith("https://api.groq.com/") and not self._api_key:
            raise ProviderError("The Groq API key is not configured on the backend.", 503)

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=False,
            ) as client:
                response = await client.post(self._endpoint, headers=headers, json=payload)
        except httpx.TimeoutException as error:
            raise ProviderError("The AI provider timed out.", 504) from error
        except httpx.HTTPError as error:
            raise ProviderError("The AI provider is temporarily unavailable.", 503) from error

        if response.status_code == 429:
            raise ProviderError("The AI provider is rate-limited. Try again shortly.", 503)
        if response.is_error:
            raise ProviderError("The AI provider rejected the request.", 503)
        try:
            payload = response.json()
        except ValueError as error:
            raise ProviderError("The AI provider returned an invalid response.", 502) from error
        content = self._extract_content(payload)
        if content is None:
            raise ProviderError("The AI provider returned an invalid response.", 502)
        return content

    @staticmethod
    def _extract_content(payload: Any) -> str | None:
        if not isinstance(payload, Mapping):
            return None
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], Mapping):
            return None
        message = choices[0].get("message")
        if not isinstance(message, Mapping):
            return None
        content = message.get("content")
        return content if isinstance(content, str) else None


class OllamaProvider(OpenAICompatibleProvider):
    def __init__(self, settings: Settings) -> None:
        super().__init__(
            endpoint=f"{str(settings.ollama_base_url).rstrip('/')}/v1/chat/completions",
            model=settings.ollama_model,
            timeout=settings.llm_timeout_seconds,
        )


def create_llm_provider(settings: Settings) -> ChatCompletionProvider:
    if settings.llm_provider == "ollama":
        return OllamaProvider(settings)
    api_key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else None
    return OpenAICompatibleProvider(
        endpoint="https://api.groq.com/openai/v1/chat/completions",
        model=settings.groq_model,
        timeout=settings.llm_timeout_seconds,
        api_key=api_key,
    )
