begin;

create schema if not exists extensions;
create extension if not exists pg_trgm with schema extensions;

alter table public.documents
    add column if not exists detected_languages text[] not null default '{}'::text[],
    add column if not exists tags text[] not null default '{}'::text[],
    add column if not exists extraction_warnings text[] not null default '{}'::text[];

create index if not exists documents_user_status_mime_created_idx
    on public.documents (user_id, status, mime_type, created_at desc);
create index if not exists documents_filename_trgm_idx
    on public.documents using gin (filename extensions.gin_trgm_ops);
create index if not exists documents_detected_languages_idx
    on public.documents using gin (detected_languages);
create index if not exists documents_tags_idx
    on public.documents using gin (tags);

alter table public.document_chunks
    add column if not exists content_tsv tsvector
    generated always as (pg_catalog.to_tsvector('simple'::regconfig, content)) stored;

create index if not exists document_chunks_content_tsv_idx
    on public.document_chunks using gin (content_tsv);
create index if not exists document_chunks_content_trgm_idx
    on public.document_chunks using gin (content extensions.gin_trgm_ops);

create table if not exists public.document_identifiers (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    document_id uuid not null references public.documents (id) on delete cascade,
    chunk_id uuid references public.document_chunks (id) on delete cascade,
    identifier_type text not null
        check (pg_catalog.char_length(pg_catalog.btrim(identifier_type)) between 1 and 64),
    identifier_value text not null
        check (pg_catalog.char_length(pg_catalog.btrim(identifier_value)) between 1 and 128),
    normalized_value text not null
        check (pg_catalog.char_length(pg_catalog.btrim(normalized_value)) between 1 and 128),
    associated_label text,
    associated_value text,
    page_number integer check (page_number is null or page_number > 0),
    context_text text not null
        check (pg_catalog.char_length(pg_catalog.btrim(context_text)) > 0),
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create unique index if not exists document_identifiers_dedup_idx
    on public.document_identifiers (
        document_id,
        coalesce(chunk_id, '00000000-0000-0000-0000-000000000000'::uuid),
        identifier_type,
        normalized_value,
        coalesce(page_number, 0)
    );
create index if not exists document_identifiers_user_norm_idx
    on public.document_identifiers (user_id, normalized_value);
create index if not exists document_identifiers_user_raw_idx
    on public.document_identifiers (user_id, identifier_value);
create index if not exists document_identifiers_document_id_idx
    on public.document_identifiers (document_id);
create index if not exists document_identifiers_chunk_id_idx
    on public.document_identifiers (chunk_id);

alter table public.document_identifiers enable row level security;

revoke all on table public.document_identifiers from public, anon, authenticated;
grant select, insert, delete on table public.document_identifiers to authenticated;

drop policy if exists "Users can manage their own document identifiers" on public.document_identifiers;
create policy "Users can manage their own document identifiers"
on public.document_identifiers
for all
to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.documents
        where documents.id = document_identifiers.document_id
          and documents.user_id = (select auth.uid())
    )
)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.documents
        where documents.id = document_identifiers.document_id
          and documents.user_id = (select auth.uid())
    )
);

