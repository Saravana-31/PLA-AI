from types import SimpleNamespace
from uuid import UUID

from app.rag.context_assembly import ContextAssemblyService
from app.rag.retrieval.retrieval_service import RetrievedChunk

DOCUMENT_ID = UUID("95b8c2f0-98ee-4ed0-b3fa-137c297fe223")


class CharacterTokenizer:
    def __init__(self) -> None:
        self.backend_tokenizer = self

    def encode(self, text: str, *, add_special_tokens: bool = False) -> SimpleNamespace:
        return SimpleNamespace(ids=list(text.encode("utf-8")), offsets=[])


def make_chunk(
    chunk_id: str,
    content: str,
    *,
    page_number: int | None,
    metadata: dict | None = None,
    document_id: UUID = DOCUMENT_ID,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id=document_id,
        document_title="தமிழ் குறிப்புகள்.pdf",
        content=content,
        similarity=0.8,
        page_number=page_number,
        metadata=metadata or {},
    )


def test_context_deduplicates_content_and_preserves_pages_and_unicode():
    chunks = [
        make_chunk(
            "85b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "  வணக்கம்   PLA-AI  ",
            page_number=4,
            metadata={"page_numbers": [4, 5, 5]},
        ),
        make_chunk(
            "a5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "வணக்கம் PLA-AI",
            page_number=5,
        ),
        make_chunk(
            "b5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "Different English passage",
            page_number=7,
        ),
    ]

    context = ContextAssemblyService(10_000).assemble(chunks, CharacterTokenizer())

    assert [source.source_id for source in context.sources] == ["source_1", "source_2"]
    assert context.sources[0].page_numbers == [4, 5]
    assert context.sources[1].page_numbers == [7]
    assert "வணக்கம்" in context.serialized_sources


def test_context_obeys_exact_token_budget_and_keeps_relevant_order():
    chunks = [
        make_chunk(
            "85b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "first",
            page_number=1,
        ),
        make_chunk(
            "a5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "x" * 1000,
            page_number=2,
        ),
    ]

    context = ContextAssemblyService(500).assemble(chunks, CharacterTokenizer())

    assert [source.content for source in context.sources] == ["first"]
    assert context.token_count <= 500


def test_context_round_robins_documents_and_limits_chunks_per_document():
    other_document = UUID("a5b8c2f0-98ee-4ed0-b3fa-137c297fe223")
    chunks = [
        make_chunk("85b8c2f0-98ee-4ed0-b3fa-137c297fe223", "First A passage", page_number=1),
        make_chunk("95b8c2f0-98ee-4ed0-b3fa-137c297fe223", "Second A passage", page_number=2),
        make_chunk(
            "a5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "First B passage",
            page_number=3,
            document_id=other_document,
        ),
    ]

    context = ContextAssemblyService(
        10_000,
        maximum_chunks=3,
        maximum_chunks_per_document=1,
    ).assemble(chunks, CharacterTokenizer())

    assert [source.content for source in context.sources] == [
        "First A passage",
        "First B passage",
    ]


def test_context_skips_near_duplicate_chunks_without_losing_unicode():
    chunks = [
        make_chunk(
            "85b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "தமிழ் தகவல் பாதுகாப்பாக சேமிக்கப்படுகிறது",
            page_number=1,
        ),
        make_chunk(
            "95b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "தமிழ் தகவல் பாதுகாப்பாக சேமிக்கப்படுகிறது இன்று",
            page_number=2,
        ),
        make_chunk(
            "a5b8c2f0-98ee-4ed0-b3fa-137c297fe223",
            "புதிய ஆவணத் தேடல் வசதி",
            page_number=3,
        ),
    ]

    context = ContextAssemblyService(
        10_000,
        maximum_chunks=5,
        maximum_chunks_per_document=5,
        near_duplicate_threshold=0.8,
    ).assemble(chunks, CharacterTokenizer())

    assert [source.page_number for source in context.sources] == [1, 3]
    assert "தமிழ்" in context.serialized_sources
