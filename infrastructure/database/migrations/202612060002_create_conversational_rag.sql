create table if not exists public.conversations (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    title text not null default 'New conversation'
        check (pg_catalog.char_length(title) between 1 and 120),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.messages (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid not null references public.conversations (id) on delete cascade,
    user_id uuid not null references auth.users (id) on delete cascade,
    role text not null check (role in ('user', 'assistant')),
    content text not null check (pg_catalog.char_length(pg_catalog.btrim(content)) > 0),
    request_id uuid,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists conversations_user_updated_idx
    on public.conversations (user_id, updated_at desc);
create index if not exists messages_conversation_created_idx
    on public.messages (conversation_id, created_at);
create index if not exists messages_user_id_idx on public.messages (user_id);
create unique index if not exists messages_conversation_request_role_unique
    on public.messages (conversation_id, request_id, role)
    where request_id is not null;

create or replace function public.set_conversation_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at := pg_catalog.now();
    return new;
end;
$$;

revoke all on function public.set_conversation_updated_at() from public, anon, authenticated;

drop trigger if exists conversations_set_updated_at on public.conversations;
create trigger conversations_set_updated_at
before update on public.conversations
for each row
execute function public.set_conversation_updated_at();

alter table public.conversations enable row level security;
alter table public.messages enable row level security;

revoke all on table public.conversations, public.messages from public, anon, authenticated;
grant select, insert, update, delete on public.conversations to authenticated;
grant select, insert, delete on public.messages to authenticated;
grant usage on schema extensions to authenticated;

drop policy if exists "Users can manage their own conversations" on public.conversations;
create policy "Users can manage their own conversations"
on public.conversations
for all
to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "Users can read their own messages" on public.messages;
create policy "Users can read their own messages"
on public.messages
for select
to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.conversations
        where conversations.id = messages.conversation_id
          and conversations.user_id = (select auth.uid())
    )
);

drop policy if exists "Users can append their own conversation messages" on public.messages;
create policy "Users can append their own conversation messages"
on public.messages
for insert
to authenticated
with check (
    (select auth.uid()) = user_id
    and role in ('user', 'assistant')
    and exists (
        select 1
        from public.conversations
        where conversations.id = messages.conversation_id
          and conversations.user_id = (select auth.uid())
    )
);

drop policy if exists "Users can delete their own messages" on public.messages;
create policy "Users can delete their own messages"
on public.messages
for delete
to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.conversations
        where conversations.id = messages.conversation_id
          and conversations.user_id = (select auth.uid())
    )
);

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
    if p_match_count < 1 or p_match_count > 20 then
        raise exception 'Invalid match count.' using errcode = '22023';
    end if;
    if p_similarity_threshold < 0 or p_similarity_threshold > 1 then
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

revoke all on function public.search_document_chunks(extensions.vector, integer, double precision)
    from public, anon;
grant execute on function public.search_document_chunks(extensions.vector, integer, double precision)
    to authenticated;

create or replace function public.append_conversation_exchange(
    p_conversation_id uuid,
    p_request_id uuid,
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
declare
    v_user_id uuid := (select auth.uid());
begin
    if v_user_id is null then
        raise exception 'Authentication is required.' using errcode = '42501';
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
    from public.conversations
    where id = p_conversation_id
      and user_id = v_user_id
    for update;
    if not found then
        raise exception 'Conversation was not found.' using errcode = 'P0002';
    end if;
    if exists (
        select 1
        from public.messages
        where conversation_id = p_conversation_id
          and user_id = v_user_id
          and request_id = p_request_id
    ) then
        if (
            select pg_catalog.count(*)
            from public.messages
            where conversation_id = p_conversation_id
              and user_id = v_user_id
              and request_id = p_request_id
        ) <> 2 then
            raise exception 'This message request identifier is already in use.' using errcode = '23505';
        end if;
        return query
        select message.*
        from public.messages as message
        where message.conversation_id = p_conversation_id
          and message.user_id = v_user_id
          and message.request_id = p_request_id
        order by case when message.role = 'user' then 0 else 1 end;
        return;
    end if;

    update public.conversations
    set title = case
        when title = 'New conversation' then
            pg_catalog.left(coalesce(nullif(pg_catalog.btrim(p_conversation_title), ''), 'New conversation'), 120)
        else title
    end
    where id = p_conversation_id
      and user_id = v_user_id;

    return query
    insert into public.messages (conversation_id, user_id, role, content, request_id, metadata)
    values (p_conversation_id, v_user_id, 'user', p_user_content, p_request_id, '{}'::jsonb)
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
        v_user_id,
        'assistant',
        p_assistant_content,
        p_request_id,
        coalesce(p_assistant_metadata, '{}'::jsonb)
    )
    returning *;
end;
$$;

revoke all on function public.append_conversation_exchange(uuid, uuid, text, text, jsonb, text)
    from public, anon;
grant execute on function public.append_conversation_exchange(uuid, uuid, text, text, jsonb, text)
    to authenticated;

comment on table public.conversations is
    'Private user-owned conversational RAG threads; deleting a thread does not affect documents.';
comment on table public.messages is
    'User and assistant messages with assistant source references in JSON metadata.';
comment on function public.search_document_chunks(extensions.vector, integer, double precision) is
    'Returns cosine-ranked chunks only from completed documents owned by the authenticated user.';
