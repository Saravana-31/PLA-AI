import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import Settings
from app.rag.embeddings.embedding_service import EmbeddingService
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.rag.retrieval.keyword_query import keyword_search_query, unicode_words
from app.rag.retrieval.reranker import CrossEncoderReranker
from app.rag.retrieval.rrf import reciprocal_rank_fusion


@dataclass(frozen=True)
class EvaluationPassage:
    id: str
    content: str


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


def ndcg_at_k(ranked_ids: list[str], relevant_ids: list[str], k: int) -> float:
    relevant = set(relevant_ids)
    if not relevant:
        return 0.0
    dcg = sum(
        1 / np.log2(rank + 1)
        for rank, source_id in enumerate(ranked_ids[:k], start=1)
        if source_id in relevant
    )
    ideal_dcg = sum(1 / np.log2(rank + 1) for rank in range(1, min(k, len(relevant)) + 1))
    return float(dcg / ideal_dcg) if ideal_dcg else 0.0


def _keyword_ranking(
    query: str,
    passages: list[dict[str, Any]],
    limit: int,
    filters: dict[str, Any] | None = None,
) -> list[str]:
    keyword_query = keyword_search_query(query)
    query_terms = set(unicode_words(keyword_query.casefold())) if keyword_query else set()
    if not query_terms:
        return []
    scored = []
    for passage in passages:
        if filters and filters.get("document_ids"):
            if passage.get("document_id") not in filters["document_ids"]:
                continue
        if filters and filters.get("mime_type"):
            if passage.get("mime_type") != filters["mime_type"]:
                continue
        passage_terms = set(unicode_words(passage["content"].casefold()))
        overlap = len(query_terms & passage_terms)
        if not overlap:
            continue
        if overlap:
            scored.append((overlap / len(query_terms), passage["id"]))
    scored.sort(key=lambda result: (-result[0], result[1]))
    return [source_id for _, source_id in scored[:limit]]


