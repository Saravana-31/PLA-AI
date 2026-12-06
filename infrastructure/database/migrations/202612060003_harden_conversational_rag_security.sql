begin;

revoke insert on table public.messages from public, anon, authenticated;
grant usage on schema public to service_role;
grant select, update on table public.conversations to service_role;
grant select, insert on table public.messages to service_role;

drop policy if exists "Users can append their own conversation messages" on public.messages;

create or replace function public.search_document_chunks(
    p_query_embedding extensions.vector(384),
    p_match_count integer,
    p_similarity_threshold double precision
)
returns table (
    chunk_id uuid,
    document_id uuid,
    document_title text,
    content text,
    similarity double precision,
    page_number integer,
    metadata jsonb
)
language plpgsql
stable
security invoker
set search_path = ''
as $$
begin
    if p_query_embedding is null then
        raise exception 'Query embedding is required.' using errcode = '22023';
    end if;
    if p_match_count is null or p_match_count < 1 or p_match_count > 20 then
        raise exception 'Invalid match count.' using errcode = '22023';
    end if;
    if p_similarity_threshold is null
       or p_similarity_threshold < 0
       or p_similarity_threshold > 1 then
        raise exception 'Invalid similarity threshold.' using errcode = '22023';
    end if;
    if (select auth.uid()) is null then
        return;
    end if;

    return query
    select
        chunk.id,
        chunk.document_id,
        document.filename,
        chunk.content,
        (1 - (chunk.embedding OPERATOR(extensions.<=>) p_query_embedding))::double precision,
        chunk.page_number,
        chunk.metadata
    from public.document_chunks as chunk
    inner join public.documents as document
        on document.id = chunk.document_id
       and document.user_id = chunk.user_id
    where chunk.user_id = (select auth.uid())
      and document.user_id = (select auth.uid())
      and document.status = 'completed'
      and pg_catalog.char_length(pg_catalog.btrim(chunk.content)) > 0
      and 1 - (chunk.embedding OPERATOR(extensions.<=>) p_query_embedding) >= p_similarity_threshold
    order by chunk.embedding OPERATOR(extensions.<=>) p_query_embedding, chunk.id
    limit p_match_count;
end;
$$;

revoke all on function public.search_document_chunks(
    extensions.vector,
    integer,
    double precision
) from public, anon;
grant execute on function public.search_document_chunks(
    extensions.vector,
    integer,
    double precision
) to authenticated;

drop function if exists public.append_conversation_exchange(
    uuid,
    uuid,
    text,
    text,
    jsonb,
    text
);

create function public.append_conversation_exchange(
    p_conversation_id uuid,
    p_request_id uuid,
    p_user_id uuid,
    p_user_content text,
    p_assistant_content text,
    p_assistant_metadata jsonb,
    p_conversation_title text
)
returns setof public.messages
language plpgsql
security invoker
set search_path = ''
as $$
begin
    if p_conversation_id is null or p_user_id is null then
        raise exception 'Conversation and user identifiers are required.'
            using errcode = '22023';
    end if;
    if p_request_id is null then
        raise exception 'A message request identifier is required.' using errcode = '22023';
    end if;
    if pg_catalog.char_length(pg_catalog.btrim(p_user_content)) not between 1 and 8000 then
        raise exception 'Invalid user message.' using errcode = '22023';
    end if;
    if pg_catalog.char_length(pg_catalog.btrim(p_assistant_content)) not between 1 and 12000 then
        raise exception 'Invalid assistant message.' using errcode = '22023';
    end if;

    perform 1
    from public.conversations as conversation
    where conversation.id = p_conversation_id
      and conversation.user_id = p_user_id
    for update;
    if not found then
        raise exception 'Conversation was not found.' using errcode = 'P0002';
    end if;

    if exists (
        select 1
        from public.messages
        where conversation_id = p_conversation_id
          and user_id = p_user_id
          and request_id = p_request_id
    ) then
        if (
            select pg_catalog.count(*)
            from public.messages
            where conversation_id = p_conversation_id
              and user_id = p_user_id
              and request_id = p_request_id
        ) <> 2 then
            raise exception 'This message request identifier is already in use.'
                using errcode = '23505';
        end if;
        return query
        select message.*
        from public.messages as message
        where message.conversation_id = p_conversation_id
          and message.user_id = p_user_id
          and message.request_id = p_request_id
        order by case when message.role = 'user' then 0 else 1 end;
        return;
    end if;

    update public.conversations
    set title = case
        when title = 'New conversation' then
            pg_catalog.left(
                coalesce(nullif(pg_catalog.btrim(p_conversation_title), ''), 'New conversation'),
                120
            )
        else title
    end
    where id = p_conversation_id
      and user_id = p_user_id;

    return query
    insert into public.messages (conversation_id, user_id, role, content, request_id, metadata)
    values (p_conversation_id, p_user_id, 'user', p_user_content, p_request_id, '{}'::jsonb)
    returning *;

    return query
    insert into public.messages (
        conversation_id,
        user_id,
        role,
        content,
        request_id,
        metadata
    )
    values (
        p_conversation_id,
        p_user_id,
        'assistant',
        p_assistant_content,
        p_request_id,
        coalesce(p_assistant_metadata, '{}'::jsonb)
    )
    returning *;
