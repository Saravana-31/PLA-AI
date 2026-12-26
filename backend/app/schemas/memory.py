from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

VerificationStatus = Literal[
    "pending_review",
    "confirmed",
    "rejected",
    "archived",
    "conflicted",
]
SourceType = Literal["document", "conversation", "manual"]
ExtractionJobStatus = Literal["pending", "processing", "completed", "failed"]


class ExtractedEntity(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=240)
    entity_type: str = Field(default="other", min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=500)
    aliases: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("name", "entity_type", mode="before")
    @classmethod
    def _strip_text(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Expected string value.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be empty.")
        return cleaned


class ExtractedEntityRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=240)
    entity_type: str = Field(default="other", min_length=1, max_length=64)

    @field_validator("name", "entity_type", mode="before")
    @classmethod
    def _strip_ref_text(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Expected string value.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be empty.")
        return cleaned


class ExtractedFact(BaseModel):
    model_config = ConfigDict(extra="ignore")

    subject: str | ExtractedEntityRef
    subject_type: str = Field(default="other", min_length=1, max_length=64)
    predicate: str = Field(min_length=1, max_length=120)
    object: str | ExtractedEntityRef
    object_type: str | None = Field(default=None, max_length=64)
    category: str = Field(default="other", min_length=1, max_length=80)
    fact_category: str | None = Field(default=None, max_length=80)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    source_excerpt: str = Field(min_length=1, max_length=2000)
    valid_from: str | None = Field(default=None, max_length=64)
    valid_until: str | None = Field(default=None, max_length=64)
    source_date: str | None = Field(default=None, max_length=64)

    @field_validator("predicate", "source_excerpt", "category", mode="before")
    @classmethod
    def _strip_required(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Expected string value.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be empty.")
        return cleaned

    @property
    def subject_name(self) -> str:
        return self.subject.name if isinstance(self.subject, ExtractedEntityRef) else self.subject.strip()

    @property
    def resolved_subject_type(self) -> str:
        if isinstance(self.subject, ExtractedEntityRef):
            return self.subject.entity_type
        return self.subject_type

    @property
    def object_name(self) -> str:
        return self.object.name if isinstance(self.object, ExtractedEntityRef) else self.object.strip()

    @property
    def resolved_object_type(self) -> str | None:
        if isinstance(self.object, ExtractedEntityRef):
            return self.object.entity_type
        return self.object_type

    @property
    def resolved_category(self) -> str:
        raw = (self.fact_category or self.category or "other").strip()
        return raw or "other"


class ExtractedRelationship(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_entity: str = Field(min_length=1, max_length=240)
    target_entity: str = Field(min_length=1, max_length=240)
    relationship_type: str = Field(min_length=1, max_length=120)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    source_excerpt: str = Field(min_length=1, max_length=2000)


class KnowledgeExtractionOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    entities: list[ExtractedEntity] = Field(default_factory=list, max_length=50)
    facts: list[ExtractedFact] = Field(default_factory=list, max_length=50)
    relationships: list[ExtractedRelationship] = Field(default_factory=list, max_length=50)


class EntityAlias(BaseModel):
    value: str
    normalized: str
    source: str | None = None


class MemorySourceResponse(BaseModel):
    id: UUID
    source_type: SourceType
    document_id: UUID | None = None
    chunk_id: UUID | None = None
    conversation_id: UUID | None = None
    message_id: UUID | None = None
    page_number: int | None = None
    source_excerpt: str
    source_reference: str
    source_date: datetime | None = None
    created_at: datetime


class KnowledgeEntitySummary(BaseModel):
    id: UUID
    canonical_name: str
    entity_type: str
    description: str | None = None
    aliases: list[EntityAlias] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class EntityRelationshipResponse(BaseModel):
    id: UUID
    source_entity_id: UUID
    source_entity_name: str | None = None
    target_entity_id: UUID
    target_entity_name: str | None = None
    relationship_type: str
    fact_id: UUID | None = None
    confidence: float
    source_reference: str | None = None
    created_at: datetime


class MemoryFactSummary(BaseModel):
    id: UUID
    subject_entity_id: UUID
    subject_name: str
    subject_type: str
    predicate: str
    object_value: str
    object_entity_id: UUID | None = None
    object_entity_name: str | None = None
    fact_category: str
    confidence: float
    source_type: SourceType
    verification_status: VerificationStatus
    conflict_group_id: UUID | None = None
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    source_date: datetime | None = None
    extracted_at: datetime
    created_at: datetime
    updated_at: datetime
    source_reference: str | None = None
    page_number: int | None = None


class MemoryFactDetail(MemoryFactSummary):
    sources: list[MemorySourceResponse] = Field(default_factory=list)
    relationships: list[EntityRelationshipResponse] = Field(default_factory=list)
    conflicting_facts: list[MemoryFactSummary] = Field(default_factory=list)
    audit_log: list[dict[str, Any]] = Field(default_factory=list)


class MemoryDashboardSummary(BaseModel):
    total_facts: int
    confirmed_facts: int
    pending_review_facts: int
    conflicted_facts: int
    archived_facts: int
    rejected_facts: int


class MemoryListResponse(BaseModel):
    items: list[MemoryFactSummary]
    total: int
    limit: int
    offset: int
    summary: MemoryDashboardSummary


class MemoryEntityListResponse(BaseModel):
    items: list[KnowledgeEntitySummary]
    total: int
    limit: int
    offset: int


class KnowledgeEntityDetail(KnowledgeEntitySummary):
    facts: list[MemoryFactSummary] = Field(default_factory=list)
    relationships: list[EntityRelationshipResponse] = Field(default_factory=list)
    sources: list[MemorySourceResponse] = Field(default_factory=list)


class MemoryUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    predicate: str | None = Field(default=None, min_length=1, max_length=120)
    object_value: str | None = Field(default=None, min_length=1, max_length=1000)
    fact_category: str | None = Field(default=None, min_length=1, max_length=80)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    verification_status: VerificationStatus | None = None


class ConflictResolutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    winning_fact_id: UUID
    other_action: Literal["archive", "reject"] = "archive"


class ExtractionJobResponse(BaseModel):
    id: UUID
    source_type: Literal["document", "conversation"]
    source_id: UUID
    status: ExtractionJobStatus
    error_message: str | None = None
    facts_extracted: int
    entities_extracted: int
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class TriggerDocumentExtractionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    force: bool = False


class TriggerConversationExtractionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    message_id: UUID | None = None
