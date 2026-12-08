from types import SimpleNamespace
from uuid import UUID

import numpy as np
import pytest

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.retrieval.retrieval_service import (
    KEYWORD_SEARCH_PATH,
    SEMANTIC_SEARCH_PATH,
    RetrievalError,
    RetrievalService,
)
from app.rag.retrieval.keyword_query import keyword_search_query
from app.schemas.conversation import RetrievalFilters
from app.services.supabase_rest import SupabaseRestError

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
    def __init__(self, response: object, responses: dict[str, object] | None = None) -> None:
        self.response = response
        self.responses = responses or {}
        self.calls: list[dict[str, object]] = []
        self.call: dict[str, object] | None = None

    async def request(self, method, path, user, access_token, **kwargs):
        self.call = {
            "method": method,
            "path": path,
            "user": user,
            "access_token": access_token,
            **kwargs,
        }
        self.calls.append(self.call)
        if path in self.responses:
            return self.responses[path]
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
    settings = Settings(
        _env_file=None,
        RETRIEVAL_TOP_K=2,
        RETRIEVAL_SIMILARITY_THRESHOLD=0.65,
    )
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
    assert rest.call["path"] == SEMANTIC_SEARCH_PATH
    assert [call["path"] for call in rest.calls] == [SEMANTIC_SEARCH_PATH]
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


def _record(chunk_id: str, content: str, similarity: float) -> dict[str, object]:
    return {
        "chunk_id": chunk_id,
        "document_id": "95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
        "document_title": "Notes.pdf",
        "content": content,
        "similarity": similarity,
        "page_number": 2,
        "metadata": {"page_numbers": [2]},
    }


@pytest.mark.anyio
async def test_hybrid_fusion_uses_both_rpcs_and_keeps_the_caller_token():
    semantic = _record("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", "semantic passage", 0.91)
    keyword_only = _record("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", "shared keyword passage", 0.4)
    rest = FakeRest(
        [],
        {
            SEMANTIC_SEARCH_PATH: [semantic],
            KEYWORD_SEARCH_PATH: [keyword_only, semantic],
        },
    )
    settings = Settings(HYBRID_RETRIEVAL_ENABLED=True, RETRIEVAL_TOP_K=5)
    user = VerifiedUser(id=USER_ID)

    chunks = await RetrievalService(settings, FakeModelManager(), rest).retrieve(
        user,
        "caller-token",
        "shared keyword",
    )

    assert [call["path"] for call in rest.calls] == [SEMANTIC_SEARCH_PATH, KEYWORD_SEARCH_PATH]
    assert all(call["access_token"] == "caller-token" and call["user"].id == USER_ID for call in rest.calls)
    assert "user_id" not in rest.calls[0]["json"]
    assert "p_user_id" not in rest.calls[1]["json"]
    assert rest.calls[0]["json"]["p_similarity_threshold"] == settings.retrieval_similarity_threshold
    assert rest.calls[1]["json"]["p_query"] == "shared keyword"
    assert [chunk.chunk_id for chunk in chunks][0] == UUID(semantic["chunk_id"])
    assert any(chunk.semantic_match for chunk in chunks)
    assert any(not chunk.semantic_match for chunk in chunks)


@pytest.mark.anyio
async def test_exact_keyword_results_are_kept_when_semantic_leg_is_empty():
    keyword_only = _record(
        "b5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
        "The 2024 revenue figure appears in an unrelated note.",
        0.8,
    )
    rest = FakeRest([], {SEMANTIC_SEARCH_PATH: [], KEYWORD_SEARCH_PATH: [keyword_only]})
    settings = Settings(HYBRID_RETRIEVAL_ENABLED=True)

    chunks = await RetrievalService(settings, FakeModelManager(), rest).retrieve(
        VerifiedUser(id=USER_ID),
        "token",
        "What was the 2024 revenue of a company not described here?",
    )

    assert [chunk.chunk_id for chunk in chunks] == [UUID(keyword_only["chunk_id"])]
    assert [call["path"] for call in rest.calls] == [SEMANTIC_SEARCH_PATH, KEYWORD_SEARCH_PATH]


@pytest.mark.anyio
async def test_missing_keyword_function_keeps_semantic_results():
    semantic = _record("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", "semantic passage", 0.9)

    class MissingKeywordRest(FakeRest):
        async def request(self, method, path, user, access_token, **kwargs):
            if path == KEYWORD_SEARCH_PATH:
                self.calls.append({"path": path})
                raise SupabaseRestError("missing", 404)
            return await super().request(method, path, user, access_token, **kwargs)

    rest = MissingKeywordRest([semantic])
    chunks = await RetrievalService(
        Settings(HYBRID_RETRIEVAL_ENABLED=True),
        FakeModelManager(),
        rest,
    ).retrieve(VerifiedUser(id=USER_ID), "token", "question")

    assert [chunk.content for chunk in chunks] == ["semantic passage"]
    assert chunks[0].semantic_match is True


