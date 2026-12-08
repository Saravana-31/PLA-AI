from collections.abc import Sequence
from threading import Lock
from typing import Any, Protocol, TypeVar


class ChunkLike(Protocol):
    content: str


Chunk = TypeVar("Chunk", bound=ChunkLike)


class CrossEncoderReranker:
    def __init__(self, model_name: str, candidate_limit: int) -> None:
        self._model_name = model_name
        self._candidate_limit = candidate_limit
        self._model: Any | None = None
        self._lock = Lock()

    def rerank(self, query: str, chunks: Sequence[Chunk]) -> list[Chunk]:
        candidates = list(chunks[: self._candidate_limit])
        if not candidates:
            return []
        pairs = [(query, chunk.content) for chunk in candidates]
        with self._lock:
            if self._model is None:
                from sentence_transformers import CrossEncoder

                self._model = CrossEncoder(
                    self._model_name,
                    device="cpu",
                    max_length=512,
                )
            from numpy import asarray, isfinite

            scores = asarray(self._model.predict(pairs, show_progress_bar=False)).reshape(-1)
            if scores.size != len(candidates) or not isfinite(scores).all():
                raise ValueError("The reranker returned invalid scores.")
        ordered = sorted(
            (
                (float(scores[index]), index, chunk)
                for index, chunk in enumerate(candidates)
            ),
            key=lambda item: (-item[0], item[1]),
        )
        return [item[2] for item in ordered]
