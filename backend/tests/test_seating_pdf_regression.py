import asyncio
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pymupdf

from app.core.config import Settings
from app.core.security import VerifiedUser
from app.modules.conversations.conversation_service import ConversationService
from app.rag.chunking.chunker import chunk_pages
from app.rag.extraction.identifier_extractor import (
    extract_identifiers_from_chunk,
    extract_structured_rows_from_pages,
)
from app.rag.extraction.pdf_extractor import extract_pdf
from app.rag.preprocessing.text_cleaner import clean_pages
from app.rag.retrieval.query_understanding import QueryUnderstandingService
from app.rag.retrieval.retrieval_service import RetrievalService

USER = VerifiedUser(id="11111111-1111-4111-8111-111111111111", email="u1@example.com")
DOC_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")

ITP_007_ROLLS = [
    ["2303737824721072", "2303737824721086", "2303737824721095", "2303737824721106"],
    ["2303737824722073", "2303737824721087", "2303737824722096", "2303737824722107"],
    ["2303737824721075", "2303737824721089", "2303737824721097", "2303737824722108"],
    ["2303737824721076", "2303737824721090", "2303737824722101", "2303737824721109"],
    ["2303737824721077", "2303737824721092", "2303737824721102", "2303737824721114"],
    ["2303737824722078", "2303737824722093", "2303737824722105", "2303737824721117"],
    ["2303737824721084", "***", "***", "***"],
]

ITP_009_ROLLS = [
    ["2303737824721119", "2303737824721304", "2303737824322034", "2303737824321051", "2303737824321061"],
    ["2303737824721120", "2303737824321009", "2303737824322035", "2303737824321052", "2303737824322065"],
    ["2303737824721121", "2303737824322021", "2303737824321040", "2303737824322053", "2303737824321066"],
    ["2303737824722122", "2303737824322023", "2303737824322043", "2303737824321055", "2303737824322069"],
    ["2303737824721303", "2303737824322029", "2303737824322045", "2303737824321056", "2303737824322070"],
]

ITP_010_ROLLS = [
    ["2303737824322071", "2303737824322090", "2303737824321111", "2303737824321129", "2303737824321148"],
    ["2303737824322082", "2303737824321091", "2303737824322115", "2303737824322134", "2303737824322150"],
    ["2303737824322083", "2303737824321100", "2303737824322122", "2303737824321135", "2303737824322151"],
    ["2303737824321086", "2303737824321103", "2303737824322124", "2303737824321144", "2303737824321152"],
    ["2303737824322087", "2303737824321110", "2303737824321128", "2303737824321146", "2303737824322159"],
]


class _CharTokenizer:
    def __init__(self) -> None:
        self.backend_tokenizer = self

    def encode(self, text: str, *, add_special_tokens: bool = False) -> SimpleNamespace:
        return SimpleNamespace(ids=list(text), offsets=[(i, i + 1) for i in range(len(text))])


def _draw_table(page: pymupdf.Page, x0: float, y0: float, rows: list[list[str]], col_w: float = 105.0) -> float:
    row_h = 18.0
    for r_idx, row in enumerate(rows):
        for c_idx, cell in enumerate(row):
            rect = pymupdf.Rect(
                x0 + c_idx * col_w,
                y0 + r_idx * row_h,
                x0 + (c_idx + 1) * col_w,
                y0 + (r_idx + 1) * row_h,
            )
            page.draw_rect(rect, color=(0, 0, 0), width=0.8)
            page.insert_text((rect.x0 + 4, rect.y0 + 13), cell, fontsize=8)
    return y0 + len(rows) * row_h


