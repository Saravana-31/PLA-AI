begin;

alter table public.document_chunks
    add column if not exists content_tsv tsvector
    generated always as (pg_catalog.to_tsvector('simple'::regconfig, content)) stored;

create index if not exists document_chunks_content_tsv_idx
    on public.document_chunks using gin (content_tsv);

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
    v_tsquery pg_catalog.tsquery;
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

    v_tsquery := pg_catalog.plainto_tsquery('simple'::regconfig, p_query);
    if v_tsquery is null or v_tsquery = ''::pg_catalog.tsquery then
        return;
    end if;
    v_tsquery := pg_catalog.to_tsquery(
        'simple'::regconfig,
        pg_catalog.replace(v_tsquery::text, ' & ', ' | ')
    );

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
                pg_catalog.ts_rank_cd(chunk.content_tsv, v_tsquery)::double precision
            )
        ),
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
      and chunk.content_tsv @@ v_tsquery
      and (p_document_ids is null or document.id = any (p_document_ids))
      and (p_mime_type is null or document.mime_type = p_mime_type)
      and (p_created_after is null or document.created_at >= p_created_after)
      and (p_created_before is null or document.created_at <= p_created_before)
    order by pg_catalog.ts_rank_cd(chunk.content_tsv, v_tsquery) desc, chunk.id
    limit p_match_count;
end;
$$;

comment on function public.search_document_chunks_keyword(
    text,
    integer,
    uuid[],
    text,
    timestamp with time zone,
    timestamp with time zone
) is
    'Keyword-ranks chunks from completed documents owned by auth.uid(). A keyword hit is not sufficient evidence by itself.';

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

