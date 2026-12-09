from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DocumentStatus = Literal["uploaded", "processing", "completed", "failed"]


class DocumentResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    filename: str
    mime_type: Literal["application/pdf", "text/plain"]
    file_size: int = Field(ge=0)
    status: DocumentStatus
    total_pages: int | None = Field(default=None, ge=1)
    total_chunks: int = Field(default=0, ge=0)
    error_message: str | None = None
    detected_languages: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(BaseModel):
    document: DocumentResponse
    duplicate: bool = False


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]

