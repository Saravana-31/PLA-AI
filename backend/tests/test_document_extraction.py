import fitz
import pytest

from app.rag.extraction.pdf_extractor import DocumentExtractionError, extract_pdf
from app.rag.extraction.text_extractor import extract_text
from app.rag.preprocessing.text_cleaner import clean_pages


def create_pdf(*page_texts: str) -> bytes:
    document = fitz.open()
    for text in page_texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    content = document.tobytes()
    document.close()
    return content


def test_extract_pdf_preserves_page_numbers_and_text():
    pages = extract_pdf(create_pdf("First page", "Second page"))

    assert [(page.page_number, page.text.strip()) for page in pages] == [
        (1, "First page"),
        (2, "Second page"),
    ]


def test_invalid_and_textless_pdf_are_rejected():
    with pytest.raises(DocumentExtractionError, match="invalid"):
        extract_pdf(b"not a pdf")
    with pytest.raises(DocumentExtractionError, match="OCR"):
        extract_pdf(create_pdf("", ""))


def test_extract_text_accepts_bom_and_tamil_and_normalizes_line_endings():
    pages = extract_text("\ufeffவணக்கம்\r\nPLA-AI".encode("utf-8"))

    assert pages[0].page_number is None
    assert pages[0].text == "வணக்கம்\nPLA-AI"


@pytest.mark.parametrize("content", [b"", b"   \r\n", b"\xff\xfe", b"a\x00b"])
def test_extract_text_rejects_empty_or_unsupported_content(content):
    with pytest.raises(DocumentExtractionError):
        extract_text(content)


def test_cleaning_preserves_unicode_paragraphs_and_page_numbers():
    pages = clean_pages(
        [
            type("Page", (), {"page_number": 3, "text": "தமிழ்   text\r\n\r\n\r\n next"})(),
        ]
    )

    assert pages[0].page_number == 3
    assert pages[0].text == "தமிழ் text\n\n next"
