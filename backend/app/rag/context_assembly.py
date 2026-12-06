import json
import re
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.rag.retrieval.retrieval_service import RetrievedChunk
from app.rag.tokenization import Tokenizer, count_tokens_without_length_warning


class ContextSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    document_id: UUID
    document_title: str
    page_number: int | None
    page_numbers: list[int] = Field(default_factory=list)
    chunk_id: UUID
    content: str


class AssembledContext(BaseModel):
    sources: list[ContextSource]
    serialized_sources: str
    token_count: int


class ContextAssemblyService:
    def __init__(self, maximum_tokens: int) -> None:
        self._maximum_tokens = maximum_tokens

    def assemble(self, chunks: list[RetrievedChunk], tokenizer: Tokenizer) -> AssembledContext:
        sources: list[ContextSource] = []
        seen_content: set[str] = set()
        token_count = 0

        for chunk in chunks:
            content = chunk.content.strip()
            normalized = re.sub(r"\s+", " ", content).casefold()
            if not content or normalized in seen_content:
                continue
            pages = self._page_numbers(chunk.metadata, chunk.page_number)
            source = ContextSource(
                source_id=f"source_{len(sources) + 1}",
                document_id=chunk.document_id,
                document_title=chunk.document_title,
                page_number=chunk.page_number,
                page_numbers=pages,
                chunk_id=chunk.chunk_id,
                content=content,
            )
            candidate_sources = [*sources, source]
            serialized_candidate = json.dumps(
                [item.model_dump(mode="json") for item in candidate_sources],
                ensure_ascii=False,
                separators=(",", ":"),
            )
            candidate_token_count = count_tokens_without_length_warning(
                tokenizer,
                serialized_candidate,
            )
            if candidate_token_count > self._maximum_tokens:
                continue
            sources.append(source)
            seen_content.add(normalized)
            token_count = candidate_token_count

        serialized = json.dumps(
            [source.model_dump(mode="json") for source in sources],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return AssembledContext(
            sources=sources,
            serialized_sources=serialized,
            token_count=token_count,
        )

    @staticmethod
    def _page_numbers(metadata: dict[str, Any], page_number: int | None) -> list[int]:
        values = metadata.get("page_numbers")
        if isinstance(values, list):
            page_numbers = {
                value
                for value in values
                if isinstance(value, int) and not isinstance(value, bool) and value > 0
            }
            if page_numbers:
                return sorted(page_numbers)
        return [page_number] if page_number else []