end;
$$;

alter function public.append_conversation_exchange(
    uuid,
    uuid,
    uuid,
    text,
    text,
    jsonb,
    text
) owner to postgres;
revoke all on function public.append_conversation_exchange(
    uuid,
    uuid,
    uuid,
    text,
    text,
    jsonb,
    text
) from public, anon, authenticated, service_role;
grant execute on function public.append_conversation_exchange(
    uuid,
    uuid,
    uuid,
    text,
    text,
    jsonb,
    text
) to service_role;

comment on function public.append_conversation_exchange(
    uuid,
    uuid,
    uuid,
    text,
    text,
    jsonb,
    text
) is
    'Atomically appends an idempotent user/assistant exchange. Only the trusted backend service_role may execute it; p_user_id must own the conversation.';

do $verify_hardened_conversational_rag$
declare
    v_append_owner name;
    v_append_is_definer boolean;
    v_append_arguments text[];
    v_search_is_definer boolean;
begin
    if pg_catalog.has_table_privilege('authenticated', 'public.messages', 'INSERT')
       or pg_catalog.has_table_privilege('anon', 'public.messages', 'INSERT') then
        raise exception 'authenticated or anon still has direct INSERT privilege on public.messages';
    end if;
    if exists (
        select 1
        from pg_catalog.pg_attribute as attribute
        where attribute.attrelid = 'public.messages'::regclass
          and attribute.attnum > 0
          and not attribute.attisdropped
          and (
              pg_catalog.has_column_privilege(
                  'authenticated',
                  'public.messages',
                  attribute.attname,
                  'INSERT'
              )
              or pg_catalog.has_column_privilege(
                  'anon',
                  'public.messages',
                  attribute.attname,
                  'INSERT'
              )
          )
    ) then
        raise exception 'authenticated or anon still has column-level INSERT privilege on public.messages';
    end if;
    if exists (
        select 1
        from pg_catalog.pg_policies
        where schemaname = 'public'
          and tablename = 'messages'
          and cmd in ('INSERT', 'ALL')
    ) then
        raise exception 'public.messages still has an INSERT-capable RLS policy';
    end if;

    select
        pg_catalog.pg_get_userbyid(procedure.proowner),
        procedure.prosecdef
    into v_append_owner, v_append_is_definer
    from pg_catalog.pg_proc as procedure
    where procedure.oid = 'public.append_conversation_exchange(uuid,uuid,uuid,text,text,jsonb,text)'::regprocedure;
    if v_append_owner is distinct from 'postgres' or v_append_is_definer is distinct from false then
        raise exception 'append_conversation_exchange must be SECURITY INVOKER owned by postgres';
    end if;
    select procedure.proargnames
    into v_append_arguments
    from pg_catalog.pg_proc as procedure
    where procedure.oid = 'public.append_conversation_exchange(uuid,uuid,uuid,text,text,jsonb,text)'::regprocedure;
    if pg_catalog.array_position(v_append_arguments, 'p_user_id') is distinct from 3 then
        raise exception 'append_conversation_exchange must accept p_user_id as its third argument';
    end if;
    if pg_catalog.to_regprocedure(
        'public.append_conversation_exchange(uuid,uuid,text,text,jsonb,text)'
    ) is not null then
        raise exception 'The old append_conversation_exchange signature must be removed';
    end if;
    if pg_catalog.has_function_privilege(
        'authenticated',
        'public.append_conversation_exchange(uuid,uuid,uuid,text,text,jsonb,text)'::regprocedure,
        'EXECUTE'
    ) then
        raise exception 'authenticated can still execute append_conversation_exchange';
    end if;
    if pg_catalog.has_function_privilege(
        'anon',
        'public.append_conversation_exchange(uuid,uuid,uuid,text,text,jsonb,text)'::regprocedure,
        'EXECUTE'
    ) then
        raise exception 'anon can still execute append_conversation_exchange';
    end if;
    if exists (
        select 1
        from pg_catalog.pg_proc as procedure
        cross join lateral pg_catalog.aclexplode(
            coalesce(
                procedure.proacl,
                pg_catalog.acldefault('f', procedure.proowner)
            )
        ) as privilege
        where procedure.oid = 'public.append_conversation_exchange(uuid,uuid,uuid,text,text,jsonb,text)'::regprocedure
          and privilege.grantee = 0
          and privilege.privilege_type = 'EXECUTE'
    ) then
        raise exception 'PUBLIC can still execute append_conversation_exchange';
    end if;
    if not pg_catalog.has_function_privilege(
        'service_role',
        'public.append_conversation_exchange(uuid,uuid,uuid,text,text,jsonb,text)'::regprocedure,
        'EXECUTE'
    ) then
        raise exception 'service_role cannot execute append_conversation_exchange';
    end if;
    if not pg_catalog.has_table_privilege('service_role', 'public.conversations', 'SELECT')
       or not pg_catalog.has_table_privilege('service_role', 'public.conversations', 'UPDATE')
       or not pg_catalog.has_table_privilege('service_role', 'public.messages', 'SELECT')
       or not pg_catalog.has_table_privilege('service_role', 'public.messages', 'INSERT') then
        raise exception 'service_role is missing privileges required by the invoker append RPC';
    end if;

    select procedure.prosecdef
    into v_search_is_definer
    from pg_catalog.pg_proc as procedure
    where procedure.oid = 'public.search_document_chunks(extensions.vector,integer,double precision)'::regprocedure;
    if v_search_is_definer is distinct from false then
        raise exception 'search_document_chunks must remain SECURITY INVOKER';
    end if;
    if not pg_catalog.has_function_privilege(
        'authenticated',
        'public.search_document_chunks(extensions.vector,integer,double precision)'::regprocedure,
        'EXECUTE'
    ) then
        raise exception 'authenticated cannot execute search_document_chunks';
    end if;
    if not pg_catalog.has_table_privilege('authenticated', 'public.documents', 'SELECT')
       or not pg_catalog.has_table_privilege('authenticated', 'public.document_chunks', 'SELECT') then
        raise exception 'Authenticated document read privileges changed unexpectedly';
    end if;
    if not (
        coalesce((
            select relation.relrowsecurity
            from pg_catalog.pg_class as relation
            where relation.oid = 'public.conversations'::regclass
        ), false)
    ) or not (
        coalesce((
            select relation.relrowsecurity
            from pg_catalog.pg_class as relation
            where relation.oid = 'public.messages'::regclass
        ), false)
    ) or not (
        coalesce((
            select relation.relrowsecurity
            from pg_catalog.pg_class as relation
            where relation.oid = 'public.documents'::regclass
        ), false)
    ) or not (
        coalesce((
            select relation.relrowsecurity
            from pg_catalog.pg_class as relation
            where relation.oid = 'public.document_chunks'::regclass
        ), false)
    ) or not (
        coalesce((
            select relation.relrowsecurity
            from pg_catalog.pg_class as relation
            where relation.oid = 'storage.objects'::regclass
        ), false)
    ) then
        raise exception 'RLS must remain enabled for conversation and document data';
    end if;
    if not exists (
        select 1
        from pg_catalog.pg_policies
        where schemaname = 'public'
          and tablename = 'conversations'
          and policyname = 'Users can manage their own conversations'
          and cmd = 'ALL'
          and pg_catalog.strpos(pg_catalog.lower(qual), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'user_id') > 0
          and pg_catalog.strpos(pg_catalog.lower(with_check), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(with_check), 'user_id') > 0
    ) then
        raise exception 'The owner-scoped conversations policy is missing or changed';
    end if;
    if not exists (
        select 1
        from pg_catalog.pg_policies
        where schemaname = 'public'
          and tablename = 'messages'
          and policyname = 'Users can read their own messages'
          and cmd = 'SELECT'
          and pg_catalog.strpos(pg_catalog.lower(qual), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'user_id') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'conversations') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'conversation_id') > 0
    ) then
        raise exception 'The owner-scoped message read policy is missing or changed';
    end if;
    if not exists (
        select 1
        from pg_catalog.pg_policies
        where schemaname = 'public'
          and tablename = 'messages'
          and policyname = 'Users can delete their own messages'
          and cmd = 'DELETE'
          and pg_catalog.strpos(pg_catalog.lower(qual), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'user_id') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'conversations') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'conversation_id') > 0
    ) then
        raise exception 'The owner-scoped message delete policy is missing or changed';
    end if;
    if not exists (
        select 1
        from pg_catalog.pg_policies
        where schemaname = 'public'
          and tablename = 'documents'
          and policyname = 'Users can manage their own documents'
          and cmd = 'ALL'
          and pg_catalog.strpos(pg_catalog.lower(qual), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'user_id') > 0
          and pg_catalog.strpos(pg_catalog.lower(with_check), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(with_check), 'user_id') > 0
    ) then
        raise exception 'The owner-scoped document policy is missing or changed';
    end if;
    if not exists (
        select 1
        from pg_catalog.pg_policies
        where schemaname = 'public'
          and tablename = 'document_chunks'
          and policyname = 'Users can manage their own chunks'
          and cmd = 'ALL'
          and pg_catalog.strpos(pg_catalog.lower(qual), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'user_id') > 0
          and pg_catalog.strpos(pg_catalog.lower(with_check), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(with_check), 'user_id') > 0
    ) then
        raise exception 'The owner-scoped document chunk policy is missing or changed';
    end if;
    if not exists (
        select 1
        from pg_catalog.pg_policies
        where schemaname = 'storage'
          and tablename = 'objects'
          and policyname = 'Users can read their own documents'
          and cmd = 'SELECT'
          and pg_catalog.strpos(pg_catalog.lower(qual), 'auth.uid()') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'bucket_id') > 0
          and pg_catalog.strpos(pg_catalog.lower(qual), 'storage.foldername') > 0
    ) then
        raise exception 'The owner-scoped private document storage policy is missing or changed';
    end if;
    if not exists (
        select 1
        from storage.buckets
        where id = 'personal-documents'
          and public is false
    ) then
        raise exception 'The personal-documents storage bucket must remain private';
    end if;
