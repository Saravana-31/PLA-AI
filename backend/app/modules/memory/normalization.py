import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Literal, Sequence

ResolutionOutcome = Literal["exact_match", "probable_match", "new_entity", "needs_review"]

VALID_FACT_CATEGORIES: frozenset[str] = frozenset(
    {
        # Personal information
        "education",
        "employment",
        "technical_skill",
        "certification",
        "project",
        "achievement",
        "personal_preference",
        "personal_goal",
        # Relationship information
        "relationship_observation",
        "interaction_detail",
        "emotional_experience",
        "expressed_appreciation",
        "shared_experience",
        # General knowledge
        "organization",
        "technology",
        "research_topic",
        "document_fact",
        "event_detail",
        "other",
    }
)

CATEGORY_SYNONYMS: dict[str, str] = {
    "skill": "technical_skill",
    "skills": "technical_skill",
    "tech_skill": "technical_skill",
    "work": "employment",
    "job": "employment",
    "career": "employment",
    "relationship": "relationship_observation",
    "interaction": "interaction_detail",
    "emotion": "emotional_experience",
    "appreciation": "expressed_appreciation",
    "general": "other",
}

# Conservative alias map for well-known technical formatting variants only.
CANONICAL_TECH_ALIASES: dict[str, str] = {
    "react": "react.js",
    "reactjs": "react.js",
    "react js": "react.js",
    "react.js": "react.js",
    "node": "node.js",
    "nodejs": "node.js",
    "node js": "node.js",
    "node.js": "node.js",
    "next": "next.js",
    "nextjs": "next.js",
    "next js": "next.js",
    "next.js": "next.js",
    "ts": "typescript",
    "js": "javascript",
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "fastapi": "fastapi",
}

PREDICATE_SYNONYMS: dict[str, str] = {
    "is skilled in": "knows",
    "skilled in": "knows",
    "proficient in": "knows",
    "proficient with": "knows",
    "experienced with": "knows",
    "familiar with": "knows",
    "has skill": "knows",
    "has skills in": "knows",
    "has skill in": "knows",
    "uses": "uses",
    "used": "used",
    "works at": "works_at",
    "employed at": "works_at",
    "worked at": "worked_at",
    "role": "has_role",
    "job title": "has_role",
    "holds role": "has_role",
    "has title": "has_role",
    "completed": "completed",
    "earned": "completed",
    "obtained": "completed",
    "worked on": "worked_on",
}

# Predicates where multiple distinct values for the same subject at the same time are contradictory.
SINGLE_VALUED_PREDICATES: frozenset[str] = frozenset(
    {
        "has_role",
        "works_at",
        "lives_in",
        "born_in",
        "email",
        "phone",
        "current_status",
        "degree",
    }
)


@dataclass(frozen=True)
class EntityResolutionResult:
    outcome: ResolutionOutcome
    matched_entity_id: str | None = None
    candidate_entity_ids: tuple[str, ...] = ()


def normalize_text(value: str) -> str:
    """Normalize Unicode (NFC), collapse whitespace, and trim without stripping Tamil/non-ASCII."""
    nfc = unicodedata.normalize("NFC", value)
    return re.sub(r"\s+", " ", nfc).strip()


def normalize_fact_category(category: str | None) -> str:
    if not category:
        return "other"
    cleaned = re.sub(r"[\s\-]+", "_", normalize_text(category).casefold())
    mapped = CATEGORY_SYNONYMS.get(cleaned, cleaned)
    if mapped in VALID_FACT_CATEGORIES:
        return mapped
    return mapped or "other"


def normalize_entity_name(name: str, entity_type: str) -> str:
    """Normalize entity name conservatively.

    - Preserves Tamil and English Unicode characters.
    - Never merges 'person' entities via aggressive tech alias rules.
    - Applies formatting normalization (casefold + whitespace + punctuation cleanup for tech/skill).
    """
    cleaned = normalize_text(name)
    folded = cleaned.casefold()
    etype = normalize_entity_type(entity_type)
    if etype in {"skill", "technology", "tool", "framework", "language"}:
        compact = re.sub(r"\s+", " ", folded).strip()
        if compact in CANONICAL_TECH_ALIASES:
            return CANONICAL_TECH_ALIASES[compact]
        dot_stripped = re.sub(r"[.\-_]+", "", compact)
        if dot_stripped in CANONICAL_TECH_ALIASES:
            return CANONICAL_TECH_ALIASES[dot_stripped]
    return folded


def normalize_entity_type(entity_type: str) -> str:
    cleaned = normalize_text(entity_type).casefold()
    cleaned = re.sub(r"[\s\-]+", "_", cleaned)
    return cleaned or "other"


def normalize_predicate(predicate: str) -> str:
    cleaned = normalize_text(predicate).casefold()
    if cleaned in PREDICATE_SYNONYMS:
        return PREDICATE_SYNONYMS[cleaned]
    snake = re.sub(r"[\s\-]+", "_", cleaned)
    return PREDICATE_SYNONYMS.get(snake.replace("_", " "), snake)


