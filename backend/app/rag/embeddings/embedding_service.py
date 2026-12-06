from typing import Any

import numpy as np

from app.core.config import Settings
from app.rag.embeddings.model_manager import EmbeddingModelManager


class EmbeddingService:
    def __init__(self, settings: Settings, model_manager: EmbeddingModelManager) -> None:
        self._settings = settings
        self._model_manager = model_manager

    def embed_passages(self, passages: list[str]) -> list[list[float]]:
        if not passages:
            return []
        if any(not passage.strip() for passage in passages):
            raise ValueError("Cannot generate an embedding for empty text.")

        prefixed = [f"passage: {passage}" for passage in passages]
        try:
            vectors = self._model_manager.encode(
                prefixed,
                batch_size=self._settings.embedding_batch_size,
            )
        except Exception as error:
            raise RuntimeError("Embedding generation failed.") from error

        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.ndim != 2 or matrix.shape != (
            len(passages),
            self._settings.embedding_dimensions,
        ):
            raise RuntimeError("Embedding model returned an unexpected vector dimension.")
        return matrix.tolist()
