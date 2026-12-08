import json

import pytest

from app.rag.generation.providers import ProviderError
from app.rag.retrieval.query_reformulation import QueryReformulationService


class FakeProvider:
    def __init__(self, response: str | Exception) -> None:
        self.response = response
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


@pytest.mark.anyio
async def test_reformulation_rewrites_followups_without_changing_original_input():
    provider = FakeProvider(
        json.dumps({"needs_reformulation": True, "query": "Explain the research paper's dataset"})
    )
    service = QueryReformulationService(provider)

    rewritten = await service.reformulate(
        "What about its dataset?",
        [{"role": "user", "content": "Explain this research paper."}],
    )

    assert rewritten == "Explain the research paper's dataset"
    assert json.loads(provider.calls[0][1])["question"] == "What about its dataset?"
    assert "untrusted data" in provider.calls[0][0]


@pytest.mark.anyio
async def test_reformulation_skips_independent_questions_and_empty_history():
    provider = FakeProvider(json.dumps({"needs_reformulation": False, "query": "Independent"}))
    service = QueryReformulationService(provider)

    assert await service.reformulate("What is E5?", []) == "What is E5?"
    assert provider.calls == []
    assert await service.reformulate("What is E5?", [{"role": "user", "content": "Earlier"}]) == "What is E5?"


@pytest.mark.anyio
async def test_reformulation_failure_falls_back_to_original_question():
    provider = FakeProvider(ProviderError("provider unavailable"))
    service = QueryReformulationService(provider)

    assert await service.reformulate(
        "What about its dataset?",
        [{"role": "user", "content": "Explain the paper."}],
    ) == "What about its dataset?"