def normalize_object_value(value: str, object_type: str | None = None) -> str:
    if object_type:
        return normalize_entity_name(value, object_type)
    cleaned = normalize_text(value).casefold()
    if cleaned in CANONICAL_TECH_ALIASES:
        return CANONICAL_TECH_ALIASES[cleaned]
    return cleaned


def is_conservative_entity_match(
    existing_normalized: str,
    existing_aliases: Iterable[str],
    candidate_normalized: str,
    entity_type: str,
) -> bool:
    """Conservative entity matching: exact normalized match or explicit alias match only."""
    if existing_normalized == candidate_normalized:
        return True
    if normalize_entity_type(entity_type) == "person":
        return candidate_normalized in {normalize_text(a).casefold() for a in existing_aliases}
    norm_candidate = normalize_entity_name(candidate_normalized, entity_type)
    if existing_normalized == norm_candidate:
        return True
    return norm_candidate in {
        normalize_entity_name(a, entity_type) for a in existing_aliases
    }


def resolve_entity_match(
    existing_entities: Sequence[dict[str, object]],
    candidate_name: str,
    entity_type: str,
) -> EntityResolutionResult:
    """Resolve an entity safely without destructive auto-merging of ambiguous names.

    Returns:
      - exact_match: normalized name or recorded alias matches exactly.
      - probable_match: single person token-prefix match (e.g. 'Atshaya' vs 'Atshaya K V').
      - needs_review: multiple ambiguous person candidates match.
      - new_entity: no match found.
    """
    etype = normalize_entity_type(entity_type)
    norm_candidate = normalize_entity_name(candidate_name, etype)
    candidate_tokens = [t for t in norm_candidate.split() if t]

    probable_candidates: list[str] = []
    for row in existing_entities:
        eid = str(row.get("id") or "")
        existing_norm = str(row.get("normalized_name") or "")
        raw_aliases = row.get("aliases") if isinstance(row.get("aliases"), list) else []
        alias_values = [
            str(item.get("value"))
            for item in raw_aliases
            if isinstance(item, dict) and isinstance(item.get("value"), str)
        ]
        if is_conservative_entity_match(existing_norm, alias_values, norm_candidate, etype):
            return EntityResolutionResult(outcome="exact_match", matched_entity_id=eid)

        if etype == "person" and candidate_tokens:
            existing_tokens = [t for t in existing_norm.split() if t]
            if existing_tokens and existing_tokens != candidate_tokens:
                shorter, longer = (
                    (candidate_tokens, existing_tokens)
                    if len(candidate_tokens) < len(existing_tokens)
                    else (existing_tokens, candidate_tokens)
                )
                if longer[: len(shorter)] == shorter and len(shorter[0]) >= 3:
                    probable_candidates.append(eid)

    if len(probable_candidates) == 1:
        return EntityResolutionResult(
            outcome="probable_match",
            candidate_entity_ids=(probable_candidates[0],),
        )
    if len(probable_candidates) > 1:
        return EntityResolutionResult(
            outcome="needs_review",
            candidate_entity_ids=tuple(probable_candidates),
        )
    return EntityResolutionResult(outcome="new_entity")


def parse_optional_datetime(value: str | None) -> datetime | None:
    """Parse ISO-8601 date or year string when explicitly present; never invent dates."""
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if re.fullmatch(r"\d{4}", cleaned):
        return datetime(int(cleaned), 1, 1, tzinfo=timezone.utc)
    if re.fullmatch(r"\d{4}-\d{2}", cleaned):
        year, month = cleaned.split("-")
        return datetime(int(year), int(month), 1, tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def classify_fact_relationship(
    *,
    existing_subject_id: str,
    existing_predicate_norm: str,
    existing_object_norm: str,
    existing_valid_from: datetime | None,
    existing_valid_until: datetime | None,
    new_subject_id: str,
    new_predicate_norm: str,
    new_object_norm: str,
    new_valid_from: datetime | None,
    new_valid_until: datetime | None,
    existing_source_date: datetime | None = None,
    new_source_date: datetime | None = None,
) -> str:
    """Classify a candidate fact against an existing fact: 'duplicate', 'conflict', or 'distinct'."""
    if existing_subject_id != new_subject_id or existing_predicate_norm != new_predicate_norm:
        return "distinct"

    if existing_object_norm == new_object_norm:
        if existing_valid_until and new_valid_from and new_valid_from > existing_valid_until:
            return "distinct"
        return "duplicate"

    if existing_predicate_norm not in SINGLE_VALUED_PREDICATES:
        return "distinct"

    if existing_valid_until is not None and new_valid_from is not None:
        if new_valid_from >= existing_valid_until:
            return "distinct"
    if new_valid_until is not None and existing_valid_from is not None:
        if existing_valid_from >= new_valid_until:
            return "distinct"

    # Even when source_date differs (e.g. 2024 vs 2026) without explicit valid_until,
    # flag as conflict so historical context is preserved and user can confirm the transition.
    _ = existing_source_date, new_source_date
    return "conflict"
