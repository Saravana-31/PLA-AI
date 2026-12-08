import sys
from types import SimpleNamespace

import pytest

from app.rag.retrieval.reranker import CrossEncoderReranker
from app.rag.retrieval.retrieval_service import RetrievedChunk


def _chunk(identifier: str, content: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=identifier,
        document_id="95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
        document_title="Notes.pdf",
        content=content,
        similarity=0.8,
    )


def test_reranker_is_lazy_reuses_cpu_model_and_orders_by_score(monkeypatch):
    class FakeEncoder:
        def __init__(self) -> None:
            self.pairs: list[tuple[str, str]] = []
            self.predict_calls = 0

        def predict(self, pairs, *, show_progress_bar: bool):
            assert show_progress_bar is False
            self.pairs = pairs
            self.predict_calls += 1
            return [0.2, 0.9]

    reranker = CrossEncoderReranker("multilingual-test-model", candidate_limit=2)
    created: list[FakeEncoder] = []

    def create_encoder(model_name, *, device, max_length):
        assert model_name == "multilingual-test-model"
        assert device == "cpu"
        assert max_length == 512
        encoder = FakeEncoder()
        created.append(encoder)
        return encoder

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        SimpleNamespace(CrossEncoder=create_encoder),
    )
    chunks = [
        _chunk("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", "first"),
        _chunk("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", "second"),
    ]

    result = reranker.rerank("question", chunks)
    reranker.rerank("question 2", chunks)

    assert [chunk.content for chunk in result] == ["second", "first"]
    assert len(created) == 1
    assert created[0].pairs == [("question 2", "first"), ("question 2", "second")]
    assert created[0].predict_calls == 2


def test_reranker_limits_candidate_count():
    class FakeEncoder:
        def predict(self, pairs, *, show_progress_bar: bool):
            assert len(pairs) == 1
            return [0.1]

    reranker = CrossEncoderReranker("unused", candidate_limit=1)
    reranker._model = FakeEncoder()
    chunks = [
        _chunk("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", "first"),
        _chunk("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", "second"),
    ]

    assert [chunk.content for chunk in reranker.rerank("question", chunks)] == ["first"]
