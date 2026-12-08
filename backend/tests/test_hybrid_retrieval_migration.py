import re
from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "infrastructure"
    / "database"
    / "migrations"
    / "202612080001_hybrid_retrieval.sql"
)
ORIGINAL_SEARCH = (
    Path(__file__).resolve().parents[2]
    / "infrastructure"
    / "database"
    / "migrations"
    / "202612060003_harden_conversational_rag_security.sql"
)


def _function_body(sql: str, function_name: str) -> str:
    match = re.search(
        rf"create or replace function public\.{function_name}\s*\(.*?\)\s*"
        r"returns .*?as \$\$(.*?)\$\$;",
        sql,
        flags=re.IGNORECASE | re.DOTALL,
    )
    assert match is not None, f"Could not find function body for {function_name}."
    return re.sub(r"\s+", " ", match.group(1).lower())


def _definition_header(sql: str, function_name: str) -> str:
    return sql.lower().split(f"create or replace function public.{function_name}", 1)[1].split(
        "as $$",
        1,
    )[0]


def test_migration_leaves_original_semantic_function_untouched():
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    original = ORIGINAL_SEARCH.read_text(encoding="utf-8").lower()

    assert "create or replace function public.search_document_chunks(" not in sql
    assert "drop function if exists public.search_document_chunks" not in sql
    assert "search_document_chunks(extensions.vector,integer,double precision)" in original
    assert "p_match_count > 20" in original
    assert "security invoker" in original
    assert "search_document_chunks signature is missing" in sql


def test_keyword_and_filtered_functions_are_invoker_and_owner_scoped():
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()

    for name in ("search_document_chunks_keyword", "search_document_chunks_filtered"):
        header = _definition_header(sql, name)
        body = _function_body(sql, name)
        assert "security invoker" in header
        assert "set search_path = ''" in header
        assert "if (select auth.uid()) is null then" in body
        assert "chunk.user_id = (select auth.uid())" in body
        assert "document.user_id = (select auth.uid())" in body
        assert "document.status = 'completed'" in body
        assert "p_document_ids" in body
        assert "p_mime_type" in body
        assert "p_created_after" in body
        assert "p_created_before" in body
        assert "security definer" not in header

    assert "to_tsvector('simple'" in lowered
    assert "plainto_tsquery('simple'" in lowered
    assert "pg_catalog.replace(v_tsquery::text, ' & ', ' | ')" in lowered
    assert "pg_catalog.to_tsquery(" in lowered
    assert "using gin (content_tsv)" in lowered
    assert "p_match_count > 20" in lowered
    assert "grant execute on function public.search_document_chunks_keyword" in lowered
    assert "to authenticated;" in lowered
    assert "from public, anon, service_role;" in lowered
    assert "service_role must not execute hybrid retrieval functions" in lowered
    assert "rls must remain enabled for documents and chunks" in lowered


def test_keyword_only_matches_are_not_described_as_sufficient_evidence():
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    assert "a keyword hit is not sufficient evidence by itself" in sql