end;
$verify_hardened_conversational_rag$;

commit;

-- Verification query 1: authenticated must have no direct INSERT privilege.
select
    pg_catalog.has_table_privilege('authenticated', 'public.messages', 'INSERT')
        as authenticated_can_insert_messages,
    pg_catalog.has_table_privilege('anon', 'public.messages', 'INSERT')
        as anon_can_insert_messages,
    not exists (
        select 1
        from pg_catalog.pg_attribute as attribute
        where attribute.attrelid = 'public.messages'::regclass
          and attribute.attnum > 0
          and not attribute.attisdropped
          and (
              pg_catalog.has_column_privilege(
                  'authenticated',
                  'public.messages',
                  attribute.attname,
                  'INSERT'
              )
              or pg_catalog.has_column_privilege(
                  'anon',
                  'public.messages',
                  attribute.attname,
                  'INSERT'
              )
          )
    ) as no_client_column_insert_grants,
    pg_catalog.has_table_privilege('authenticated', 'public.messages', 'SELECT')
        as authenticated_can_read_own_messages,
    pg_catalog.has_table_privilege('authenticated', 'public.messages', 'DELETE')
        as authenticated_can_delete_own_messages;

-- Verification query 2: review owner-scoped RLS policies; messages must have no INSERT policy.
select schemaname, tablename, policyname, roles, cmd, qual, with_check
from pg_catalog.pg_policies
where (schemaname = 'public'
       and tablename in ('conversations', 'messages', 'documents', 'document_chunks'))
   or (schemaname = 'storage' and tablename = 'objects')