def _build_seating_fixture_pdf() -> bytes:
    """Build a 3-page seating PDF mirroring seating_fn_2e334740.pdf layout & stream order."""
    doc = pymupdf.open()

    # Page 1: ADMIN BLOCK
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((230, 50), "ADMIN BLOCK", fontsize=11)
    p1.insert_text((160, 70), "Hall No. : AB 201", fontsize=9)
    p1.insert_text((350, 70), "Total : 25", fontsize=9)
    _draw_table(p1, 40, 85, [["2303737824322002", "2303737824321016", "2303737824321024", "2303737824321036", "2303737824322057"]])

    # Page 2: IT PARK starts
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((240, 50), "IT PARK", fontsize=11)
    p2.insert_text((160, 70), "Hall No. : ITP 001", fontsize=9)
    p2.insert_text((350, 70), "Total : 25", fontsize=9)
    _draw_table(p2, 40, 85, [["2303737824322054", "2303737824322077", "2303737824321102", "2303737824321127"]])

    # Page 3: ITP 007, ITP 009, ITP 010 on the same page; emit tables BEFORE headings in stream order
    p3 = doc.new_page(width=595, height=842)
    t1_end = _draw_table(p3, 40, 75, ITP_007_ROLLS, col_w=125.0)
    t2_top = t1_end + 55.0
    t2_end = _draw_table(p3, 40, t2_top, ITP_009_ROLLS, col_w=102.0)
    t3_top = t2_end + 55.0
    _draw_table(p3, 40, t3_top, ITP_010_ROLLS, col_w=102.0)

    # Headings emitted later in PDF stream, positioned visually above each table
    p3.insert_text((160, 32), "Hall No. : ITP 007", fontsize=9)
    p3.insert_text((350, 32), "Total : 25", fontsize=9)
    p3.insert_text((140, 46), "Regulation : 2024  Date : 06.11.2026  Session : FN", fontsize=9)
    p3.insert_text((160, 60), "Subject Code : 22ADE11(25)", fontsize=9)

    p3.insert_text((160, t1_end + 16), "Hall No. : ITP 009", fontsize=9)
    p3.insert_text((350, t1_end + 16), "Total : 25", fontsize=9)
    p3.insert_text((140, t1_end + 30), "Regulation : 2024  Date : 06.11.2026  Session : FN", fontsize=9)
    p3.insert_text((160, t1_end + 44), "Subject Code : 22ADE11(6) ,22ADF03(19)", fontsize=9)

    p3.insert_text((160, t2_end + 16), "Hall No. : ITP 010", fontsize=9)
    p3.insert_text((350, t2_end + 16), "Total : 25", fontsize=9)
    p3.insert_text((140, t2_end + 30), "Regulation : 2024  Date : 06.11.2026  Session : FN", fontsize=9)
    p3.insert_text((160, t2_end + 44), "Subject Code : 22ADF03(25)", fontsize=9)

    data = doc.tobytes()
    doc.close()
    return data


def _ingest_fixture():
    pages = clean_pages(extract_pdf(_build_seating_fixture_pdf()))
    chunks = chunk_pages(
        pages,
        _CharTokenizer(),
        chunk_size_tokens=900,
        chunk_overlap_tokens=80,
    )
    chunk_id_by_index = {
        c.chunk_index: f"00000000-0000-4000-8000-{c.chunk_index:012d}" for c in chunks
    }
    structured_rows = extract_structured_rows_from_pages(
        pages,
        user_id=USER.id,
        document_id=str(DOC_ID),
        chunks=chunks,
        chunk_id_by_index=chunk_id_by_index,
    )
    tables_by_page = {}
    for page in pages:
        if page.page_number is not None:
            tables_by_page[page.page_number] = page.tables

    identifiers = []
    for chunk in chunks:
        chunk_pages_list = chunk.page_numbers or (
            [chunk.page_number] if chunk.page_number is not None else []
        )
        page_tables = tuple(
            table for p in chunk_pages_list for table in tables_by_page.get(p, ())
        )
        items = extract_identifiers_from_chunk(
            chunk.chunk_index,
            chunk.content,
            chunk.page_number,
            page_tables=page_tables,
        )
        for item in items:
            identifiers.append((chunk_id_by_index[chunk.chunk_index], item))
    return pages, chunks, structured_rows, identifiers


