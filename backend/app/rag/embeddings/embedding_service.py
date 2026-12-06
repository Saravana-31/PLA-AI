from typing import Any

import numpy as np

from app.core.config import Settings
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.tokenization import count_tokens_without_length_warning


class EmbeddingInputTooLong(ValueError):
    pass


def _model_input_limit(model: Any) -> int:
    tokenizer = model.tokenizer
    limits = [
        value
        for value in (
            getattr(model, "max_seq_length", None),
            getattr(tokenizer, "model_max_length", None),
        )
        if isinstance(value, int) and not isinstance(value, bool) and 0 < value < 10_000_000
    ]
    if not limits:
        raise RuntimeError("The embedding model does not expose a finite input token limit.")
    return min(limits)


def content_token_limit(model: Any, prefix: str) -> int:
    tokenizer = model.tokenizer
    maximum = _model_input_limit(model)
    reserved = tokenizer.num_special_tokens_to_add(
        pair=False
    ) + count_tokens_without_length_warning(tokenizer, prefix)
    available = maximum - reserved
    if available < 1:
        raise RuntimeError("The embedding model input limit leaves no room for content.")
    return available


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
        return self._embed(prefixed, input_kind="passage")

    def embed_query(self, query: str) -> list[float]:
        if not query.strip():
            raise ValueError("Cannot generate an embedding for an empty query.")
        vectors = self._embed([f"query: {query.strip()}"], input_kind="query")
        return vectors[0]

    def _embed(self, texts: list[str], *, input_kind: str) -> list[list[float]]:
        if not texts:
            return []
        if any(not text.strip() for text in texts):
            raise ValueError("Cannot generate an embedding for empty text.")
        model = self._model_manager.get_model()
        tokenizer = model.tokenizer
        maximum = _model_input_limit(model)
        special_tokens = tokenizer.num_special_tokens_to_add(pair=False)
        for text in texts:
            token_count = count_tokens_without_length_warning(tokenizer, text) + special_tokens
            if token_count > maximum:
                raise EmbeddingInputTooLong(
                    f"The {input_kind} embedding input exceeds the model limit "
                    f"({token_count} > {maximum} tokens)."
                )
        try:
            vectors = self._model_manager.encode(
                texts,
                batch_size=self._settings.embedding_batch_size,
            )
        except Exception as error:
            raise RuntimeError("Embedding generation failed.") from error

        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.ndim != 2 or matrix.shape != (
            len(texts),
            self._settings.embedding_dimensions,
        ):
            raise RuntimeError("Embedding model returned an unexpected vector dimension.")
        return matrix.tolist()
