from datetime import datetime, timezone
import json
from unittest.mock import AsyncMock

import pytest

from app.modules.memory.extraction_service import (
    ExtractionChunkInput,
    KnowledgeExtractionService,
)
from app.modules.memory.normalization import (
    classify_fact_relationship,
    is_conservative_entity_match,
    normalize_entity_name,
    normalize_predicate,
    normalize_text,
    parse_optional_datetime,
)
from app.rag.generation.providers import ProviderError


def test_entity_normalization_and_unicode_preservation():
    assert normalize_entity_name("ReactJS", "skill") == "react.js"
    assert normalize_entity_name("React.js", "technology") == "react.js"
    assert normalize_entity_name("  Node   JS ", "technology") == "node.js"
    # Tamil Unicode preserved
    tamil_name = "சரவணன்"
    assert normalize_entity_name(f"  {tamil_name}  ", "person") == tamil_name
    assert normalize_text("தமிழ்   மற்றும்   English") == "தமிழ் மற்றும் English"


def test_conservative_person_matching_prevents_accidental_merge():
    assert is_conservative_entity_match("saravana", [], "saravana", "person") is True
    assert is_conservative_entity_match("saravana", [], "saravanan", "person") is False
    assert is_conservative_entity_match("react.js", ["React"], "reactjs", "skill") is True


def test_fact_dedup_conflict_and_historical_preservation():
    # Duplicate predicate synonym + normalized object
    pred_a = normalize_predicate("knows")
    pred_b = normalize_predicate("is skilled in")
    assert pred_a == pred_b == "knows"

    assert (
        classify_fact_relationship(
            existing_subject_id="e1",
            existing_predicate_norm=pred_a,
            existing_object_norm="react.js",
            existing_valid_from=None,
            existing_valid_until=None,
            new_subject_id="e1",
            new_predicate_norm=pred_b,
            new_object_norm="react.js",
            new_valid_from=None,
            new_valid_until=None,
        )
        == "duplicate"
    )

    # Conflicting single-valued predicate without non-overlapping dates
    assert (
        classify_fact_relationship(
            existing_subject_id="e1",
            existing_predicate_norm="has_role",
            existing_object_norm="software engineer",
            existing_valid_from=None,
            existing_valid_until=None,
            new_subject_id="e1",
            new_predicate_norm="has_role",
            new_object_norm="senior engineer",
            new_valid_from=None,
            new_valid_until=None,
        )
        == "conflict"
    )

    # Historical vs current with explicit non-overlapping validity periods -> distinct
    assert (
        classify_fact_relationship(
            existing_subject_id="e1",
            existing_predicate_norm="has_role",
            existing_object_norm="software engineer",
            existing_valid_from=datetime(2022, 1, 1, tzinfo=timezone.utc),
            existing_valid_until=datetime(2024, 1, 1, tzinfo=timezone.utc),
            new_subject_id="e1",
            new_predicate_norm="has_role",
            new_object_norm="senior engineer",
            new_valid_from=datetime(2024, 2, 1, tzinfo=timezone.utc),
            new_valid_until=None,
        )
        == "distinct"
    )


def test_parse_optional_datetime_never_invents_dates():
    assert parse_optional_datetime(None) is None
    assert parse_optional_datetime("") is None
    assert parse_optional_datetime("not-a-date") is None
    assert parse_optional_datetime("2025").year == 2025


@pytest.mark.anyio
async def test_extraction_validates_tamil_english_and_rejects_malformed():
    provider = AsyncMock()
    provider.complete.return_value = json.dumps(
        {
            "entities": [{"name": "React.js", "entity_type": "skill"}],
            "facts": [
                {
                    "subject": "சரவணன்",
                    "subject_type": "person",
                    "predicate": "knows",
                    "object": "React.js",
                    "object_type": "skill",
                    "category": "technical_skill",
                    "confidence": 0.95,
                    "source_excerpt": "சரவணன் knows React.js",
                }
            ],
            "relationships": [],
        },
        ensure_ascii=False,
    )
    service = KnowledgeExtractionService(provider, retry_delay_seconds=0)
    results = await service.extract_from_document_chunks(
        [ExtractionChunkInput(content="சரவணன் knows React.js", page_number=1)],
        document_title="resume.pdf",
    )
    assert len(results) == 1
    assert results[0][1].facts[0].subject == "சரவணன்"

    # Malformed output is safely rejected
    provider.complete.return_value = "{not valid json"
    bad_results = await service.extract_from_document_chunks(
        [ExtractionChunkInput(content="Some text", page_number=1)],
        document_title="resume.pdf",
    )
    assert bad_results == []