order by tablename, policyname;

-- Verification query 3: check function owner, security mode, and execution privileges.
select
    procedure.proname,
    pg_catalog.pg_get_function_identity_arguments(procedure.oid) as identity_arguments,
    pg_catalog.pg_get_userbyid(procedure.proowner) as function_owner,
    procedure.prosecdef as is_security_definer,
    pg_catalog.has_function_privilege(
        'authenticated',
        procedure.oid,
        'EXECUTE'
    ) as authenticated_can_execute,
    pg_catalog.has_function_privilege(
        'anon',
        procedure.oid,
        'EXECUTE'
    ) as anon_can_execute,
    exists (
        select 1
        from pg_catalog.aclexplode(
            coalesce(
                procedure.proacl,
                pg_catalog.acldefault('f', procedure.proowner)
            )
        ) as privilege
        where privilege.grantee = 0
          and privilege.privilege_type = 'EXECUTE'
    ) as public_can_execute,
    pg_catalog.has_function_privilege(
        'service_role',
        procedure.oid,
        'EXECUTE'
    ) as service_role_can_execute,
    procedure.proconfig as function_settings
from pg_catalog.pg_proc as procedure
join pg_catalog.pg_namespace as namespace
  on namespace.oid = procedure.pronamespace
where namespace.nspname = 'public'
  and procedure.proname in ('append_conversation_exchange', 'search_document_chunks')
order by procedure.proname;

-- Verification query 4: RLS must remain enabled on the existing user-data tables.
select
    relation.relname as table_name,
    relation.relrowsecurity as rls_enabled,
    relation.relforcerowsecurity as rls_forced
from pg_catalog.pg_class as relation
where relation.oid in (
    'public.conversations'::regclass,
    'public.messages'::regclass,
    'public.documents'::regclass,
    'public.document_chunks'::regclass,
    'storage.objects'::regclass
)
order by relation.relname;

-- Verification query 5: private document storage must remain private.
select id, public
from storage.buckets
where id = 'personal-documents';
