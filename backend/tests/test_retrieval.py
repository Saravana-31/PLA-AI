from types import SimpleNamespace
from uuid import UUID

import numpy as np
import pytest

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.retrieval.retrieval_service import RetrievalError, RetrievalService

USER_ID = "f1b8c2f0-98ee-4ed0-b3fa-137c297fe223"


class FakeModel:
    def __init__(self) -> None:
        self.inputs: list[str] = []
        self.max_seq_length = 512
        self.tokenizer = FakeTokenizer()

    def encode(self, texts: list[str], **_kwargs: object) -> np.ndarray:
        self.inputs = texts
        return np.ones((len(texts), 384), dtype=np.float32)


class FakeTokenizer:
    model_max_length = 512

    def __init__(self) -> None:
        self.backend_tokenizer = self

    @staticmethod
    def tokenize(text: str) -> list[str]:
        return list(text)

    def encode(self, text: str, *, add_special_tokens: bool = False) -> SimpleNamespace:
        return SimpleNamespace(ids=list(range(len(text))), offsets=[])

    @staticmethod
    def num_special_tokens_to_add(*, pair: bool) -> int:
        assert pair is False
        return 2


class FakeModelManager:
    def __init__(self) -> None:
        self.model = FakeModel()

    def encode(self, texts: list[str], **kwargs: object) -> np.ndarray:
        return self.model.encode(texts, **kwargs)

    def get_model(self):
        return self.model


class FakeRest:
    def __init__(self, response: object) -> None:
        self.response = response
        self.call: dict[str, object] | None = None

    async def request(self, method, path, user, access_token, **kwargs):
        self.call = {
            "method": method,
            "path": path,
            "user": user,
            "access_token": access_token,
            **kwargs,
        }
        return self.response


@pytest.mark.anyio
async def test_retrieval_uses_database_top_k_and_threshold_for_verified_user():
    records = [
        {
            "chunk_id": "85b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "document_id": "95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "document_title": "Notes.pdf",
            "content": "தமிழ் content",
            "similarity": 0.81,
            "page_number": 4,
            "metadata": {"page_numbers": [4, 5]},
        },
        {
            "chunk_id": "a5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "document_id": "b5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "document_title": "Other.txt",
            "content": "English content",
            "similarity": 0.72,
            "page_number": None,
            "metadata": {},
        },
    ]
    settings = Settings(RETRIEVAL_TOP_K=2, RETRIEVAL_SIMILARITY_THRESHOLD=0.65)
    manager = FakeModelManager()
    rest = FakeRest(records)
    user = VerifiedUser(id=USER_ID)

    chunks = await RetrievalService(settings, manager, rest).retrieve(
        user,
        "caller-token",
        "இந்த ஆவணத்தின் முக்கிய அம்சங்கள் என்ன?",
    )

    assert [chunk.similarity for chunk in chunks] == [0.81, 0.72]
    assert chunks[0].page_number == 4
    assert UUID(str(chunks[0].document_id)) == UUID(records[0]["document_id"])
    assert manager.model.inputs == ["query: இந்த ஆவணத்தின் முக்கிய அம்சங்கள் என்ன?"]
    assert rest.call is not None
    assert rest.call["path"] == "/rest/v1/rpc/search_document_chunks"
    assert rest.call["user"] == user
    assert rest.call["access_token"] == "caller-token"
    assert "user_id" not in rest.call["json"]
    assert rest.call["json"]["p_match_count"] == 2
    assert rest.call["json"]["p_similarity_threshold"] == 0.65


@pytest.mark.anyio
async def test_retrieval_returns_no_results_without_local_vector_sorting():
    rest = FakeRest([])
    service = RetrievalService(Settings(), FakeModelManager(), rest)

    assert await service.retrieve(VerifiedUser(id=USER_ID), "token", "question") == []


@pytest.mark.anyio
async def test_retrieval_rejects_empty_queries_before_model_or_database_access():
    rest = FakeRest([])
    manager = FakeModelManager()

    with pytest.raises(ValueError, match="non-empty"):
        await RetrievalService(Settings(), manager, rest).retrieve(
            VerifiedUser(id=USER_ID),
            "token",
            " ",
        )

    assert manager.model.inputs == []
    assert rest.call is None


@pytest.mark.anyio
async def test_retrieval_returns_client_error_for_query_over_embedding_limit():
    rest = FakeRest([])
    manager = FakeModelManager()
    service = RetrievalService(Settings(), manager, rest)

    with pytest.raises(RetrievalError, match="embedding input exceeds") as error:
        await service.retrieve(VerifiedUser(id=USER_ID), "token", "x" * 504)

    assert error.value.status_code == 422
    assert manager.model.inputs == []
    assert rest.call is None


@pytest.mark.anyio
async def test_retrieval_rejects_invalid_database_rows():
    service = RetrievalService(Settings(), FakeModelManager(), FakeRest([{"chunk_id": "bad"}]))

    with pytest.raises(RetrievalError, match="invalid chunk"):
        await service.retrieve(VerifiedUser(id=USER_ID), "token", "question")
