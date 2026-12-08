import json
import re
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.rag.retrieval.retrieval_service import RetrievedChunk
from app.rag.retrieval.keyword_query import unicode_words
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
    def __init__(
        self,
        maximum_tokens: int,
        maximum_chunks: int = 20,
        maximum_chunks_per_document: int = 20,
        near_duplicate_threshold: float = 0.9,
    ) -> None:
        self._maximum_tokens = maximum_tokens
        self._maximum_chunks = maximum_chunks
        self._maximum_chunks_per_document = maximum_chunks_per_document
        self._near_duplicate_threshold = near_duplicate_threshold

    def assemble(self, chunks: list[RetrievedChunk], tokenizer: Tokenizer) -> AssembledContext:
        sources: list[ContextSource] = []
        selected_chunks = self._diversify(chunks)
        token_count = 0

        for chunk in selected_chunks:
            content = chunk.content.strip()
            if not content:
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

    def _diversify(self, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        by_document: dict[UUID, list[RetrievedChunk]] = {}
        for chunk in chunks:
            by_document.setdefault(chunk.document_id, []).append(chunk)

        selected: list[RetrievedChunk] = []
        seen_ids: set[UUID] = set()
        seen_contents: set[str] = set()
        selected_terms: list[set[str]] = []
        selected_per_document: dict[UUID, int] = {}
        while len(selected) < self._maximum_chunks:
            added_this_round = False
            for document_id in list(by_document):
                if len(selected) >= self._maximum_chunks:
                    break
                if (
                    selected_per_document.get(document_id, 0)
                    >= self._maximum_chunks_per_document
                ):
                    del by_document[document_id]
                    continue
                document_chunks = by_document[document_id]
                while document_chunks:
                    chunk = document_chunks.pop(0)
                    normalized = re.sub(r"\s+", " ", chunk.content.strip()).casefold()
                    if chunk.chunk_id in seen_ids or not normalized or normalized in seen_contents:
                        continue
                    terms = set(unicode_words(normalized))
                    if self._near_duplicate_threshold > 0 and any(
                        self._jaccard(terms, previous) >= self._near_duplicate_threshold
                        for previous in selected_terms
                    ):
                        continue
                    selected.append(chunk)
                    selected_per_document[document_id] = (
                        selected_per_document.get(document_id, 0) + 1
                    )
                    seen_ids.add(chunk.chunk_id)
                    seen_contents.add(normalized)
                    selected_terms.append(terms)
                    added_this_round = True
                    break
                if not document_chunks:
                    del by_document[document_id]
            if not added_this_round:
                break
        return selected

    @staticmethod
    def _jaccard(left: set[str], right: set[str]) -> float:
        if not left or not right:
            return 0.0
        return len(left & right) / len(left | right)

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
