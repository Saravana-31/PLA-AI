import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

import pymupdf


class DocumentExtractionError(ValueError):
    pass


_HALL_NO_RE = re.compile(
    r"\bHall\s*(?:No\.?|Number)\s*:\s*([A-Za-z0-9]+(?:\s+[A-Za-z0-9]+){0,3}?)(?=\s*\||\s+Total\s*:|\s*$)",
    re.IGNORECASE,
)
_TOTAL_RE = re.compile(r"\bTotal\s*:\s*(\d{1,5})\b", re.IGNORECASE)
_SECTION_HEADING_RE = re.compile(
    r"^(?:[A-Z0-9&\-\s]{2,40}\b(?:BLOCK|PARK|WING|FLOOR|ANNEX|BUILDING)\b|IT\s+PARK|ADMIN\s+BLOCK|MECHANICAL\s+BLOCK)$"
)
_REGULATION_RE = re.compile(r"\bRegulation\s*:\s*([A-Za-z0-9\-]+)", re.IGNORECASE)
_DATE_RE = re.compile(r"\bDate\s*:\s*([0-9./\-]+)", re.IGNORECASE)
_SESSION_RE = re.compile(r"\bSession\s*:\s*([A-Za-z0-9]+)", re.IGNORECASE)
_SUBJECT_CODE_RE = re.compile(r"\bSubject\s*Code\s*:\s*([^|\n]+)", re.IGNORECASE)