@pytest.mark.anyio
async def test_metadata_filters_are_applied_to_semantic_and_keyword_search():
    semantic = _record("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", "semantic passage", 0.91)
    keyword = _record("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", "keyword passage", 0.4)
    rest = FakeRest(
        [],
        {
            "/rest/v1/rpc/search_document_chunks_filtered": [semantic],
            KEYWORD_SEARCH_PATH: [keyword],
        },
    )
    filters = RetrievalFilters(
        document_ids=["95b8c2f0-98ee-4ed0-b3fa-137c297fe223"],
        mime_type="application/pdf",
        created_after="2026-01-01T00:00:00+00:00",
    )

    await RetrievalService(
        Settings(RETRIEVAL_MODE="hybrid"),
        FakeModelManager(),
        rest,
    ).retrieve(VerifiedUser(id=USER_ID), "token", "question", filters=filters)

    assert [call["path"] for call in rest.calls] == [
        "/rest/v1/rpc/search_document_chunks_filtered",
        KEYWORD_SEARCH_PATH,
    ]
    for call in rest.calls:
        payload = call["json"]
        assert payload["p_document_ids"] == [str(document_id) for document_id in filters.document_ids]
        assert payload["p_mime_type"] == "application/pdf"
        assert payload["p_created_after"] == "2026-01-01T00:00:00+00:00"


@pytest.mark.anyio
async def test_reranker_is_only_called_in_reranking_mode_and_is_optional():
    semantic = _record("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", "semantic passage", 0.91)
    keyword = _record("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", "keyword passage", 0.4)
    rest = FakeRest([], {SEMANTIC_SEARCH_PATH: [semantic], KEYWORD_SEARCH_PATH: [keyword]})
    service = RetrievalService(
        Settings(RETRIEVAL_MODE="hybrid_with_reranking", RETRIEVAL_TOP_K=2),
        FakeModelManager(),
        rest,
    )

    class ReverseReranker:
        def __init__(self) -> None:
            self.query = ""

        def rerank(self, query, chunks):
            self.query = query
            return list(reversed(chunks))

    reranker = ReverseReranker()
    service._reranker = reranker
    results = await service.retrieve(VerifiedUser(id=USER_ID), "token", "the query")

    assert reranker.query == "the query"
    assert results[0].chunk_id == UUID(keyword["chunk_id"])


@pytest.mark.anyio
async def test_failed_reranking_keeps_the_fused_ranking():
    semantic = _record("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", "semantic passage", 0.91)
    keyword = _record("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", "keyword passage", 0.4)
    rest = FakeRest([], {SEMANTIC_SEARCH_PATH: [semantic], KEYWORD_SEARCH_PATH: [keyword]})
    service = RetrievalService(
        Settings(RETRIEVAL_MODE="hybrid_with_reranking", RETRIEVAL_TOP_K=2),
        FakeModelManager(),
        rest,
    )
    expected = await RetrievalService(
        Settings(RETRIEVAL_MODE="hybrid", RETRIEVAL_TOP_K=2),
        FakeModelManager(),
        rest,
    ).retrieve(VerifiedUser(id=USER_ID), "token", "question")

    class FailedReranker:
        def rerank(self, query, chunks):
            raise RuntimeError("model initialization failed")

    service._reranker = FailedReranker()
    actual = await service.retrieve(VerifiedUser(id=USER_ID), "token", "question")

    assert [chunk.chunk_id for chunk in actual] == [chunk.chunk_id for chunk in expected]


def test_hybrid_compatibility_switch_and_mode_defaults():
    assert Settings(_env_file=None).effective_retrieval_mode == "semantic_only"
    assert Settings(HYBRID_RETRIEVAL_ENABLED=True).effective_retrieval_mode == "hybrid"
    assert Settings(RETRIEVAL_MODE="hybrid").effective_retrieval_mode == "hybrid"


def test_metadata_filter_requires_timezone_and_ordered_dates():
    with pytest.raises(ValueError, match="timezone"):
        RetrievalFilters(created_after="2026-01-01T00:00:00")
    with pytest.raises(ValueError, match="start date"):
        RetrievalFilters(
            created_after="2026-02-01T00:00:00+00:00",
            created_before="2026-01-01T00:00:00+00:00",
        )


def test_keyword_query_keeps_identifiers_and_non_english_terms():
    assert keyword_search_query("What about its ZXQ-731A identifier?") == "ZXQ 731A identifier"
    assert keyword_search_query("தனிப்பட்ட நினைவுகள் பற்றி") == "தனிப்பட்ட நினைவுகள் பற்றி"
    assert keyword_search_query("What is it?") is None