def _matches_filters(passage: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    if not filters:
        return True
    document_ids = filters.get("document_ids")
    if document_ids and passage.get("document_id") not in document_ids:
        return False
    mime_type = filters.get("mime_type")
    return not mime_type or passage.get("mime_type") == mime_type


def _metrics(
    cases: list[dict[str, Any]],
    rankings: dict[str, list[str]],
    latencies: list[float],
    top_k: int,
) -> dict[str, Any]:
    positives = [case for case in cases if case["expected_sources"]]
    metrics = {
        "recall_at_k": [],
        "precision_at_k": [],
        "mrr": [],
        "ndcg_at_k": [],
    }
    for case in positives:
        ranked = rankings[case["id"]]
        relevant = case["expected_sources"]
        metrics["recall_at_k"].append(recall_at_k(ranked, relevant, top_k))
        metrics["precision_at_k"].append(precision_at_k(ranked, relevant, top_k))
        metrics["mrr"].append(reciprocal_rank(ranked, relevant))
        metrics["ndcg_at_k"].append(ndcg_at_k(ranked, relevant, top_k))
    return {
        name: round(sum(values) / len(values), 4)
        for name, values in metrics.items()
    } | {
        "average_retrieval_latency_ms": round(sum(latencies) / len(latencies), 2)
        if latencies
        else 0.0,
        "positive_case_count": len(positives),
        "unsupported_case_with_retrieval_count": sum(
            bool(rankings[case["id"]])
            for case in cases
            if not case["expected_sources"]
        ),
        "ranked_sources": rankings,
    }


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

    semantic_rankings: dict[str, list[str]] = {}
    hybrid_rankings: dict[str, list[str]] = {}
    reranked_rankings: dict[str, list[str]] = {}
    semantic_latencies: list[float] = []
    hybrid_latencies: list[float] = []
    reranking_latencies: list[float] = []
    reranker = (
        CrossEncoderReranker(settings.reranker_model_name, settings.reranker_candidate_count)
        if settings.effective_retrieval_mode == "hybrid_with_reranking"
        else None
    )

    for case in dataset["cases"]:
        query = " ".join(
            part
            for part in (case.get("previous_question", ""), case["question"])
            if part
        )
        started = time.perf_counter()
        query_vector = np.asarray(service.embed_query(query), dtype=np.float32)
        similarities = passage_vectors @ query_vector
        filters = case.get("filters")
        ranked_indices = np.argsort(-similarities)
        semantic_candidates = [
            (passage_ids[index], float(similarities[index]))
            for index in ranked_indices
            if similarities[index] >= settings.retrieval_similarity_threshold
            and _matches_filters(passages[index], filters)
        ][: settings.semantic_candidate_count]
        semantic_rankings[case["id"]] = [item[0] for item in semantic_candidates[:top_k]]
        semantic_latencies.append((time.perf_counter() - started) * 1000)

        hybrid_started = started
        keyword_ids = _keyword_ranking(
            query,
            passages,
            settings.keyword_candidate_count,
            filters,
        )
        semantic_items = [(source_id, score, True) for source_id, score in semantic_candidates]
        keyword_items = [(source_id, 0.0, False) for source_id in keyword_ids]
        fused = reciprocal_rank_fusion(
            [semantic_items, keyword_items],
            chunk_id=lambda item: item[0],
            semantic_match=lambda item: item[2],
            constant=settings.retrieval_rrf_constant,
        )
        hybrid_rankings[case["id"]] = [item[0][0] for item in fused[:top_k]]
        hybrid_latencies.append((time.perf_counter() - hybrid_started) * 1000)
        if reranker is not None:
            passage_by_id = {passage["id"]: passage["content"] for passage in passages}
            candidates = [
                EvaluationPassage(source_id, passage_by_id[source_id])
                for (source_id, _, _), _ in fused[
                    : settings.reranker_candidate_count
                ]
            ]
            rerank_started = time.perf_counter()
            reranked = reranker.rerank(query, candidates)
            reranking_latencies.append((time.perf_counter() - rerank_started) * 1000)
            reranked_rankings[case["id"]] = [passage.id for passage in reranked[:top_k]]

    return {
        "dataset": "synthetic_manually_labeled",
        "top_k": top_k,
        "keyword_backend": "local Unicode token-overlap emulation, not PostgreSQL",
        "modes": {
            "semantic_only": _metrics(
                dataset["cases"],
                semantic_rankings,
                semantic_latencies,
                top_k,
            ),
            "hybrid_rrf": _metrics(
                dataset["cases"],
                hybrid_rankings,
                hybrid_latencies,
                top_k,
            ),
            **(
                {
                    "hybrid_rrf_reranked": _metrics(
                        dataset["cases"],
                        reranked_rankings,
                        [
                            hybrid_latencies[index] + reranking_latencies[index]
                            for index in range(len(reranking_latencies))
                        ],
                        top_k,
                    )
                }
                if reranker is not None
                else {}
            ),
        },
        "reranking": {
            "enabled_in_application": reranker is not None,
            "measured": reranker is not None,
            "average_reranking_latency_ms": round(
                sum(reranking_latencies) / len(reranking_latencies),
                2,
            )
            if reranking_latencies
            else None,
        },
        "limitations": [
            "The fixture is synthetic and its source IDs are not user document chunk IDs.",
            "Keyword token overlap approximates token matching and does not measure PostgreSQL FTS.",
            "Latency is local ranking latency; it excludes Supabase RPC and network time.",
            "The follow-up case uses the prior question as deterministic context, not an LLM rewrite.",
        ],
    }


def main() -> None:
    path = Path(__file__).with_name("retrieval_dataset.json")
    dataset = json.loads(path.read_text(encoding="utf-8"))
    settings = Settings()
    manager = EmbeddingModelManager(settings)
    print(json.dumps(evaluate_dataset(dataset, settings, manager), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
