import json
from pathlib import Path

import pytest

from app.evaluation.retrieval_evaluation import (
    _keyword_ranking,
    precision_at_k,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
)


def test_retrieval_metrics_use_expected_sources_and_rank():
    ranked = ["irrelevant", "second", "first"]
    relevant = ["first", "second"]

    assert recall_at_k(ranked, relevant, 2) == 0.5
    assert precision_at_k(ranked, relevant, 2) == 0.5
    assert reciprocal_rank(ranked, relevant) == 0.5
    assert ndcg_at_k(ranked, relevant, 2) == pytest.approx(0.3868528)


def test_recall_rejects_empty_expected_source_set():
    with pytest.raises(ValueError, match="at least one"):
        recall_at_k([], [], 5)


def test_precision_rejects_non_positive_k():
    with pytest.raises(ValueError, match="positive"):
        precision_at_k([], ["source"], 0)


def test_keyword_fixture_searches_unicode_terms_and_applies_document_filters():
    dataset_path = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "evaluation"
        / "retrieval_dataset.json"
    )
    passages = json.loads(dataset_path.read_text(encoding="utf-8"))["passages"]

    assert _keyword_ranking("multilingual-e5-small", passages, 5)[0] == "embeddings_en"
    assert _keyword_ranking(
        "PDF extraction",
        passages,
        5,
        {"document_ids": ["technical-notes"], "mime_type": "application/pdf"},
    )
    assert "tamil_memory" in _keyword_ranking("தனிப்பட்ட நினைவுகள்", passages, 5)
