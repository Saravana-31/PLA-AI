from bisect import bisect_left
from dataclasses import dataclass

from app.rag.extraction.pdf_extractor import ExtractedPage
from app.rag.tokenization import (
    Tokenizer,
    count_tokens_without_length_warning,
    encode_without_length_warning,
)


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    content: str
    token_count: int
    page_number: int | None
    page_numbers: list[int]


def chunk_pages(
    pages: list[ExtractedPage],
    tokenizer: Tokenizer,
    *,
    chunk_size_tokens: int = 500,
    chunk_overlap_tokens: int = 80,
) -> list[TextChunk]:
    if chunk_size_tokens < 1:
        raise ValueError("Chunk size must be at least one token.")
    if chunk_overlap_tokens < 0 or chunk_overlap_tokens >= chunk_size_tokens:
        raise ValueError("Chunk overlap must be non-negative and smaller than chunk size.")

    parts: list[str] = []
    page_spans: list[tuple[int, int, int | None]] = []
    cursor = 0
    for page in pages:
        if not page.text.strip():
            continue
        if parts:
            parts.append("\n\n")
            cursor += 2
        start = cursor
        parts.append(page.text)
        cursor += len(page.text)
        page_spans.append((start, cursor, page.page_number))
    document_text = "".join(parts)
    if not document_text.strip():
        return []

    tokenized = encode_without_length_warning(tokenizer, document_text)
    if not tokenized.offsets:
        return []
    offsets = [(int(offset[0]), int(offset[1])) for offset in tokenized.offsets]
    token_ends = [offset[1] for offset in offsets]

    chunks: list[TextChunk] = []
    start_token = 0
    while start_token < len(offsets):
        end_token = min(start_token + chunk_size_tokens, len(offsets))
        if end_token < len(offsets) and end_token - start_token > chunk_overlap_tokens:
            min_boundary_token = start_token + max(
                chunk_overlap_tokens + 1,
                int((end_token - start_token) * 0.75),
            )
            min_boundary_char = offsets[min_boundary_token - 1][0]
            max_boundary_char = offsets[end_token - 1][1]
            paragraph_boundary = document_text.rfind(
                "\n\n",
                min_boundary_char,
                max_boundary_char,
            )
            if paragraph_boundary >= 0:
                adjusted_end = bisect_left(token_ends, paragraph_boundary + 2) + 1
                if min_boundary_token <= adjusted_end <= end_token:
                    end_token = adjusted_end
            else:
                line_boundary = document_text.rfind(
                    "\n",
                    min_boundary_char,
                    max_boundary_char,
                )
                if line_boundary >= 0:
                    adjusted_end = bisect_left(token_ends, line_boundary + 1) + 1
                    if min_boundary_token <= adjusted_end <= end_token:
                        end_token = adjusted_end

        start_char = int(offsets[start_token][0])
        end_char = int(offsets[end_token - 1][1])
        content = document_text[start_char:end_char].strip()
        if not content:
            continue
        pages_in_chunk = [
            page_number
            for page_start, page_end, page_number in page_spans
            if page_number is not None and page_start < end_char and page_end > start_char
        ]
        token_count = count_tokens_without_length_warning(tokenizer, content)
        chunks.append(
            TextChunk(
                chunk_index=len(chunks),
                content=content,
                token_count=token_count,
                page_number=pages_in_chunk[0] if pages_in_chunk else None,
                page_numbers=pages_in_chunk,
            )
        )
        if end_token == len(offsets):
            break
        start_token = max(start_token + 1, end_token - chunk_overlap_tokens)
    return chunks
