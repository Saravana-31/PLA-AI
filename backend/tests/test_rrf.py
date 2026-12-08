from uuid import UUID

import pytest

from app.rag.retrieval.retrieval_service import RetrievedChunk
from app.rag.retrieval.rrf import reciprocal_rank_fusion


def chunk(chunk_id: str, *, semantic_match: bool) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id="95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
        document_title="Notes.pdf",
        content=f"passage {chunk_id[-4:]}",
        similarity=0.9 if semantic_match else 0.2,
        semantic_match=semantic_match,
    )


def test_rrf_rewards_agreement_between_rankings():
    shared = chunk("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", semantic_match=True)
    semantic_only = chunk("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", semantic_match=True)
    keyword_copy = shared.model_copy(update={"semantic_match": False, "similarity": 0.1})

    fused = reciprocal_rank_fusion(
        [[semantic_only, shared], [keyword_copy]],
        chunk_id=lambda item: item.chunk_id,
        semantic_match=lambda item: item.semantic_match,
    )

    assert fused[0][0].chunk_id == shared.chunk_id
    assert fused[0][0].semantic_match is True
    assert fused[0][1] > fused[1][1]


def test_keyword_only_ranking_can_produce_results():
    keyword_hit = chunk("b5b8c2f0-98ee-4ed0-b3fa-137c297fe223", semantic_match=False)

    assert reciprocal_rank_fusion(
        [[], [keyword_hit]],
        chunk_id=lambda item: item.chunk_id,
        semantic_match=lambda item: item.semantic_match,
    ) == [(keyword_hit, 1 / 61)]


def test_rrf_deduplicates_ids_within_each_ranking():
    first = chunk("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", semantic_match=True)
    second = chunk("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", semantic_match=False)
    fused = reciprocal_rank_fusion(
        [[second, second, first]],
        chunk_id=lambda item: item.chunk_id,
        semantic_match=lambda item: item.semantic_match,
    )

    assert [item.chunk_id for item, _score in fused] == [second.chunk_id, first.chunk_id]
    assert len(fused) == 2


def test_rrf_breaks_equal_score_ties_by_stable_chunk_id():
    first = chunk("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", semantic_match=True)
    second = chunk("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223", semantic_match=False)
    fused = reciprocal_rank_fusion(
        [[second, first], [first, second]],
        chunk_id=lambda item: item.chunk_id,
        semantic_match=lambda item: item.semantic_match,
    )

    assert [item.chunk_id for item, _score in fused] == sorted(
        [first.chunk_id, second.chunk_id],
        key=str,
    )


def test_rrf_constant_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        reciprocal_rank_fusion(
            [],
            chunk_id=lambda item: UUID(int=0),
            semantic_match=lambda item: True,
            constant=0,
        )
