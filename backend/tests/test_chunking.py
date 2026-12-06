from types import SimpleNamespace

import pytest

from app.rag.chunking.chunker import chunk_pages
from app.rag.extraction.pdf_extractor import ExtractedPage


class CharacterTokenizer:
    def __init__(self) -> None:
        self.backend_tokenizer = self

    def encode(self, text: str, *, add_special_tokens: bool = False) -> SimpleNamespace:
        return SimpleNamespace(
            ids=list(range(len(text))),
            offsets=[(index, index + 1) for index in range(len(text))],
        )


def test_chunks_follow_token_size_and_overlap():
    chunks = chunk_pages(
        [ExtractedPage(page_number=None, text="abcdefghijklmnopqrstuvwxyz")],
        CharacterTokenizer(),
        chunk_size_tokens=10,
        chunk_overlap_tokens=3,
    )

    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2, 3]
    assert chunks[0].content[-3:] == chunks[1].content[:3]
    assert chunks[0].token_count == 10


def test_chunk_metadata_tracks_source_pages():
    chunks = chunk_pages(
        [
            ExtractedPage(page_number=2, text="firstpage"),
            ExtractedPage(page_number=3, text="secondpage"),
        ],
        CharacterTokenizer(),
        chunk_size_tokens=40,
        chunk_overlap_tokens=0,
    )

    assert chunks[0].page_number == 2
    assert chunks[0].page_numbers == [2, 3]


def test_chunker_prefers_a_nearby_paragraph_boundary():
    chunks = chunk_pages(
        [ExtractedPage(page_number=None, text="abcdefghij\n\nklmnopqrst\n\nuvwxyz")],
        CharacterTokenizer(),
        chunk_size_tokens=15,
        chunk_overlap_tokens=3,
    )

    assert chunks[0].content == "abcdefghij"
    assert "klmnopqrst" in chunks[1].content


def test_txt_chunks_have_no_fake_page_number():
    chunks = chunk_pages(
        [ExtractedPage(page_number=None, text="தமிழ் and English")],
        CharacterTokenizer(),
        chunk_size_tokens=50,
        chunk_overlap_tokens=0,
    )

    assert chunks[0].page_number is None
    assert chunks[0].page_numbers == []


@pytest.mark.parametrize(
    ("size", "overlap"),
    [(0, 0), (10, -1), (10, 10)],
)
def test_chunk_configuration_is_validated(size, overlap):
    with pytest.raises(ValueError):
        chunk_pages(
            [ExtractedPage(page_number=1, text="some text")],
            CharacterTokenizer(),
            chunk_size_tokens=size,
            chunk_overlap_tokens=overlap,
        )
