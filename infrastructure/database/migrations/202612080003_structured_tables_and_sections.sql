-- Forward-only migration for structured PDF table rows and parent-section/hall associations.
-- Run once in the Supabase SQL Editor after 202612080002_intelligent_retrieval_upgrade.sql.

begin;

create table if not exists public.document_structured_rows (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    document_id uuid not null references public.documents (id) on delete cascade,
    chunk_id uuid references public.document_chunks (id) on delete set null,
    page_number integer not null check (page_number >= 1),
    section_heading text,
    hall_number text,
    normalized_hall_number text,
    stated_total integer check (stated_total is null or stated_total >= 0),
    table_index integer not null default 0 check (table_index >= 0),
    row_index integer not null default 0 check (row_index >= 0),
    row_data jsonb not null default '[]'::jsonb,
    column_positions jsonb not null default '[]'::jsonb,
    row_identifiers text[] not null default '{}'::text[],
    raw_text text not null,
    heading_metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists document_structured_rows_user_hall_idx
    on public.document_structured_rows (
        user_id,
        normalized_hall_number,
        document_id,
        page_number,
        table_index,
        row_index
    );

create index if not exists document_structured_rows_user_doc_page_idx
    on public.document_structured_rows (user_id, document_id, page_number);

create index if not exists document_structured_rows_identifiers_gin_idx
    on public.document_structured_rows using gin (row_identifiers);

alter table public.document_structured_rows enable row level security;

drop policy if exists document_structured_rows_owner_all on public.document_structured_rows;
create policy document_structured_rows_owner_all
    on public.document_structured_rows
    for all
    to authenticated
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

grant select, insert, update, delete on table public.document_structured_rows to authenticated;

alter table public.document_identifiers
    add column if not exists section_heading text,
    add column if not exists hall_number text,
    add column if not exists normalized_hall_number text,
    add column if not exists structured_row_id uuid references public.document_structured_rows (id) on delete set null;

create index if not exists document_identifiers_user_hall_idx
    on public.document_identifiers (user_id, normalized_hall_number);

drop function if exists public.search_document_identifiers(text[], text, uuid[], integer);
create or replace function public.search_document_identifiers(
    p_normalized_values text[],
    p_identifier_type text default null,
    p_document_ids uuid[] default null,
    p_match_count integer default 25
)
returns table (
    id uuid,
    document_id uuid,
    document_title text,
    chunk_id uuid,
    identifier_type text,
    identifier_value text,
    normalized_value text,
    page_number integer,
    context_text text,
    chunk_content text,
    section_heading text,
    hall_number text,
    normalized_hall_number text,
    structured_row_id uuid,
    similarity double precision
)
language plpgsql
stable
security invoker
set search_path = ''
as $$
declare
    v_user_id uuid := auth.uid();
    v_limit integer := greatest(1, least(coalesce(p_match_count, 25), 100));
begin
    if v_user_id is null then
        raise exception 'Authentication required.' using errcode = '42501';
    end if;

    if p_normalized_values is null or coalesce(array_length(p_normalized_values, 1), 0) = 0 then
        return;
    end if;

    return query
    select
        di.id,
        di.document_id,
        d.filename as document_title,
        di.chunk_id,
        di.identifier_type,
        di.identifier_value,
        di.normalized_value,
        di.page_number,
        di.context_text,
        dc.content as chunk_content,
        di.section_heading,
        di.hall_number,
        di.normalized_hall_number,
        di.structured_row_id,
        1.0::double precision as similarity
    from public.document_identifiers di
    inner join public.documents d on d.id = di.document_id
    left join public.document_chunks dc on dc.id = di.chunk_id
    where di.user_id = v_user_id
      and d.user_id = v_user_id
      and d.status = 'completed'
      and (p_document_ids is null or di.document_id = any (p_document_ids))
      and (p_identifier_type is null or di.identifier_type = p_identifier_type)
      and di.normalized_value = any (p_normalized_values)
    order by di.page_number asc nulls last, di.created_at asc
    limit v_limit;
end;
$$;

revoke all on function public.search_document_identifiers(text[], text, uuid[], integer) from public, anon;
grant execute on function public.search_document_identifiers(text[], text, uuid[], integer) to authenticated;

drop function if exists public.search_hall_structured_rows(text, uuid[]);
create or replace function public.search_hall_structured_rows(
    p_normalized_hall_number text,
    p_document_ids uuid[] default null
)
returns table (
    id uuid,
    document_id uuid,
    document_title text,
    chunk_id uuid,
    page_number integer,
    section_heading text,
    hall_number text,
    normalized_hall_number text,
    stated_total integer,
    table_index integer,
    row_index integer,
    row_data jsonb,
    column_positions jsonb,
    row_identifiers text[],
    raw_text text,
    heading_metadata jsonb
)
language plpgsql
stable
security invoker
set search_path = ''
as $$
declare
    v_user_id uuid := auth.uid();
    v_hall text := upper(regexp_replace(coalesce(p_normalized_hall_number, ''), '[^A-Za-z0-9]+', '', 'g'));
begin
    if v_user_id is null then
        raise exception 'Authentication required.' using errcode = '42501';
    end if;

    if v_hall = '' then
        return;
    end if;

    return query
    select
        sr.id,
        sr.document_id,
        d.filename as document_title,
        sr.chunk_id,
        sr.page_number,
        sr.section_heading,
        sr.hall_number,
        sr.normalized_hall_number,
        sr.stated_total,
        sr.table_index,
        sr.row_index,
        sr.row_data,
        sr.column_positions,
        sr.row_identifiers,
        sr.raw_text,
        sr.heading_metadata
    from public.document_structured_rows sr
    inner join public.documents d on d.id = sr.document_id
    where sr.user_id = v_user_id
      and d.user_id = v_user_id
      and d.status = 'completed'
      and sr.normalized_hall_number = v_hall
      and (p_document_ids is null or sr.document_id = any (p_document_ids))
    order by sr.document_id asc, sr.page_number asc, sr.table_index asc, sr.row_index asc;
end;
$$;

revoke all on function public.search_hall_structured_rows(text, uuid[]) from public, anon;
grant execute on function public.search_hall_structured_rows(text, uuid[]) to authenticated;

commit;