create or replace function public.search_document_chunks_filtered(
    p_query_embedding extensions.vector(384),
    p_match_count integer,
    p_similarity_threshold double precision,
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

    return query
    select
        chunk.id,
        chunk.document_id,
        document.filename,
        chunk.content,
        (1 - (chunk.embedding operator(extensions.<=>) p_query_embedding))::double precision,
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
      and 1 - (chunk.embedding operator(extensions.<=>) p_query_embedding) >= p_similarity_threshold
      and (p_document_ids is null or document.id = any (p_document_ids))
      and (p_mime_type is null or document.mime_type = p_mime_type)
      and (p_created_after is null or document.created_at >= p_created_after)
      and (p_created_before is null or document.created_at <= p_created_before)
    order by chunk.embedding operator(extensions.<=>) p_query_embedding, chunk.id
    limit p_match_count;
end;
$$;

comment on function public.search_document_chunks_filtered(
    extensions.vector,
    integer,
    double precision,
    uuid[],
    text,
    timestamp with time zone,
    timestamp with time zone
) is
    'Cosine-ranks completed chunks owned by auth.uid(), with optional metadata filters. The original search_document_chunks function is unchanged.';

revoke all on function public.search_document_chunks_filtered(
    extensions.vector,
    integer,
    double precision,
    uuid[],
    text,
    timestamp with time zone,
    timestamp with time zone
) from public, anon, service_role;
grant execute on function public.search_document_chunks_filtered(
    extensions.vector,
    integer,
    double precision,
    uuid[],
    text,
    timestamp with time zone,
    timestamp with time zone
) to authenticated;

comment on column public.document_chunks.content_tsv is
    'Stored simple-config tsvector of PostgreSQL-parsed chunk tokens. simple avoids stemming; validate Tamil tokenization on the target PostgreSQL version.';

do $verify_hybrid_retrieval$
declare
    v_search_is_definer boolean;
    v_keyword_is_definer boolean;
    v_filtered_is_definer boolean;
    v_keyword_config text[];
    v_filtered_config text[];
begin
    if pg_catalog.to_regprocedure(
        'public.search_document_chunks(extensions.vector,integer,double precision)'
    ) is null then
        raise exception 'search_document_chunks signature is missing';
    end if;
    select procedure.prosecdef
    into v_search_is_definer
    from pg_catalog.pg_proc as procedure
    where procedure.oid = 'public.search_document_chunks(extensions.vector,integer,double precision)'::regprocedure;
    if v_search_is_definer is distinct from false then
        raise exception 'search_document_chunks must remain SECURITY INVOKER';
    end if;

    if not exists (
        select 1
        from pg_catalog.pg_attribute as attribute
        where attribute.attrelid = 'public.document_chunks'::regclass
          and attribute.attname = 'content_tsv'
          and attribute.attgenerated = 's'
          and not attribute.attisdropped
    ) then
        raise exception 'content_tsv must be a stored generated column';
    end if;
    if not exists (
        select 1
        from pg_catalog.pg_class as index_rel
        join pg_catalog.pg_namespace as namespace
          on namespace.oid = index_rel.relnamespace
        join pg_catalog.pg_am as access_method
          on access_method.oid = index_rel.relam
        where namespace.nspname = 'public'
          and index_rel.relname = 'document_chunks_content_tsv_idx'
          and index_rel.relkind = 'i'
          and access_method.amname = 'gin'
    ) then
        raise exception 'content_tsv GIN index is missing';
    end if;
    if pg_catalog.to_tsvector(
        'simple'::regconfig,
        'தமிழ் multilingual PLA-AI 384'
    ) = ''::pg_catalog.tsvector
       or not pg_catalog.to_tsvector(
           'simple'::regconfig,
           'தமிழ் multilingual PLA-AI 384'
       ) @@ pg_catalog.plainto_tsquery(
           'simple'::regconfig,
           'தமிழ் multilingual PLA-AI 384'
       ) then
        raise exception 'simple text search did not preserve the Unicode smoke-test tokens';
    end if;

    select procedure.prosecdef, procedure.proconfig
    into v_keyword_is_definer, v_keyword_config
    from pg_catalog.pg_proc as procedure
    where procedure.oid = 'public.search_document_chunks_keyword(text,integer,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure;
    IF v_keyword_is_definer IS DISTINCT FROM FALSE
   OR NOT ('search_path=""' = ANY(
       COALESCE(v_keyword_config, ARRAY[]::TEXT[])
   )) THEN
    RAISE EXCEPTION
        'search_document_chunks_keyword must be SECURITY INVOKER with an empty search_path';
END IF;

    select procedure.prosecdef, procedure.proconfig
    into v_filtered_is_definer, v_filtered_config
    from pg_catalog.pg_proc as procedure
    where procedure.oid = 'public.search_document_chunks_filtered(extensions.vector,integer,double precision,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure;
    IF v_filtered_is_definer IS DISTINCT FROM FALSE
   OR NOT ('search_path=""' = ANY(
       COALESCE(v_filtered_config, ARRAY[]::TEXT[])
   )) THEN
    RAISE EXCEPTION
        'search_document_chunks_filtered must be SECURITY INVOKER with an empty search_path';
END IF;

    if pg_catalog.has_function_privilege(
        'anon',
        'public.search_document_chunks_keyword(text,integer,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure,
        'EXECUTE'
    ) or pg_catalog.has_function_privilege(
        'anon',
        'public.search_document_chunks_filtered(extensions.vector,integer,double precision,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure,
        'EXECUTE'
    ) then
        raise exception 'anon can execute a hybrid retrieval function';
    end if;
    if not pg_catalog.has_function_privilege(
        'authenticated',
        'public.search_document_chunks_keyword(text,integer,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure,
        'EXECUTE'
    ) or not pg_catalog.has_function_privilege(
        'authenticated',
        'public.search_document_chunks_filtered(extensions.vector,integer,double precision,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure,
        'EXECUTE'
    ) then
        raise exception 'authenticated cannot execute a hybrid retrieval function';
    end if;
    if pg_catalog.has_function_privilege(
        'service_role',
        'public.search_document_chunks_keyword(text,integer,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure,
        'EXECUTE'
    ) or pg_catalog.has_function_privilege(
        'service_role',
        'public.search_document_chunks_filtered(extensions.vector,integer,double precision,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure,
        'EXECUTE'
    ) then
        raise exception 'service_role must not execute hybrid retrieval functions';
    end if;
    if exists (
        select 1
        from pg_catalog.pg_proc as procedure
        cross join lateral pg_catalog.aclexplode(
            coalesce(procedure.proacl, pg_catalog.acldefault('f', procedure.proowner))
        ) as privilege
        where procedure.oid in (
            'public.search_document_chunks_keyword(text,integer,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure,
            'public.search_document_chunks_filtered(extensions.vector,integer,double precision,uuid[],text,timestamp with time zone,timestamp with time zone)'::regprocedure
        )
          and privilege.grantee = 0
          and privilege.privilege_type = 'EXECUTE'
    ) then
        raise exception 'PUBLIC can execute a hybrid retrieval function';
    end if;
    if not coalesce((
        select relation.relrowsecurity
        from pg_catalog.pg_class as relation
        where relation.oid = 'public.document_chunks'::regclass
    ), false) or not coalesce((
        select relation.relrowsecurity
        from pg_catalog.pg_class as relation
        where relation.oid = 'public.documents'::regclass
    ), false) then
        raise exception 'RLS must remain enabled for documents and chunks';
    end if;
end;
$verify_hybrid_retrieval$;

commit;

select
    procedure.proname,
    pg_catalog.pg_get_function_identity_arguments(procedure.oid) as identity_arguments,
    procedure.prosecdef as is_security_definer,
    pg_catalog.has_function_privilege('authenticated', procedure.oid, 'EXECUTE')
        as authenticated_can_execute,
    pg_catalog.has_function_privilege('anon', procedure.oid, 'EXECUTE') as anon_can_execute,
    pg_catalog.has_function_privilege('service_role', procedure.oid, 'EXECUTE')
        as service_role_can_execute,
    procedure.proconfig as function_settings
from pg_catalog.pg_proc as procedure
join pg_catalog.pg_namespace as namespace
  on namespace.oid = procedure.pronamespace
where namespace.nspname = 'public'
  and procedure.proname in (
      'search_document_chunks',
      'search_document_chunks_keyword',
      'search_document_chunks_filtered'
  )
order by procedure.proname;
