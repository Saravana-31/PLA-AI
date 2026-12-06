from dataclasses import dataclass

import fitz


class DocumentExtractionError(ValueError):
    pass


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int | None
    text: str


def extract_pdf(data: bytes) -> list[ExtractedPage]:
    try:
        with fitz.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                raise DocumentExtractionError("Password-protected PDFs are not supported.")
            pages = [
                ExtractedPage(page_number=index + 1, text=page.get_text("text"))
                for index, page in enumerate(document)
            ]
    except DocumentExtractionError:
        raise
    except (fitz.FileDataError, fitz.EmptyFileError, RuntimeError, ValueError) as error:
        raise DocumentExtractionError("The PDF is invalid or could not be opened.") from error

    if not any(page.text.strip() for page in pages):
        raise DocumentExtractionError(
            "This PDF has no selectable text. Scanned documents require OCR, which is not supported yet."
        )
    return pages
