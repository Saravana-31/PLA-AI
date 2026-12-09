from collections.abc import Callable
from collections.abc import Hashable
from typing import TypeVar

RRF_CONSTANT = 60

Ranked = TypeVar("Ranked")
ChunkId = TypeVar("ChunkId", bound=Hashable)


def reciprocal_rank_fusion(
    rankings: list[list[Ranked]],
    *,
    chunk_id: Callable[[Ranked], ChunkId],
    semantic_match: Callable[[Ranked], bool],
    constant: int = RRF_CONSTANT,
) -> list[tuple[Ranked, float]]:
    if constant < 1:
        raise ValueError("RRF constant must be positive.")
    scores: dict[ChunkId, float] = {}
    selected: dict[ChunkId, Ranked] = {}
    for ranking in rankings:
        ranked_ids: set[ChunkId] = set()
        for rank, item in enumerate(ranking, start=1):
            item_id = chunk_id(item)
            if item_id in ranked_ids:
                continue
            ranked_ids.add(item_id)
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (constant + rank)
            current = selected.get(item_id)
            if current is None or (semantic_match(item) and not semantic_match(current)):
                selected[item_id] = item
    ordered_ids = sorted(scores, key=lambda item_id: (-scores[item_id], str(item_id)))
    return [(selected[item_id], scores[item_id]) for item_id in ordered_ids]