class _SeatingRestStub:
    def __init__(self, structured_rows, identifiers) -> None:
        self.structured_rows = structured_rows
        self.identifiers = identifiers

    async def request(self, _method, path, user, _access_token, **kwargs):
        if user.id != USER.id:
            return []
        payload = kwargs.get("json") or {}
        if path == "/rest/v1/rpc/search_document_identifiers":
            norms = set(payload.get("p_normalized_values") or [])
            results = []
            for idx, (chunk_id, item) in enumerate(self.identifiers):
                if item.normalized_value in norms:
                    results.append(
                        {
                            "id": f"10000000-0000-4000-8000-{idx:012d}",
                            "document_id": str(DOC_ID),
                            "document_title": "seating_fn_2e334740.pdf",
                            "chunk_id": chunk_id,
                            "identifier_type": item.identifier_type,
                            "identifier_value": item.identifier_value,
                            "normalized_value": item.normalized_value,
                            "page_number": item.page_number,
                            "context_text": item.context_text,
                            "section_heading": item.section_heading,
                            "hall_number": item.hall_number,
                            "normalized_hall_number": item.normalized_hall_number,
                            "similarity": 1.0,
                        }
                    )
            return results
        if path == "/rest/v1/document_chunks":
            return []
        if path == "/rest/v1/rpc/search_hall_structured_rows":
            norm_hall = payload.get("p_normalized_hall_number")
            return [
                {
                    "id": f"20000000-0000-4000-8000-{idx:012d}",
                    "document_title": "seating_fn_2e334740.pdf",
                    **row,
                }
                for idx, row in enumerate(self.structured_rows)
                if row.get("normalized_hall_number") == norm_hall
            ]
        raise AssertionError(f"Unexpected path: {path}")


class _DummyModelManager:
    def get_model(self):
        raise AssertionError("Embeddings should not be called for exact/hall structured lookups.")


def _settings() -> Settings:
    return Settings(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon",
        retrieval_mode="hybrid",
        hybrid_retrieval_enabled=True,
    )


def test_seating_pdf_regression_tests_a_through_f():
    pages, _chunks, structured_rows, identifiers = _ingest_fixture()
    rest = _SeatingRestStub(structured_rows, identifiers)
    service = RetrievalService(_settings(), _DummyModelManager(), rest)

    # Test A & Test D: Find hall number for 2303737824721092 -> ITP 007 on page 3
    res_a = asyncio.run(
        service.orchestrate(USER, "tok", "Find the hall number for roll number 2303737824721092")
    )
    assert res_a.analysis.intent == "exact_identifier"
    assert res_a.evidence.sufficient_evidence is True
    assert len(res_a.evidence.identifier_matches) == 1
    match_a = res_a.evidence.identifier_matches[0]
    assert match_a.hall_number == "ITP 007"
    assert match_a.section_heading == "IT PARK"
    assert match_a.page_number == 3

    # Test B & Test E: List roll numbers in ITP 007 -> exactly 25, zero ITP 010 contamination
    res_b = asyncio.run(
        service.orchestrate(USER, "tok", "List roll numbers in the hall no ITP 007")
    )
    assert res_b.analysis.intent == "hall_roster"
    hall_007 = res_b.evidence.hall_result
    assert hall_007 is not None
    assert hall_007.validation_passed is True
    assert len(hall_007.unique_identifiers) == 25
    assert "2303737824721092" in hall_007.unique_identifiers
    assert hall_007.page_numbers == [3]

    # Test C: List roll numbers in ITP 010 -> exactly 25, completely disjoint from ITP 007
    res_c = asyncio.run(
        service.orchestrate(USER, "tok", "List roll numbers in ITP 010")
    )
    assert res_c.analysis.intent == "hall_roster"
    hall_010 = res_c.evidence.hall_result
    assert hall_010 is not None
    assert hall_010.validation_passed is True
    assert len(hall_010.unique_identifiers) == 25
    assert set(hall_007.unique_identifiers).isdisjoint(set(hall_010.unique_identifiers))

    # Test F: Neighbouring hall ITP 009 on the same Page 3 has zero contamination
    res_f = asyncio.run(
        service.orchestrate(USER, "tok", "List all roll numbers in ITP 009")
    )
    hall_009 = res_f.evidence.hall_result
    assert hall_009 is not None
    assert hall_009.validation_passed is True
    assert len(hall_009.unique_identifiers) == 25
    assert set(hall_009.unique_identifiers).isdisjoint(set(hall_007.unique_identifiers))
    assert set(hall_009.unique_identifiers).isdisjoint(set(hall_010.unique_identifiers))


