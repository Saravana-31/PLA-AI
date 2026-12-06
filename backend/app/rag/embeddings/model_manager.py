from threading import Lock
from typing import Any

from app.core.config import Settings


class EmbeddingModelManager:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model: Any | None = None
        self._lock = Lock()
        self._inference_lock = Lock()

    def get_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                try:
                    from sentence_transformers import SentenceTransformer
                except ImportError as error:
                    raise RuntimeError(
                        "Embedding dependencies are missing. Install backend requirements."
                    ) from error
                try:
                    self._model = SentenceTransformer(
                        self._settings.embedding_model_name,
                        device="cpu",
                    )
                except Exception as error:
                    raise RuntimeError("The configured embedding model could not be loaded.") from error
        return self._model

    def encode(self, texts: list[str], *, batch_size: int) -> Any:
        model = self.get_model()
        with self._inference_lock:
            return model.encode(
                texts,
                batch_size=batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
                device="cpu",
            )
