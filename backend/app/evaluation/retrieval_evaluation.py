import json
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import Settings
from app.rag.embeddings.embedding_service import EmbeddingService
from app.rag.embeddings.model_manager import EmbeddingModelManager


def recall_at_k(ranked_ids: list[str], relevant_ids: list[str], k: int) -> float:
    if not relevant_ids:
        raise ValueError("Recall requires at least one expected source.")
    return len(set(ranked_ids[:k]) & set(relevant_ids)) / len(set(relevant_ids))


def precision_at_k(ranked_ids: list[str], relevant_ids: list[str], k: int) -> float:
    if k < 1:
        raise ValueError("K must be positive.")
    return len(set(ranked_ids[:k]) & set(relevant_ids)) / k


def reciprocal_rank(ranked_ids: list[str], relevant_ids: list[str]) -> float:
    relevant = set(relevant_ids)
    return next(
        (1 / rank for rank, source_id in enumerate(ranked_ids, start=1) if source_id in relevant),
        0.0,
    )


def evaluate_dataset(
    dataset: dict[str, Any],
    settings: Settings,
    manager: EmbeddingModelManager,
) -> dict[str, Any]:
    passages = dataset["passages"]
    service = EmbeddingService(settings, manager)
    passage_vectors = np.asarray(
        service.embed_passages([passage["content"] for passage in passages]),
        dtype=np.float32,
    )
    passage_ids = [passage["id"] for passage in passages]
    top_k = int(dataset.get("top_k", settings.retrieval_top_k))
    if not 1 <= top_k <= 20:
        raise ValueError("Evaluation top_k must be between 1 and 20.")
    positive_cases: list[dict[str, Any]] = []
    unsupported_cases: list[dict[str, Any]] = []
    ranked_cases: list[tuple[dict[str, Any], list[tuple[str, float]]]] = []

    for case in dataset["cases"]:
        query = case.get("previous_question", "") + " " + case["question"]
        query_vector = np.asarray(service.embed_query(query.strip()), dtype=np.float32)
        similarities = passage_vectors @ query_vector
        ranked_indices = np.argsort(-similarities)
        ranked_results = [
            (passage_ids[index], float(similarities[index])) for index in ranked_indices
        ]
        ranked_cases.append((case, ranked_results))
        ranked_ids = [
            source_id
            for source_id, score in ranked_results
            if score >= settings.retrieval_similarity_threshold
        ][:top_k]
        relevant_ids = case["expected_sources"]
        result = {
            "id": case["id"],
            "expected_sources": relevant_ids,
            "ranked_sources": ranked_ids,
            "ranked_scores": [
                {"source_id": source_id, "similarity": round(score, 4)}
                for source_id, score in ranked_results[:top_k]
            ],
        }
        if relevant_ids:
            result.update(
                {
                    "recall_at_k": recall_at_k(ranked_ids, relevant_ids, top_k),
                    "precision_at_k": precision_at_k(ranked_ids, relevant_ids, top_k),
                    "reciprocal_rank": reciprocal_rank(ranked_ids, relevant_ids),
                }
            )
            positive_cases.append(result)
        else:
            unsupported_cases.append(result)

    if not positive_cases:
        raise ValueError("Evaluation dataset has no positive retrieval cases.")

    threshold_analysis = []
    for threshold in (0.2, 0.4, 0.6, 0.7, 0.78, 0.79, 0.8, 0.85, 0.9):
        recalls = []
        precisions = []
        reciprocal_ranks = []
        unsupported_hits = 0
        for case, results in ranked_cases:
            ids = [source_id for source_id, score in results if score >= threshold][:top_k]
            if case["expected_sources"]:
                recalls.append(recall_at_k(ids, case["expected_sources"], top_k))
                precisions.append(precision_at_k(ids, case["expected_sources"], top_k))
                reciprocal_ranks.append(reciprocal_rank(ids, case["expected_sources"]))
            elif ids:
                unsupported_hits += 1
        threshold_analysis.append(
            {
                "similarity_threshold": threshold,
                "recall_at_k": sum(recalls) / len(recalls),
                "precision_at_k": sum(precisions) / len(precisions),
                "mrr": sum(reciprocal_ranks) / len(reciprocal_ranks),
                "unsupported_cases_with_retrieval": unsupported_hits,
            }
        )

    return {
        "top_k": top_k,
        "positive_case_count": len(positive_cases),
        "unsupported_case_count": len(unsupported_cases),
        "unsupported_case_with_retrieval_count": sum(
            bool(item["ranked_sources"]) for item in unsupported_cases
        ),
        "recall_at_k": sum(item["recall_at_k"] for item in positive_cases) / len(positive_cases),
        "precision_at_k": sum(item["precision_at_k"] for item in positive_cases)
        / len(positive_cases),
        "mrr": sum(item["reciprocal_rank"] for item in positive_cases) / len(positive_cases),
        "positive_cases": positive_cases,
        "unsupported_cases": unsupported_cases,
        "threshold_analysis": threshold_analysis,
    }


def main() -> None:
    path = Path(__file__).with_name("retrieval_dataset.json")
    dataset = json.loads(path.read_text(encoding="utf-8"))
    settings = Settings()
    manager = EmbeddingModelManager(settings)
    print(json.dumps(evaluate_dataset(dataset, settings, manager), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