def test_followup_hall_queries_ignore_trailing_words_and_return_exam_date():
    qu = QueryUnderstandingService()
    queries = [
        ("List all roll numbers in ITP 007.", "ITP 007", "ITP007"),
        ("Mention all roll numbers in ITP 007 and also the date.", "ITP 007", "ITP007"),
        ("Give me the ITP 007 roster and examination date.", "ITP 007", "ITP007"),
        ("Find the roll numbers assigned to hall number ITP 007.", "ITP 007", "ITP007"),
        ("Who are assigned to hall number ITP 007 along with the exam date?", "ITP 007", "ITP007"),
        # Generalization to unrelated hall formats
        ("List all roll numbers in AB 219 A and also the date", "AB 219 A", "AB219A"),
        ("Give me the MTB 206 DH roster and date", "MTB 206 DH", "MTB206DH"),
        ("Mention all roll numbers in SES 105 and exam date", "SES 105", "SES105"),
    ]
    for query_text, expected_hall, expected_norm in queries:
        analysis = qu.analyze(query_text)
        assert analysis.intent == "hall_roster", f"Failed intent for: {query_text}"
        assert analysis.hall_number == expected_hall, f"Failed hall for: {query_text}"
        assert analysis.normalized_hall_number == expected_norm, f"Failed norm for: {query_text}"

    # Verify end-to-end date & 25-roll-number response on the seating fixture
    _pages, _chunks, structured_rows, identifiers = _ingest_fixture()
    rest = _SeatingRestStub(structured_rows, identifiers)
    service = RetrievalService(_settings(), _DummyModelManager(), rest)
    res = asyncio.run(
        service.orchestrate(USER, "tok", "Mention all roll numbers in ITP 007 and also the date")
    )
    assert res.analysis.intent == "hall_roster"
    assert res.analysis.hall_number == "ITP 007"
    hall_result = res.evidence.hall_result
    assert hall_result is not None
    assert hall_result.validation_passed is True
    assert len(hall_result.unique_identifiers) == 25
    assert hall_result.page_numbers == [3]

    answer, sources = ConversationService._build_hall_roster_response(
        hall_result,
        question="Mention all roll numbers in ITP 007 and also the date",
    )
    assert answer.sufficient_evidence is True
    assert "06.11.2026" in answer.answer
    assert "ITP 007" in answer.answer
    assert "2303737824721092" in answer.answer
    assert "2303737824322071" not in answer.answer  # ITP 010 roll must never appear
    assert len(sources) == 1
    assert sources[0].page_number == 3
    assert sources[0].navigation_url == f"/documents?documentId={DOC_ID}&page=3"


def test_migration_0003_enforces_rls_and_security_invoker():
    sql_path = (
        Path(__file__).resolve().parents[2]
        / "infrastructure"
        / "database"
        / "migrations"
        / "202612080003_structured_tables_and_sections.sql"
    )
    sql = sql_path.read_text(encoding="utf-8")
    assert "create table if not exists public.document_structured_rows" in sql
    assert "enable row level security" in sql
    assert "security invoker" in sql
    assert "security definer" not in sql.lower()
    assert "grant execute on function public.search_hall_structured_rows" in sql
