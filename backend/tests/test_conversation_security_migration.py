import re
from pathlib import Path

ORIGINAL_MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "infrastructure"
    / "database"
    / "migrations"
    / "202612060002_create_conversational_rag.sql"
)
CORRECTIVE_MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "infrastructure"
    / "database"
    / "migrations"
    / "202612060003_harden_conversational_rag_security.sql"
)


def _function_body(sql: str, function_name: str) -> str:
    match = re.search(
        rf"create(?: or replace)? function public\.{function_name}\s*\(.*?\)\s*"
        r"returns .*?as \$\$(.*?)\$\$;",
        sql,
        flags=re.IGNORECASE | re.DOTALL,
    )
    assert match is not None, f"Could not find function body for {function_name}."
    return re.sub(r"\s+", " ", match.group(1).lower())


def test_authenticated_cannot_insert_messages_or_execute_append_rpc():
    sql = re.sub(r"\s+", " ", CORRECTIVE_MIGRATION.read_text(encoding="utf-8").lower())

    assert "revoke insert on table public.messages from public, anon, authenticated;" in sql
    assert (
        'drop policy if exists "users can append their own conversation messages" '
        "on public.messages;"
    ) in sql
    assert "'authenticated', 'public.messages', 'insert'" in sql
    assert "'anon', 'public.messages', 'insert'" in sql
    assert "pg_catalog.has_column_privilege(" in sql
    assert "no_client_column_insert_grants" in sql
    assert (
        "'authenticated', 'public.append_conversation_exchange"
        "(uuid,uuid,uuid,text,text,jsonb,text)'::regprocedure, 'execute'"
    ) in sql
    assert (
        "'anon', 'public.append_conversation_exchange"
        "(uuid,uuid,uuid,text,text,jsonb,text)'::regprocedure, 'execute'"
    ) in sql
    assert "as public_can_execute" in sql
    assert re.search(
        r"grant execute on function public\.append_conversation_exchange\("
        r"\s*uuid,\s*uuid,\s*uuid,\s*text,\s*text,\s*jsonb,\s*text\s*\)"
        r"\s*to service_role;",
        sql,
    )
    assert "privilege.grantee = 0 and privilege.privilege_type = 'execute'" in sql


def test_append_invoker_checks_verified_owner_before_writing():
    sql = CORRECTIVE_MIGRATION.read_text(encoding="utf-8")
    body = _function_body(sql, "append_conversation_exchange")
    definition = sql.lower().split("create function public.append_conversation_exchange", 1)[1]
    definition = definition.split("as $$", 1)[0]

    assert "security invoker" in definition
    assert "conversation.id = p_conversation_id and conversation.user_id = p_user_id for update;" in body
    assert body.index("for update;") < body.index("if exists (")
    assert "values (p_conversation_id, p_user_id, 'user', p_user_content" in body
    assert "p_user_id must own the conversation" in sql.lower()
    assert "p_user_id" in sql.split("create function public.append_conversation_exchange", 1)[1].split("returns", 1)[0]
    assert "drop function if exists public.append_conversation_exchange" in sql.lower()
    assert "public.append_conversation_exchange(uuid,uuid,text,text,jsonb,text)" in sql.lower()


def test_retry_and_concurrent_append_keep_request_idempotency_and_locking():
    original_sql = ORIGINAL_MIGRATION.read_text(encoding="utf-8").lower()
    sql = CORRECTIVE_MIGRATION.read_text(encoding="utf-8")
    body = _function_body(sql, "append_conversation_exchange")

    assert "messages_conversation_request_role_unique" in original_sql
    assert "request_id = p_request_id" in body
    assert "count(*)" in body and ") <> 2 then" in body
    assert "order by case when message.role = 'user' then 0 else 1 end" in body
    assert body.index("for update;") < body.index("request_id = p_request_id")


def test_search_function_rejects_null_inputs_and_stays_invoker():
    sql = CORRECTIVE_MIGRATION.read_text(encoding="utf-8").lower()
    body = _function_body(sql, "search_document_chunks")
    definition = sql.split("create or replace function public.search_document_chunks", 1)[1]
    definition = definition.split("as $$", 1)[0]

    assert "security invoker" in definition
    assert "if p_query_embedding is null" in body
    assert "if p_match_count is null" in body
    assert "if p_similarity_threshold is null" in body
