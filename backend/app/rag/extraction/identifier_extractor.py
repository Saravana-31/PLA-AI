import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from app.rag.extraction.pdf_extractor import ExtractedPage
from app.rag.retrieval.identifiers import infer_identifier_type, normalize_identifier

_LONG_NUMERIC_RE = re.compile(r"(?<![A-Za-z0-9])\d{4,24}(?![A-Za-z0-9])")
_ALPHANUM_ID_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:[A-Za-z]{1,8}[-_/]?\d{2,16}(?:[-_/]?[A-Za-z0-9]{1,8})*|\d{2,12}[-_/]?[A-Za-z]{1,6}(?:[-_/]?[A-Za-z0-9]{1,8})*)(?![A-Za-z0-9])"
)
_WRAPPED_NUMERIC_RE = re.compile(
    r"(?P<cue>(?:roll|reg(?:istration)?|hall|ticket|application|app|doc(?:ument)?|ref(?:erence)?|id|number|no|code)[^\n|]{0,24}?)\b(?P<head>\d{3,16})[-\s]*\n\s*(?P<tail>\d{2,16})\b",
    re.IGNORECASE,
)
_ID_CUE_RE = re.compile(
    r"\b(?:roll|reg(?:istration)?|register|hall|ticket|application|app|doc(?:ument)?|ref(?:erence)?|id|number|no|code|seat|uid|enrol(?:lment)?|sl\.?\s*no)\b",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")
_NON_ID_TOKENS = frozenset({"utf8", "e5", "m3", "v2", "v1", "15mb", "16gb", "384d"})

_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
_ENGLISH_RE = re.compile(r"[A-Za-z]")


@dataclass(frozen=True)
class ExtractedIdentifier:
    chunk_index: int
    identifier_type: str
    identifier_value: str
    normalized_value: str
    associated_label: str | None
    associated_value: str | None
    page_number: int | None
    context_text: str
    metadata: dict[str, Any]
    section_heading: str | None = None
    hall_number: str | None = None
    normalized_hall_number: str | None = None
    table_index: int | None = None
    row_index: int | None = None


def detect_text_languages(pages: list[ExtractedPage]) -> list[str]:
    """Detect languages strictly from extracted text characters, never filenames."""
    full_text = "\n".join(page.text for page in pages if page.text)
    tamil_count = len(_TAMIL_RE.findall(full_text))
    kannada_count = len(_KANNADA_RE.findall(full_text))
    english_count = len(_ENGLISH_RE.findall(full_text))
    total_alpha = tamil_count + kannada_count + english_count
    if total_alpha == 0:
        return []

    detected: list[str] = []
    if english_count >= 12 and english_count / total_alpha >= 0.15:
        detected.append("en")
    if tamil_count >= 6 and tamil_count / total_alpha >= 0.05:
        detected.append("ta")
    if kannada_count >= 6 and kannada_count / total_alpha >= 0.05:
        detected.append("kn")

    if not detected:
        dominant = max(
            (("en", english_count), ("ta", tamil_count), ("kn", kannada_count)),
            key=lambda item: item[1],
        )
        if dominant[1] > 0:
            detected.append(dominant[0])
    return detected


def _parse_pipe_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if "|" not in stripped:
        return None
    cells = [cell.strip() for cell in stripped.strip("|").split("|")]
    return cells if len(cells) >= 2 and any(cells) else None


def _extract_tokens_from_text(text: str, cue_context: str) -> list[tuple[str, str]]:
    has_cue = bool(_ID_CUE_RE.search(cue_context))
    results: list[tuple[str, str]] = []
    seen: set[str] = set()

    for match in _ALPHANUM_ID_RE.finditer(text):
        raw = match.group(0).strip()
        if raw.casefold() in _NON_ID_TOKENS:
            continue
        if not (any(ch.isalpha() for ch in raw) and sum(ch.isdigit() for ch in raw) >= 2):
            continue
        norm = normalize_identifier(raw)
        if len(norm) < 4 or norm in seen:
            continue
        seen.add(norm)
        results.append((raw, norm))

    for match in _LONG_NUMERIC_RE.finditer(text):
        raw = match.group(0).strip()
        norm = normalize_identifier(raw)
        if norm in seen:
            continue
        if len(raw) == 4 and _YEAR_RE.match(raw) and not has_cue:
            continue
        if len(raw) < 5 and not has_cue:
            continue
        seen.add(norm)
        results.append((raw, norm))

    return results


def _row_association(
    headers: list[str] | None,
    row_cells: list[str],
    identifier_col_idx: int,
) -> tuple[str | None, str | None, str]:
    pairs: list[str] = []
    associated_parts: list[str] = []
    id_header = (
        headers[identifier_col_idx]
        if headers and identifier_col_idx < len(headers) and headers[identifier_col_idx]
        else None
    )
    for idx, cell in enumerate(row_cells):
        if not cell:
            continue
        header = headers[idx] if headers and idx < len(headers) and headers[idx] else f"Column {idx + 1}"
        pairs.append(f"{header}: {cell}")
        if idx != identifier_col_idx:
            associated_parts.append(f"{header}: {cell}" if headers and idx < len(headers) and headers[idx] else cell)
    associated_value = " | ".join(associated_parts)[:500] if associated_parts else None
    row_context = " | ".join(pairs)[:1200]
    return id_header, associated_value, row_context


def extract_identifiers_from_chunk(
    chunk_index: int,
    content: str,
    page_number: int | None,
    *,
    page_tables: tuple[Any, ...] = (),
) -> list[ExtractedIdentifier]:
    """Extract exact identifiers and row/context associations from a chunk."""
    normalized_content = unicodedata.normalize("NFC", content)
    extracted: list[ExtractedIdentifier] = []
    seen_keys: set[tuple[str, str, int]] = set()
    seen_table_norms: set[str] = set()

    def add_record(
        raw_value: str,
        normalized_value: str,
        identifier_type: str,
        associated_label: str | None,
        associated_value: str | None,
        context_text: str,
        metadata: dict[str, Any],
        *,
        record_page_number: int | None = None,
        section_heading: str | None = None,
        hall_number: str | None = None,
        normalized_hall_number: str | None = None,
        table_index: int | None = None,
        row_index: int | None = None,
    ) -> None:
        effective_page = record_page_number if record_page_number is not None else page_number
        key = (identifier_type, normalized_value, effective_page or 0)
        if key in seen_keys or not context_text.strip():
            return
        seen_keys.add(key)
        extracted.append(
            ExtractedIdentifier(
                chunk_index=chunk_index,
                identifier_type=identifier_type,
                identifier_value=raw_value[:128],
                normalized_value=normalized_value[:128],
                associated_label=associated_label[:128] if associated_label else None,
                associated_value=associated_value[:500] if associated_value else None,
                page_number=effective_page,
                context_text=context_text[:1500],
                metadata=metadata,
                section_heading=section_heading,
                hall_number=hall_number,
                normalized_hall_number=normalized_hall_number,
                table_index=table_index,
                row_index=row_index,
            )
        )

    # 1. Inspect explicit structured tables first if their rows appear in this chunk.
    for table in page_tables:
        headers = list(getattr(table, "headers", ()) or ())
        table_page = getattr(table, "page_number", None)
        section_heading = getattr(table, "section_heading", None)
        hall_number = getattr(table, "hall_number", None)
        norm_hall = getattr(table, "normalized_hall_number", None)
        stated_total = getattr(table, "stated_total", None)
        table_idx = int(getattr(table, "table_index", 0) or 0)
        parent_parts = [
            f"Section: {section_heading}" if section_heading else "",
            f"Hall No.: {hall_number}" if hall_number else "",
            f"Total: {stated_total}" if stated_total is not None else "",
        ]
        parent_prefix = " | ".join(part for part in parent_parts if part)

        for row_idx, row in enumerate(getattr(table, "rows", ()) or ()):
            row_cells = [str(cell).strip() for cell in row]
            joined_row = " | ".join(cell for cell in row_cells if cell)
            if not joined_row or joined_row not in normalized_content:
                continue
            for col_idx, cell in enumerate(row_cells):
                if not cell or set(cell) <= {"*"}:
                    continue
                col_header = headers[col_idx] if col_idx < len(headers) else ""
                row_cue = f"{col_header} {joined_row}"
                for raw, norm in _extract_tokens_from_text(cell, f"{parent_prefix} {row_cue}"):
                    seen_table_norms.add(norm)
                    id_type = infer_identifier_type(row_cue, raw)
                    assoc_label, assoc_val, row_context = _row_association(
                        headers or None,
                        row_cells,
                        col_idx,
                    )
                    if hall_number and not assoc_label:
                        assoc_label = "hall_number"
                    if hall_number:
                        assoc_val = f"Hall No.: {hall_number}" + (f" | {assoc_val}" if assoc_val else "")
                    enriched_context = f"{parent_prefix} | {row_context}" if parent_prefix else row_context
                    add_record(
                        raw,
                        norm,
                        id_type,
                        assoc_label,
                        assoc_val,
                        enriched_context,
                        {
                            "source": "pdf_table",
                            "row_cells": row_cells,
                            "table_index": table_idx,
                            "row_index": row_idx,
                            "hall_number": hall_number,
                            "section_heading": section_heading,
                        },
                        record_page_number=table_page,
                        section_heading=section_heading,
                        hall_number=hall_number,
                        normalized_hall_number=norm_hall,
                        table_index=table_idx,
                        row_index=row_idx,
                    )

    # 2. Inspect pipe-delimited rows and regular lines in the chunk text.
    lines = normalized_content.splitlines()
    active_headers: list[str] | None = None
    for idx, line in enumerate(lines):
        row_cells = _parse_pipe_row(line)
        if row_cells is not None:
            has_digits_in_row = any(re.search(r"\d{3,}", cell) for cell in row_cells)
            if not has_digits_in_row and any(re.search(r"[A-Za-z]", cell) for cell in row_cells):
                active_headers = row_cells
                continue
            for col_idx, cell in enumerate(row_cells):
                header_hint = (
                    active_headers[col_idx]
                    if active_headers and col_idx < len(active_headers)
                    else ""
                )
                for raw, norm in _extract_tokens_from_text(cell, f"{header_hint} {line}"):
                    if norm in seen_table_norms:
                        continue
                    id_type = infer_identifier_type(f"{header_hint} {line}", raw)
                    assoc_label, assoc_val, row_context = _row_association(
                        active_headers,
                        row_cells,
                        col_idx,
                    )
                    add_record(
                        raw,
                        norm,
                        id_type,
                        assoc_label,
                        assoc_val,
                        row_context,
                        {"source": "table_row", "row_cells": row_cells},
                    )
            continue

        active_headers = None
        neighbor_lines = lines[max(0, idx - 1) : min(len(lines), idx + 2)]
        context_block = " | ".join(item.strip() for item in neighbor_lines if item.strip())
        for raw, norm in _extract_tokens_from_text(line, context_block):
            id_type = infer_identifier_type(context_block, raw)
            add_record(
                raw,
                norm,
                id_type,
                None,
                line.strip() if line.strip() != raw else None,
                context_block or line.strip(),
                {"source": "text_line"},
            )

    # 3. Handle identifiers broken across a line break after an identifier label.
    for match in _WRAPPED_NUMERIC_RE.finditer(normalized_content):
        if "|" in match.group(0):
            continue
        raw = f"{match.group('head')}{match.group('tail')}"
        norm = normalize_identifier(raw)
        cue = match.group("cue")
        start = max(0, match.start() - 80)
        end = min(len(normalized_content), match.end() + 120)
        snippet = " ".join(normalized_content[start:end].split())
        id_type = infer_identifier_type(cue, raw)
        add_record(
            raw,
            norm,
            id_type,
            cue.strip(" :|-"),
            snippet,
            snippet,
            {"source": "wrapped_line"},
        )

    return extracted


def extract_structured_rows_from_pages(
    pages: list[ExtractedPage],
    *,
    user_id: str,
    document_id: str,
    chunks: list[Any],
    chunk_id_by_index: dict[int, str],
) -> list[dict[str, Any]]:
    """Build structured table-row records preserving parent section and hall headings."""
    rows_payload: list[dict[str, Any]] = []
    for page in pages:
        if page.page_number is None:
            continue
        page_chunks = [
            chunk
            for chunk in chunks
            if chunk.page_number == page.page_number
            or (getattr(chunk, "page_numbers", None) and page.page_number in chunk.page_numbers)
        ]
        for table in getattr(page, "tables", ()) or ():
            table_idx = int(getattr(table, "table_index", 0) or 0)
            section_heading = getattr(table, "section_heading", None)
            hall_number = getattr(table, "hall_number", None)
            norm_hall = getattr(table, "normalized_hall_number", None)
            stated_total = getattr(table, "stated_total", None)
            col_positions = [
                [float(x0), float(x1)]
                for x0, x1 in (getattr(table, "column_positions", ()) or ())
            ]
            heading_meta = dict(getattr(table, "heading_metadata", {}) or {})

            for row_idx, row in enumerate(getattr(table, "rows", ()) or ()):
                row_cells = [str(cell).strip() for cell in row]
                joined_row = " | ".join(cell for cell in row_cells if cell)
                if not joined_row:
                    continue

                matched_chunk_id: str | None = None
                for chunk in page_chunks:
                    if joined_row in chunk.content:
                        matched_chunk_id = chunk_id_by_index.get(chunk.chunk_index)
                        break
                if matched_chunk_id is None and page_chunks:
                    matched_chunk_id = chunk_id_by_index.get(page_chunks[0].chunk_index)

                row_identifiers: list[str] = []
                seen_row_ids: set[str] = set()
                for cell in row_cells:
                    if not cell or set(cell) <= {"*"}:
                        continue
                    for _, norm in _extract_tokens_from_text(
                        cell,
                        f"{section_heading or ''} {hall_number or ''} {joined_row}",
                    ):
                        if norm not in seen_row_ids:
                            seen_row_ids.add(norm)
                            row_identifiers.append(norm)

                rows_payload.append(
                    {
                        "user_id": user_id,
                        "document_id": document_id,
                        "chunk_id": matched_chunk_id,
                        "page_number": page.page_number,
                        "section_heading": section_heading,
                        "hall_number": hall_number,
                        "normalized_hall_number": norm_hall,
                        "stated_total": stated_total,
                        "table_index": table_idx,
                        "row_index": row_idx,
                        "row_data": row_cells,
                        "column_positions": col_positions,
                        "row_identifiers": row_identifiers,
                        "raw_text": joined_row[:1500],
                        "heading_metadata": heading_meta,
                    }
                )
    return rows_payload