@pytest.mark.anyio
async def test_extraction_skips_questions_and_retries_transient_errors():
    provider = AsyncMock()
    service = KnowledgeExtractionService(provider, max_retries=1, retry_delay_seconds=0)
    question_out = await service.extract_from_user_message("What is my role?")
    assert question_out.facts == []
    provider.complete.assert_not_called()

    provider.complete.side_effect = [
        ProviderError("Temporary outage", 503),
        json.dumps(
            {
                "entities": [],
                "facts": [
                    {
                        "subject": "User",
                        "subject_type": "person",
                        "predicate": "works_at",
                        "object": "Acme Corp",
                        "category": "career",
                        "confidence": 0.9,
                        "source_excerpt": "I work at Acme Corp.",
                    }
                ],
                "relationships": [],
            }
        ),
    ]
    recovered = await service.extract_from_user_message("I work at Acme Corp.")
    assert len(recovered.facts) == 1
    assert provider.complete.call_count == 2


@pytest.mark.anyio
async def test_nested_subject_object_active_passive_and_category_normalization():
    from app.modules.memory.normalization import normalize_fact_category

    provider = AsyncMock()
    provider.complete.return_value = json.dumps(
        {
            "entities": [
                {"name": "Saravana", "entity_type": "person"},
                {"name": "Atshaya", "entity_type": "person"},
            ],
            "facts": [
                {
                    "subject": {"name": "Saravana", "entity_type": "person"},
                    "predicate": "feels_understood_by",
                    "object": {"name": "Atshaya", "entity_type": "person"},
                    "fact_category": "relationship_observation",
                    "confidence": 0.92,
                    "source_excerpt": "I appreciate the way she has made me feel heard and considered.",
                }
            ],
            "relationships": [],
        }
    )
    service = KnowledgeExtractionService(provider, retry_delay_seconds=0)
    results = await service.extract_from_document_chunks(
        [
            ExtractionChunkInput(
                content="I appreciate the way she has made me feel heard and considered.",
                page_number=1,
            )
        ],
        document_title="journal.txt",
    )
    assert len(results) == 1
    fact = results[0][1].facts[0]
    assert fact.subject_name == "Saravana"
    assert fact.object_name == "Atshaya"
    assert fact.resolved_category == "relationship_observation"
    assert normalize_fact_category("relationship") == "relationship_observation"
    assert normalize_fact_category("skill") == "technical_skill"


def test_entity_resolution_outcomes_and_non_over_normalization():
    from app.modules.memory.normalization import resolve_entity_match

    existing = [
        {"id": "e1", "normalized_name": "atshaya", "aliases": []},
        {"id": "e2", "normalized_name": "saravana kumar", "aliases": []},
    ]
    assert resolve_entity_match(existing, "Atshaya", "person").outcome == "exact_match"
    probable = resolve_entity_match(existing, "Atshaya K V", "person")
    assert probable.outcome == "probable_match"
    assert probable.candidate_entity_ids == ("e1",)

    ambiguous = resolve_entity_match(
        [
            {"id": "e1", "normalized_name": "atshaya k", "aliases": []},
            {"id": "e2", "normalized_name": "atshaya v", "aliases": []},
        ],
        "Atshaya",
        "person",
    )
    assert ambiguous.outcome == "needs_review"

    # Materially different predicates ('knows' vs 'used') must not be merged as duplicates
    assert (
        classify_fact_relationship(
            existing_subject_id="e1",
            existing_predicate_norm=normalize_predicate("knows"),
            existing_object_norm="react.js",
            existing_valid_from=None,
            existing_valid_until=None,
            new_subject_id="e1",
            new_predicate_norm=normalize_predicate("used"),
            new_object_norm="react.js",
            new_valid_from=None,
            new_valid_until=None,
        )
        == "distinct"
    )
