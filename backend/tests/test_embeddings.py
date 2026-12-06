import os
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.config import Settings
from app.rag.embeddings.embedding_service import EmbeddingService
from app.rag.embeddings.model_manager import EmbeddingModelManager


class FakeModel:
    def __init__(self) -> None:
        self.inputs: list[str] = []
        self.batch_sizes: list[int] = []
        self.normalization: list[bool] = []
        self.max_seq_length = 512
        self.tokenizer = FakeTokenizer()

    def encode(self, texts: list[str], **kwargs: object) -> np.ndarray:
        self.inputs = texts
        self.batch_sizes.append(int(kwargs["batch_size"]))
        self.normalization.append(bool(kwargs["normalize_embeddings"]))
        return np.ones((len(texts), 384), dtype=np.float32)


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
        return SimpleNamespace(ids=list(range(len(self.tokenize(text)))), offsets=[])

    @staticmethod
    def num_special_tokens_to_add(*, pair: bool) -> int:
        assert pair is False
        return 2


def test_embeddings_use_passage_prefix_batch_and_dimension():
    settings = Settings(EMBEDDING_BATCH_SIZE=3, EMBEDDING_DIMENSIONS=384)
    manager = EmbeddingModelManager(settings)
    model = FakeModel()
    manager._model = model

    vectors = EmbeddingService(settings, manager).embed_passages(["வணக்கம்", "hello"])

    assert model.inputs == ["passage: வணக்கம்", "passage: hello"]
    assert model.batch_sizes == [3]
    assert model.normalization == [True]
    assert len(vectors) == 2
    assert all(len(vector) == 384 for vector in vectors)


def test_maximum_passage_accounts_for_prefix_and_special_tokens():
    settings = Settings(EMBEDDING_DIMENSIONS=384)
    manager = EmbeddingModelManager(settings)
    model = FakeModel()
    manager._model = model

    EmbeddingService(settings, manager).embed_passages(["x" * 508])

    assert len(model.tokenizer.encode(model.inputs[0]).ids) + 2 == model.max_seq_length


def test_oversized_passage_is_rejected_before_model_encoding():
    settings = Settings()
    manager = EmbeddingModelManager(settings)
    model = FakeModel()
    manager._model = model

    with pytest.raises(ValueError, match=r"passage embedding input exceeds.*513 > 512"):
        EmbeddingService(settings, manager).embed_passages(["x" * 509])

    assert model.inputs == []


def test_empty_embedding_input_does_not_load_model():
    settings = Settings()
    manager = EmbeddingModelManager(settings)

    assert EmbeddingService(settings, manager).embed_passages([]) == []
    assert manager._model is None


def test_empty_passage_is_rejected_before_embedding():
    settings = Settings()
    manager = EmbeddingModelManager(settings)

    with pytest.raises(ValueError, match="empty text"):
        EmbeddingService(settings, manager).embed_passages([""])

    assert manager._model is None


def test_query_embedding_uses_query_prefix_and_validates_dimension():
    settings = Settings(EMBEDDING_DIMENSIONS=384)
    manager = EmbeddingModelManager(settings)
    model = FakeModel()
    manager._model = model

    vector = EmbeddingService(settings, manager).embed_query(" வணக்கம் ")

    assert model.inputs == ["query: வணக்கம்"]
    assert len(vector) == 384


def test_long_query_is_rejected_before_model_encoding():
    settings = Settings()
    manager = EmbeddingModelManager(settings)
    model = FakeModel()
    manager._model = model

    with pytest.raises(ValueError, match=r"query embedding input exceeds.*513 > 512"):
        EmbeddingService(settings, manager).embed_query("x" * 508)

    assert model.inputs == []


def test_empty_query_does_not_load_model():
    manager = EmbeddingModelManager(Settings())

    with pytest.raises(ValueError, match="empty query"):
        EmbeddingService(Settings(), manager).embed_query(" \n ")

    assert manager._model is None


def test_query_embedding_rejects_an_unexpected_dimension():
    settings = Settings(EMBEDDING_DIMENSIONS=384)
    manager = EmbeddingModelManager(settings)

    class WrongDimensionModel(FakeModel):
        def encode(self, texts: list[str], **_kwargs: object) -> np.ndarray:
            return np.ones((len(texts), 12), dtype=np.float32)

    manager._model = WrongDimensionModel()

    with pytest.raises(RuntimeError, match="unexpected vector dimension"):
        EmbeddingService(settings, manager).embed_query("question")


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("PLA_AI_RUN_MODEL_TESTS") != "1",
    reason="Set PLA_AI_RUN_MODEL_TESTS=1 to download/load the real embedding model.",
)
def test_real_model_emits_384_dimensions():
    settings = Settings()
    service = EmbeddingService(settings, EmbeddingModelManager(settings))

    vector = service.embed_passages(["passage: PLA-AI multilingual test"])[0]

    assert len(vector) == 384
    assert np.linalg.norm(vector) == pytest.approx(1.0, abs=1e-4)
