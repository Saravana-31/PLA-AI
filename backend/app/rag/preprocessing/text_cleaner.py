import re

from app.rag.extraction.pdf_extractor import ExtractedPage

_HORIZONTAL_WHITESPACE = re.compile(r"[^\S\n]+")
_EXCESS_NEWLINES = re.compile(r"\n{3,}")


def clean_pages(pages: list[ExtractedPage]) -> list[ExtractedPage]:
    cleaned: list[ExtractedPage] = []
    for page in pages:
        text = page.text.replace("\r\n", "\n").replace("\r", "\n")
        text = _HORIZONTAL_WHITESPACE.sub(" ", text)
        text = _EXCESS_NEWLINES.sub("\n\n", text).strip()
        if text:
            cleaned.append(ExtractedPage(page_number=page.page_number, text=text))
    if not cleaned:
        raise ValueError("The document contains no extractable text.")
    return cleaned
