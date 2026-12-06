import pytest

from app.evaluation.retrieval_evaluation import (
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


def test_retrieval_metrics_use_expected_sources_and_rank():
    ranked = ["irrelevant", "second", "first"]
    relevant = ["first", "second"]

    assert recall_at_k(ranked, relevant, 2) == 0.5
    assert precision_at_k(ranked, relevant, 2) == 0.5
    assert reciprocal_rank(ranked, relevant) == 0.5


def test_recall_rejects_empty_expected_source_set():
    with pytest.raises(ValueError, match="at least one"):
        recall_at_k([], [], 5)


def test_precision_rejects_non_positive_k():
    with pytest.raises(ValueError, match="positive"):
        precision_at_k([], ["source"], 0)