create or replace function public.search_document_chunks_keyword(
    p_query text,
    p_match_count integer,
    p_document_ids uuid[] default null,
    p_mime_type text default null,
    p_created_after timestamp with time zone default null,
    p_created_before timestamp with time zone default null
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
declare
    v_clean_query text;
    v_escaped_like text;
    v_and_tsquery pg_catalog.tsquery;
    v_phrase_tsquery pg_catalog.tsquery;
    v_or_tsquery pg_catalog.tsquery;
begin
    if p_query is null or pg_catalog.char_length(pg_catalog.btrim(p_query)) not between 1 and 8000 then
        raise exception 'Invalid keyword query.' using errcode = '22023';
    end if;
    if p_match_count is null or p_match_count < 1 or p_match_count > 20 then
        raise exception 'Invalid match count.' using errcode = '22023';
    end if;
    if p_document_ids is not null and (
        pg_catalog.cardinality(p_document_ids) > 20
        or pg_catalog.array_position(p_document_ids, null) is not null
    ) then
        raise exception 'Invalid document filter.' using errcode = '22023';
    end if;
    if p_mime_type is not null and p_mime_type not in ('application/pdf', 'text/plain') then
        raise exception 'Invalid document type filter.' using errcode = '22023';
    end if;
    if p_created_after is not null
       and p_created_before is not null
       and p_created_after > p_created_before then
        raise exception 'Invalid document date filter.' using errcode = '22023';
    end if;
    if (select auth.uid()) is null then
        return;
    end if;

    v_clean_query := pg_catalog.btrim(p_query);
    v_escaped_like := pg_catalog.replace(
        pg_catalog.replace(
            pg_catalog.replace(v_clean_query, '\', '\\'),
            '%', '\%'
        ),
        '_', '\_'
    );
    v_and_tsquery := pg_catalog.plainto_tsquery('simple'::regconfig, v_clean_query);
    v_phrase_tsquery := pg_catalog.phraseto_tsquery('simple'::regconfig, v_clean_query);

    if v_and_tsquery is not null and v_and_tsquery <> ''::pg_catalog.tsquery then
        v_or_tsquery := pg_catalog.to_tsquery(
            'simple'::regconfig,
            pg_catalog.replace(v_and_tsquery::text, ' & ', ' | ')
        );
    end if;

    return query
    select
        chunk.id,
        chunk.document_id,
        document.filename,
        chunk.content,
        pg_catalog.least(
            1.0,
            pg_catalog.greatest(
                0.0,
                (
                    case
                        when pg_catalog.strpos(pg_catalog.lower(chunk.content), pg_catalog.lower(v_clean_query)) > 0 then 0.55
                        else 0.0
                    end
                    + case
                        when v_phrase_tsquery is not null
                             and v_phrase_tsquery <> ''::pg_catalog.tsquery
                             and chunk.content_tsv @@ v_phrase_tsquery then 0.25
                        else 0.0
                    end
                    + case
                        when v_and_tsquery is not null
                             and v_and_tsquery <> ''::pg_catalog.tsquery
                             and chunk.content_tsv @@ v_and_tsquery then 0.15
                        else 0.0
                    end
                    + case
                        when v_or_tsquery is not null
                             and v_or_tsquery <> ''::pg_catalog.tsquery
                             and chunk.content_tsv @@ v_or_tsquery
                            then pg_catalog.least(0.25, pg_catalog.ts_rank_cd(chunk.content_tsv, v_or_tsquery)::double precision)
                        else 0.0
                    end
                )::double precision
            )
        ) as score,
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
      and (
          (v_or_tsquery is not null and v_or_tsquery <> ''::pg_catalog.tsquery and chunk.content_tsv @@ v_or_tsquery)
          or chunk.content ilike ('%' || v_escaped_like || '%') escape '\'
      )
      and (p_document_ids is null or document.id = any (p_document_ids))
      and (p_mime_type is null or document.mime_type = p_mime_type)
      and (p_created_after is null or document.created_at >= p_created_after)
      and (p_created_before is null or document.created_at <= p_created_before)
    order by score desc, chunk.id
    limit p_match_count;
end;
$$;

revoke all on function public.search_document_chunks_keyword(
    text,
    integer,
    uuid[],
    text,
    timestamp with time zone,
    timestamp with time zone
) from public, anon, service_role;
grant execute on function public.search_document_chunks_keyword(
    text,
    integer,
    uuid[],
    text,
    timestamp with time zone,
    timestamp with time zone
) to authenticated;

create or replace function public.search_document_identifiers(
    p_normalized_values text[],
    p_raw_values text[] default null,
    p_match_count integer default 20,
    p_document_ids uuid[] default null
)
returns table (
    identifier_id uuid,
    document_id uuid,
    document_title text,
    chunk_id uuid,
    identifier_type text,
    identifier_value text,
    normalized_value text,
    associated_label text,
    associated_value text,
    page_number integer,
    context_text text,
    metadata jsonb
)
language plpgsql
stable
security invoker
set search_path = ''
as $$
begin
    if p_normalized_values is null
       or pg_catalog.cardinality(p_normalized_values) < 1
       or pg_catalog.cardinality(p_normalized_values) > 20
       or pg_catalog.array_position(p_normalized_values, null) is not null then
        raise exception 'Invalid identifier query.' using errcode = '22023';
    end if;
    if p_match_count is null or p_match_count < 1 or p_match_count > 50 then
        raise exception 'Invalid match count.' using errcode = '22023';
    end if;
    if p_document_ids is not null and (
        pg_catalog.cardinality(p_document_ids) > 20
        or pg_catalog.array_position(p_document_ids, null) is not null
    ) then
        raise exception 'Invalid document filter.' using errcode = '22023';
    end if;
    if (select auth.uid()) is null then
        return;
    end if;

    return query
    select
        ident.id,
        ident.document_id,
        document.filename,
        ident.chunk_id,
        ident.identifier_type,
        ident.identifier_value,
        ident.normalized_value,
        ident.associated_label,
        ident.associated_value,
        ident.page_number,
        ident.context_text,
        ident.metadata
    from public.document_identifiers as ident
    inner join public.documents as document
        on document.id = ident.document_id
       and document.user_id = ident.user_id
    where ident.user_id = (select auth.uid())
      and document.user_id = (select auth.uid())
      and document.status = 'completed'
      and (
          ident.normalized_value = any (p_normalized_values)
          or (p_raw_values is not null and ident.identifier_value = any (p_raw_values))
      )
      and (p_document_ids is null or document.id = any (p_document_ids))
    order by
        case
            when p_raw_values is not null and ident.identifier_value = any (p_raw_values) then 0
            else 1
        end,
        ident.page_number asc nulls last,
        ident.id
    limit p_match_count;
end;
$$;

revoke all on function public.search_document_identifiers(text[], text[], integer, uuid[])
    from public, anon, service_role;
grant execute on function public.search_document_identifiers(text[], text[], integer, uuid[])
    to authenticated;

create or replace function public.get_chunk_context_window(
    p_document_id uuid,
    p_chunk_index integer,
    p_window integer default 1
)
returns table (
    chunk_id uuid,
    document_id uuid,
    document_title text,
    chunk_index integer,
    content text,
    page_number integer,
    metadata jsonb
)
language plpgsql
stable
security invoker
set search_path = ''
as $$
begin
    if p_document_id is null or p_chunk_index is null or p_chunk_index < 0 then
        raise exception 'Invalid chunk context request.' using errcode = '22023';
    end if;
    if p_window is null or p_window < 0 or p_window > 3 then
        raise exception 'Invalid context window.' using errcode = '22023';
    end if;
    if (select auth.uid()) is null then
        return;
    end if;

    return query
    select
        chunk.id,
        chunk.document_id,
        document.filename,
        chunk.chunk_index,
        chunk.content,
        chunk.page_number,
        chunk.metadata
    from public.document_chunks as chunk
    inner join public.documents as document
        on document.id = chunk.document_id
       and document.user_id = chunk.user_id
    where chunk.user_id = (select auth.uid())
      and document.user_id = (select auth.uid())
      and document.id = p_document_id
      and document.status = 'completed'
      and chunk.chunk_index between greatest(0, p_chunk_index - p_window) and (p_chunk_index + p_window)
    order by chunk.chunk_index asc;
end;
$$;

revoke all on function public.get_chunk_context_window(uuid, integer, integer)
    from public, anon, service_role;
grant execute on function public.get_chunk_context_window(uuid, integer, integer)
    to authenticated;

create or replace function public.list_documents_metadata(
    p_mime_type text default null,
    p_filename_query text default null,
    p_language text default null,
    p_tag text default null,
    p_status text default null,
    p_created_after timestamp with time zone default null,
    p_created_before timestamp with time zone default null,
    p_limit integer default 100
)
returns table (
    id uuid,
    filename text,
    mime_type text,
    file_size bigint,
    status text,
    total_pages integer,
    total_chunks integer,
    detected_languages text[],
    tags text[],
    extraction_warnings text[],
    created_at timestamp with time zone,
    updated_at timestamp with time zone
)
language plpgsql
stable
security invoker
set search_path = ''
as $$
declare
    v_clean_filename text;
    v_escaped_filename text;
begin
    if p_limit is null or p_limit < 1 or p_limit > 200 then
        raise exception 'Invalid document limit.' using errcode = '22023';
    end if;
    if p_mime_type is not null and p_mime_type not in ('application/pdf', 'text/plain') then
        raise exception 'Invalid document type filter.' using errcode = '22023';
    end if;
    if p_status is not null and p_status not in ('uploaded', 'processing', 'completed', 'failed') then
        raise exception 'Invalid document status filter.' using errcode = '22023';
    end if;
    if p_created_after is not null
       and p_created_before is not null
       and p_created_after > p_created_before then
        raise exception 'Invalid document date filter.' using errcode = '22023';
    end if;
    if (select auth.uid()) is null then
        return;
    end if;

    v_clean_filename := nullif(pg_catalog.btrim(coalesce(p_filename_query, '')), '');
    if v_clean_filename is not null then
        v_escaped_filename := pg_catalog.replace(
            pg_catalog.replace(
                pg_catalog.replace(v_clean_filename, '\', '\\'),
                '%', '\%'
            ),
            '_', '\_'
        );
    end if;

    return query
    select
        document.id,
        document.filename,
        document.mime_type,
        document.file_size,
        document.status,
        document.total_pages,
        document.total_chunks,
        document.detected_languages,
        document.tags,
        document.extraction_warnings,
        document.created_at,
        document.updated_at
    from public.documents as document
    where document.user_id = (select auth.uid())
      and (p_mime_type is null or document.mime_type = p_mime_type)
      and (p_status is null or document.status = p_status)
      and (v_escaped_filename is null or document.filename ilike ('%' || v_escaped_filename || '%') escape '\')
      and (p_language is null or pg_catalog.lower(pg_catalog.btrim(p_language)) = any (document.detected_languages))
      and (p_tag is null or pg_catalog.lower(pg_catalog.btrim(p_tag)) = any (document.tags))
      and (p_created_after is null or document.created_at >= p_created_after)
      and (p_created_before is null or document.created_at <= p_created_before)
    order by document.created_at desc
    limit p_limit;
end;
$$;

revoke all on function public.list_documents_metadata(
    text, text, text, text, text, timestamp with time zone, timestamp with time zone, integer
) from public, anon, service_role;
grant execute on function public.list_documents_metadata(
    text, text, text, text, text, timestamp with time zone, timestamp with time zone, integer
) to authenticated;

comment on table public.document_identifiers is
    'Exact string identifiers (roll numbers, registration IDs, alphanumeric codes) extracted from completed user documents.';

do $verify_intelligent_retrieval$
declare
    v_fn regprocedure;
    v_is_definer boolean;
    v_config text[];
begin
    if not coalesce((
        select relation.relrowsecurity
        from pg_catalog.pg_class as relation
        where relation.oid = 'public.document_identifiers'::regclass
    ), false) then
        raise exception 'RLS must be enabled on public.document_identifiers';
    end if;

    for v_fn in
        select unnest(array[
            'public.search_document_chunks_keyword(text,integer,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure,
            'public.search_document_identifiers(text[],text[],integer,uuid[])'::regprocedure,
            'public.get_chunk_context_window(uuid,integer,integer)'::regprocedure,
            'public.list_documents_metadata(text,text,text,text,text,timestamp with time zone,timestamp with time zone,integer)'::regprocedure
        ])
    loop
        select procedure.prosecdef, procedure.proconfig
        into v_is_definer, v_config
        from pg_catalog.pg_proc as procedure
        where procedure.oid = v_fn;

        if v_is_definer is distinct from false
           or not ('search_path=""' = any(coalesce(v_config, array[]::text[]))) then
            raise exception 'Retrieval function % must be SECURITY INVOKER with empty search_path', v_fn;
        end if;
        if pg_catalog.has_function_privilege('anon', v_fn, 'EXECUTE')
           or pg_catalog.has_function_privilege('service_role', v_fn, 'EXECUTE') then
            raise exception 'anon or service_role must not execute %', v_fn;
        end if;
        if not pg_catalog.has_function_privilege('authenticated', v_fn, 'EXECUTE') then
            raise exception 'authenticated must execute %', v_fn;
        end if;
    end loop;
end;
$verify_intelligent_retrieval$;

commit;
