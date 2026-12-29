from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    title: str | None = Field(default=None, max_length=120)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class RetrievalFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_ids: list[UUID] | None = Field(default=None, max_length=20)
    mime_type: Literal["application/pdf", "text/plain"] | None = None
    created_after: datetime | None = None
    created_before: datetime | None = None

    @field_validator("created_after", "created_before")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("Retrieval date filters must include a timezone.")
        return value

    @field_validator("document_ids")
    @classmethod
    def require_unique_document_ids(cls, value: list[UUID] | None) -> list[UUID] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("Document filters must not contain duplicate IDs.")
        return value

    @model_validator(mode="after")
    def validate_date_range(self) -> "RetrievalFilters":
        if (
            self.created_after is not None
            and self.created_before is not None
            and self.created_after > self.created_before
        ):
            raise ValueError("The retrieval start date must not be after the end date.")
        return self


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    content: str = Field(min_length=1, max_length=8000)
    filters: RetrievalFilters | None = None

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A non-empty message is required.")
        return cleaned


class SourceReference(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_id: str = Field(min_length=1, max_length=32)
    document_id: UUID
    document_title: str = Field(min_length=1, max_length=512)
    page_number: int | None = Field(default=None, ge=1)
    page_numbers: list[int] = Field(default_factory=list)
    chunk_id: UUID
    navigation_url: str | None = Field(default=None, max_length=512)


class RetrievalMetadata(BaseModel):
    result_count: int = Field(ge=0)
    context_source_count: int = Field(ge=0)
    top_k: int = Field(ge=1)
    similarity_threshold: float = Field(ge=0, le=1)
    sufficient_evidence: bool
    retrieval_mode: str | None = None
    query_intent: str | None = None
    ambiguity_detected: bool = False


class ProposedTransaction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["income", "expense"]
    amount: str
    currency: str = "INR"
    category_name: str
    description: str
    occurred_at: str
    confidence_note: str | None = None


class MessageMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sources: list[SourceReference] = Field(default_factory=list)
    retrieval: RetrievalMetadata | None = None
    proposed_transaction: ProposedTransaction | None = None


class ConversationSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    title: str = Field(min_length=1, max_length=120)
    created_at: datetime
    updated_at: datetime


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    role: Literal["user", "assistant"]
    content: str
    metadata: MessageMetadata = Field(default_factory=MessageMetadata)
    created_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationSummary]


class ConversationDetailResponse(ConversationSummary):
    messages: list[ChatMessageResponse]


class SendMessageResponse(BaseModel):
    user_message: ChatMessageResponse
    message: ChatMessageResponse
    sources: list[SourceReference]
    retrieval: RetrievalMetadata
