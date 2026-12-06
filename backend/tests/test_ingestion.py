import asyncio
from types import SimpleNamespace
from uuid import UUID

import numpy as np

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.ingestion.ingestion_service import IngestionService

USER = VerifiedUser(id="f1b8c2f0-98ee-4ed0-b3fa-137c297fe223")
DOCUMENT_ID = UUID("85b8c2f0-98ee-4ed0-b3fa-137c297fe223")


class FakeTokenizer:
    model_max_length = 512

    def __init__(self) -> None:
        self.backend_tokenizer = self

    def tokenize(self, text: str) -> list[str]:
        if text.startswith("passage: "):
            return ["passage-token-1", "passage-token-2", *text[9:]]
        if text.startswith("query: "):
            return ["query-token-1", "query-token-2", "query-token-3", *text[7:]]
        return list(text)

    def encode(self, text: str, *, add_special_tokens: bool = False) -> SimpleNamespace:
        return SimpleNamespace(
            ids=list(range(len(self.tokenize(text)))),
            offsets=[(index, index + 1) for index in range(len(text))],
        )

    @staticmethod
    def num_special_tokens_to_add(*, pair: bool) -> int:
        assert pair is False
        return 2


class FakeModel:
    tokenizer = FakeTokenizer()
    max_seq_length = 512

    @staticmethod
    def encode(texts: list[str], **_kwargs: object) -> np.ndarray:
        return np.ones((len(texts), 384), dtype=np.float32)


class FakeDocuments:
    def __init__(self) -> None:
        self.transitions: list[str] = []
        self.chunks: list[dict[str, object]] = []
        self.total_pages: int | None = None

    async def set_processing(self, *_args) -> None:
        self.transitions.append("processing")

    async def replace_chunks(self, _user, _token, _document_id, chunks) -> None:
        self.chunks = chunks

    async def complete_document(
        self, _user, _token, _document_id, *, total_pages, total_chunks
    ) -> None:
        self.transitions.append("completed")
        self.total_pages = total_pages
        assert total_chunks == len(self.chunks)

    async def fail_document(self, *_args) -> None:
        self.transitions.append("failed")


def test_txt_ingestion_runs_processing_to_completion_without_fake_page():
    settings = Settings(CHUNK_SIZE_TOKENS=500, CHUNK_OVERLAP_TOKENS=80)
    manager = EmbeddingModelManager(settings)
    manager._model = FakeModel()
    documents = FakeDocuments()
    ingestion = IngestionService(settings, documents, manager)

    asyncio.run(
        ingestion.process_document(
            USER,
            "user-token",
            DOCUMENT_ID,
            "notes.txt",
            "text/plain",
            "தமிழ் knowledge notes".encode("utf-8"),
        )
    )

    assert documents.transitions == ["processing", "completed"]
    assert documents.total_pages is None
    assert documents.chunks[0]["page_number"] is None
    assert documents.chunks[0]["metadata"] == {"page_numbers": []}
    assert documents.chunks[0]["user_id"] == USER.id


def test_ingestion_caps_chunk_size_to_model_limit_and_prefix_overhead():
    settings = Settings(CHUNK_SIZE_TOKENS=600, CHUNK_OVERLAP_TOKENS=80)
    manager = EmbeddingModelManager(settings)
    manager._model = FakeModel()
    documents = FakeDocuments()
    ingestion = IngestionService(settings, documents, manager)

    asyncio.run(
        ingestion.process_document(
            USER,
            "user-token",
            DOCUMENT_ID,
            "notes.txt",
            "text/plain",
            ("x" * 600).encode("utf-8"),
        )
    )

    assert documents.transitions == ["processing", "completed"]
    assert documents.chunks
    assert all(int(chunk["token_count"]) <= 508 for chunk in documents.chunks)


def test_invalid_document_transitions_to_failed_and_clears_chunks():
    settings = Settings()
    manager = EmbeddingModelManager(settings)
    manager._model = FakeModel()
    documents = FakeDocuments()
    ingestion = IngestionService(settings, documents, manager)

    asyncio.run(
        ingestion.process_document(
            USER,
            "user-token",
            DOCUMENT_ID,
            "bad.txt",
            "text/plain",
            b"\xff",
        )
    )

    assert documents.transitions == ["processing", "failed"]
    assert documents.chunks == []
