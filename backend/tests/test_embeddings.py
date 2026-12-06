import os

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

    def encode(self, texts: list[str], **kwargs: object) -> np.ndarray:
        self.inputs = texts
        self.batch_sizes.append(int(kwargs["batch_size"]))
        self.normalization.append(bool(kwargs["normalize_embeddings"]))
        return np.ones((len(texts), 384), dtype=np.float32)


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


def test_empty_embedding_input_does_not_load_model():
    settings = Settings()
    manager = EmbeddingModelManager(settings)

    assert EmbeddingService(settings, manager).embed_passages([]) == []
    assert manager._model is None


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
