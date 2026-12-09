from types import SimpleNamespace

import pymupdf

from app.rag.chunking.chunker import chunk_pages
from app.rag.extraction.identifier_extractor import (
    detect_text_languages,
    extract_identifiers_from_chunk,
)
from app.rag.extraction.pdf_extractor import ExtractedPage, extract_pdf
from app.rag.preprocessing.text_cleaner import clean_pages


class _CharTokenizer:
    def __init__(self) -> None:
        self.backend_tokenizer = self

    def encode(self, text: str, *, add_special_tokens: bool = False) -> SimpleNamespace:
        return SimpleNamespace(ids=list(text), offsets=[(i, i + 1) for i in range(len(text))])


def _build_pdf_with_table(path) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 50), "Examination Hall Allocation")
    x0, y0, col_w, row_h = 50, 80, 150, 28
    rows = [
        ["Roll Number", "Candidate", "Hall"],
        ["002303737824721092", "Arun", "H-204"],
        ["2303737824721093", "Priya", "H-205"],
    ]
    for r_idx, row in enumerate(rows):
        for c_idx, cell in enumerate(row):
            rect = pymupdf.Rect(
                x0 + c_idx * col_w,
                y0 + r_idx * row_h,
                x0 + (c_idx + 1) * col_w,
                y0 + (r_idx + 1) * row_h,
            )
            page.draw_rect(rect, color=(0, 0, 0), width=1)
            page.insert_text((rect.x0 + 6, rect.y0 + 18), cell)
    data = doc.tobytes()
    doc.close()
    path.write_bytes(data)
    return data


def test_pdf_table_extraction_preserves_row_associations_and_leading_zeros(tmp_path):
    pdf_path = tmp_path / "hall_allocation.pdf"
    pdf_bytes = _build_pdf_with_table(pdf_path)

    pages = extract_pdf(pdf_bytes)
    assert len(pages) == 1
    assert "002303737824721092" in pages[0].text
    assert "H-204" in pages[0].text
    assert pages[0].is_scanned_like is False

    cleaned = clean_pages(pages)
    chunks = chunk_pages(
        cleaned,
        _CharTokenizer(),
        chunk_size_tokens=500,
        chunk_overlap_tokens=40,
    )
    assert chunks

    records = extract_identifiers_from_chunk(
        chunk_index=0,
        content=chunks[0].content,
        page_number=1,
        page_tables=pages[0].tables,
    )
    by_value = {item.identifier_value: item for item in records}
    assert "002303737824721092" in by_value
    assert by_value["002303737824721092"].normalized_value == "002303737824721092"
    assert by_value["002303737824721092"].identifier_type == "roll_number"
    assert "H-204" in by_value["002303737824721092"].context_text


def test_pdf_borderless_layout_row_grouping_and_scanned_detection():
    doc = pymupdf.open()
    page1 = doc.new_page(width=595, height=842)
    page1.insert_text((50, 100), "Registration No")
    page1.insert_text((260, 100), "Hall")
    page1.insert_text((50, 125), "9988776655")
    page1.insert_text((260, 125), "Hall-B12")

    page2 = doc.new_page(width=595, height=842)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
    pix.clear_with(200)
    page2.insert_image(pymupdf.Rect(50, 50, 350, 350), pixmap=pix)

    pdf_bytes = doc.tobytes()
    doc.close()

    pages = extract_pdf(pdf_bytes)
    assert len(pages) == 2
    assert "9988776655 | Hall-B12" in pages[0].text
    assert pages[1].is_scanned_like is True
    assert pages[1].has_images is True


def test_identifier_extraction_handles_line_wrap_and_tamil_language_detection():
    wrapped = "Roll No: 230373782472-\n1092\nHall: 12A"
    records = extract_identifiers_from_chunk(
        chunk_index=0,
        content=wrapped,
        page_number=2,
    )
    assert any(r.identifier_value == "2303737824721092" for r in records)

    assert detect_text_languages(
        [ExtractedPage(page_number=1, text="வணக்கம் PostgreSQL database")]
    ) == ["en", "ta"]
    assert detect_text_languages(
        [ExtractedPage(page_number=1, text="Only English text here")]
    ) == ["en"]
    assert detect_text_languages(
        [ExtractedPage(page_number=1, text="தமிழ் மட்டும்")]
    ) == ["ta"]
