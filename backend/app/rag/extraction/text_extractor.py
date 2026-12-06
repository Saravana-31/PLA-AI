from app.rag.extraction.pdf_extractor import DocumentExtractionError, ExtractedPage


def extract_text(data: bytes) -> list[ExtractedPage]:
    try:
        text = data.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as error:
        raise DocumentExtractionError("Text files must use UTF-8 encoding.") from error
    if "\x00" in text:
        raise DocumentExtractionError("The text file contains unsupported binary data.")
    if not text.strip():
        raise DocumentExtractionError("The document contains no text.")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return [ExtractedPage(page_number=None, text=normalized)]