def _normalize_hall_key(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", unicodedata.normalize("NFKC", value).upper())


@dataclass(frozen=True)
class ExtractedTable:
    page_number: int | None
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    table_index: int = 0
    bbox: tuple[float, float, float, float] | None = None
    section_heading: str | None = None
    hall_number: str | None = None
    normalized_hall_number: str | None = None
    stated_total: int | None = None
    column_positions: tuple[tuple[float, float], ...] = ()
    heading_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int | None
    text: str
    tables: tuple[ExtractedTable, ...] = ()
    has_images: bool = False
    is_scanned_like: bool = False


def _clean_cell(value: object) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFC", str(value))
    return " ".join(text.replace("\r\n", "\n").replace("\r", "\n").split())


def _point_in_any_box(x: float, y: float, boxes: list[tuple[float, float, float, float]]) -> bool:
    for x0, y0, x1, y1 in boxes:
        if x0 - 1.0 <= x <= x1 + 1.0 and y0 - 1.0 <= y <= y1 + 1.0:
            return True
    return False


def _looks_like_header_row(row: tuple[str, ...]) -> bool:
    non_empty = [cell for cell in row if cell]
    if not non_empty:
        return False
    if any(
        re.fullmatch(r"\d{6,24}", cell) or re.fullmatch(r"\d{2}[A-Za-z]{2,4}\d{2,4}", cell)
        for cell in non_empty
    ):
        return False
    return any(any(ch.isalpha() for ch in cell) for cell in non_empty)


def _format_table(rows: list[list[object]]) -> tuple[tuple[str, ...], tuple[tuple[str, ...], ...], str]:
    cleaned_rows: list[tuple[str, ...]] = []
    for raw_row in rows:
        cleaned = tuple(_clean_cell(cell) for cell in raw_row)
        if any(cleaned):
            cleaned_rows.append(cleaned)
    if not cleaned_rows:
        return (), (), ""

    width = max(len(row) for row in cleaned_rows)
    padded_rows = tuple(row + ("",) * (width - len(row)) for row in cleaned_rows)
    headers = padded_rows[0] if len(padded_rows) >= 2 and _looks_like_header_row(padded_rows[0]) else ()
    data_rows = padded_rows[1:] if headers else padded_rows
    lines = ["| " + " | ".join(row) + " |" for row in padded_rows]
    return headers, data_rows, "\n".join(lines)


def _parse_gap_heading(
    lines: list[str],
    inherited_section: str | None,
) -> tuple[str | None, str | None, int | None, dict[str, Any]]:
    section = inherited_section
    hall_number: str | None = None
    stated_total: int | None = None
    metadata: dict[str, Any] = {}

    for raw_line in lines:
        cleaned_line = raw_line.strip(" |").strip()
        if not cleaned_line:
            continue
        plain_line = " ".join(cleaned_line.replace("|", " ").split())
        if _SECTION_HEADING_RE.match(plain_line):
            section = plain_line
        hall_match = _HALL_NO_RE.search(raw_line)
        if hall_match:
            hall_number = " ".join(hall_match.group(1).split())
        total_match = _TOTAL_RE.search(raw_line)
        if total_match:
            try:
                stated_total = int(total_match.group(1))
            except ValueError:
                pass
        reg_match = _REGULATION_RE.search(plain_line)
        if reg_match:
            metadata["regulation"] = reg_match.group(1).strip()
        date_match = _DATE_RE.search(plain_line)
        if date_match:
            metadata["date"] = date_match.group(1).strip()
        session_match = _SESSION_RE.search(plain_line)
        if session_match:
            metadata["session"] = session_match.group(1).strip()
        subj_match = _SUBJECT_CODE_RE.search(raw_line)
        if subj_match:
            metadata["subject_code"] = " ".join(subj_match.group(1).replace("|", " ").split())

    return section, hall_number, stated_total, metadata


def _extract_page_preserving_layout(
    page: pymupdf.Page,
    page_number: int,
    *,
    carry_section: str | None = None,
    carry_hall: tuple[str, str | None, int | None, dict[str, Any]] | None = None,
) -> tuple[ExtractedPage, str | None, tuple[str, str | None, int | None, dict[str, Any]] | None]:
    has_images = bool(page.get_images(full=False))
    table_boxes: list[tuple[float, float, float, float]] = []
    raw_table_records: list[
        tuple[
            tuple[float, float, float, float],
            tuple[str, ...],
            tuple[tuple[str, ...], ...],
            str,
            tuple[tuple[float, float], ...],
        ]
    ] = []

    try:
        finder = page.find_tables()
        detected_tables = list(getattr(finder, "tables", ()) or ())
    except Exception:
        detected_tables = []

    for table in detected_tables:
        try:
            raw_rows = table.extract() or []
            bbox = tuple(float(coord) for coord in table.bbox)
        except Exception:
            continue
        headers, data_rows, formatted = _format_table(raw_rows)
        if not formatted:
            continue
        col_positions: list[tuple[float, float]] = []
        try:
            for cell in getattr(table, "cells", ()) or ():
                if len(cell) >= 4:
                    col_positions.append((round(float(cell[0]), 1), round(float(cell[2]), 1)))
        except Exception:
            col_positions = []
        unique_cols = tuple(sorted(set(col_positions)))[:20]
        box = (bbox[0], bbox[1], bbox[2], bbox[3])
        table_boxes.append(box)
        raw_table_records.append((box, headers, data_rows, formatted, unique_cols))

    raw_table_records.sort(key=lambda item: (item[0][1], item[0][0]))

    # Extract non-table text in reading order while grouping spans on the same horizontal row.
    try:
        page_dict = page.get_text("dict", sort=True)
    except Exception:
        fallback_text = unicodedata.normalize("NFC", page.get_text("text") or "")
        fallback_tables = tuple(
            ExtractedTable(
                page_number=page_number,
                headers=headers,
                rows=data_rows,
                table_index=idx,
                bbox=box,
                column_positions=col_pos,
            )
            for idx, (box, headers, data_rows, _, col_pos) in enumerate(raw_table_records)
        )
        return (
            ExtractedPage(
                page_number=page_number,
                text=fallback_text,
                tables=fallback_tables,
                has_images=has_images,
                is_scanned_like=has_images and len(fallback_text.strip()) < 30,
            ),
            carry_section,
            carry_hall,
        )

    spans: list[tuple[float, float, float, float, str]] = []
    for block in page_dict.get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                raw_text = unicodedata.normalize("NFC", str(span.get("text", "")))
                if not raw_text.strip():
                    continue
                bbox = span.get("bbox", (0.0, 0.0, 0.0, 0.0))
                x0, y0, x1, y1 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
                cx = (x0 + x1) / 2.0
                cy = (y0 + y1) / 2.0
                if table_boxes and _point_in_any_box(cx, cy, table_boxes):
                    continue
                spans.append((y0, x0, x1, y1, raw_text))

    spans.sort(key=lambda item: (round(item[0], 1), item[1]))

    row_groups: list[list[tuple[float, float, float, float, str]]] = []
    for span in spans:
        if not row_groups:
            row_groups.append([span])
            continue
        anchor_y = row_groups[-1][0][0]
        if abs(span[0] - anchor_y) <= 3.5:
            row_groups[-1].append(span)
        else:
            row_groups.append([span])

    non_table_rows: list[tuple[float, float, float, str]] = []
    for group in row_groups:
        group.sort(key=lambda item: item[1])
        row_y0 = min(item[0] for item in group)
        row_y1 = max(item[3] for item in group)
        row_x = min(item[1] for item in group)
        parts: list[str] = []
        column_breaks = 0
        previous_x1: float | None = None
        for _, x0, x1, _, text in group:
            cleaned_fragment = " ".join(text.split())
            if not cleaned_fragment:
                continue
            if previous_x1 is not None:
                gap = x0 - previous_x1
                if gap >= 16.0:
                    parts.append(" | ")
                    column_breaks += 1
                elif gap >= 1.5 and not parts[-1].endswith(" "):
                    parts.append(" ")
            parts.append(cleaned_fragment)
            previous_x1 = max(previous_x1 or x1, x1)
        row_text = "".join(parts).strip()
        if row_text:
            if column_breaks >= 1:
                row_text = f"| {row_text} |"
            non_table_rows.append((row_y0, row_y1, row_x, row_text))

    # Associate each table with its immediately preceding vertical section & hall heading.
    extracted_tables: list[ExtractedTable] = []
    positioned_elements: list[tuple[float, float, str]] = [
        (y0, x0, text) for y0, _, x0, text in non_table_rows
    ]
    current_section = carry_section
    last_hall_info = carry_hall
    prev_table_bottom = -1.0

    for table_idx, (box, headers, data_rows, formatted, col_pos) in enumerate(raw_table_records):
        gap_lines = [
            text
            for y0, y1, _, text in non_table_rows
            if y0 >= prev_table_bottom - 2.0 and y1 <= box[1] + 4.0
        ]
        section, hall_number, stated_total, heading_meta = _parse_gap_heading(
            gap_lines,
            current_section,
        )
        current_section = section
        if hall_number is None and table_idx == 0 and last_hall_info is not None and not gap_lines:
            hall_number, section, stated_total, inherited_meta = last_hall_info
            heading_meta = {**inherited_meta, "continued_from_page": page_number - 1}

        norm_hall = _normalize_hall_key(hall_number) if hall_number else None
        if hall_number:
            last_hall_info = (hall_number, section, stated_total, heading_meta)
        else:
            last_hall_info = None

        extracted_tables.append(
            ExtractedTable(
                page_number=page_number,
                headers=headers,
                rows=data_rows,
                table_index=table_idx,
                bbox=box,
                section_heading=section,
                hall_number=hall_number,
                normalized_hall_number=norm_hall,
                stated_total=stated_total,
                column_positions=col_pos,
                heading_metadata=heading_meta,
            )
        )
        positioned_elements.append((box[1], box[0], formatted))
        prev_table_bottom = box[3]

    positioned_elements.sort(key=lambda item: (item[0], item[1]))
    combined_lines: list[str] = []
    prev_y: float | None = None
    for y0, _, text in positioned_elements:
        if prev_y is not None and (y0 - prev_y) > 18.0 and combined_lines:
            combined_lines.append("")
        combined_lines.append(text)
        prev_y = y0

    combined_text = "\n".join(combined_lines).strip()
    return (
        ExtractedPage(
            page_number=page_number,
            text=combined_text,
            tables=tuple(extracted_tables),
            has_images=has_images,
            is_scanned_like=has_images and len(combined_text) < 30,
        ),
        current_section,
        last_hall_info,
    )


def extract_pdf(data: bytes) -> list[ExtractedPage]:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                raise DocumentExtractionError("Password-protected PDFs are not supported.")
            pages: list[ExtractedPage] = []
            carry_section: str | None = None
            carry_hall: tuple[str, str | None, int | None, dict[str, Any]] | None = None
            for index, page in enumerate(document):
                extracted, carry_section, carry_hall = _extract_page_preserving_layout(
                    page,
                    index + 1,
                    carry_section=carry_section,
                    carry_hall=carry_hall,
                )
                pages.append(extracted)
    except DocumentExtractionError:
        raise
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, RuntimeError, ValueError) as error:
        raise DocumentExtractionError("The PDF is invalid or could not be opened.") from error

    if not any(page.text.strip() for page in pages):
        raise DocumentExtractionError(
            "This PDF has no selectable text. Scanned documents require OCR, which is not supported yet."
        )
    return pages
