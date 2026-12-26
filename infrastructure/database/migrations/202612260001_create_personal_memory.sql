-- Task 08: Personal Memory and Structured Knowledge Intelligence
-- Canonical relationship representation:
--   knowledge_facts stores all extracted and user-managed claims (both entity-to-value
--   and entity-to-entity). entity_relationships stores active/confirmed entity-to-entity
--   graph links referencing their backing fact_id (on delete cascade) to avoid duplicate
--   divergent relationship state.

begin;

create table if not exists public.knowledge_entities (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    canonical_name text not null
        check (pg_catalog.char_length(pg_catalog.btrim(canonical_name)) between 1 and 240),
    normalized_name text not null
        check (pg_catalog.char_length(pg_catalog.btrim(normalized_name)) between 1 and 240),
    entity_type text not null
        check (pg_catalog.char_length(pg_catalog.btrim(entity_type)) between 1 and 64),
    description text,
    aliases jsonb not null default '[]'::jsonb,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.knowledge_facts (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    subject_entity_id uuid not null references public.knowledge_entities (id) on delete cascade,
    predicate text not null
        check (pg_catalog.char_length(pg_catalog.btrim(predicate)) between 1 and 120),
    normalized_predicate text not null
        check (pg_catalog.char_length(pg_catalog.btrim(normalized_predicate)) between 1 and 120),
    object_value text not null
        check (pg_catalog.char_length(pg_catalog.btrim(object_value)) between 1 and 1000),
    normalized_object_value text not null
        check (pg_catalog.char_length(pg_catalog.btrim(normalized_object_value)) between 1 and 1000),
    object_entity_id uuid references public.knowledge_entities (id) on delete set null,
    fact_category text not null default 'general'
        check (pg_catalog.char_length(pg_catalog.btrim(fact_category)) between 1 and 80),
    confidence double precision not null default 0.5
        check (confidence >= 0.0 and confidence <= 1.0),
    source_type text not null
        check (source_type in ('document', 'conversation', 'manual')),
    verification_status text not null default 'pending_review'
        check (
            verification_status in (
                'pending_review',
                'confirmed',
                'rejected',
                'archived',
                'conflicted'
            )
        ),
    conflict_group_id uuid,
    valid_from timestamptz,
    valid_until timestamptz,
    source_date timestamptz,
    extracted_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.entity_relationships (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    source_entity_id uuid not null references public.knowledge_entities (id) on delete cascade,
    target_entity_id uuid not null references public.knowledge_entities (id) on delete cascade,
    relationship_type text not null
        check (pg_catalog.char_length(pg_catalog.btrim(relationship_type)) between 1 and 120),
    fact_id uuid references public.knowledge_facts (id) on delete cascade,
    confidence double precision not null default 0.5
        check (confidence >= 0.0 and confidence <= 1.0),
    source_reference text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.memory_sources (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    fact_id uuid not null references public.knowledge_facts (id) on delete cascade,
    source_type text not null
        check (source_type in ('document', 'conversation', 'manual')),
    document_id uuid references public.documents (id) on delete set null,
    chunk_id uuid references public.document_chunks (id) on delete set null,
    conversation_id uuid references public.conversations (id) on delete set null,
    message_id uuid references public.messages (id) on delete set null,
    page_number integer,
    source_excerpt text not null
        check (pg_catalog.char_length(pg_catalog.btrim(source_excerpt)) between 1 and 2000),
    source_reference text not null
        check (pg_catalog.char_length(pg_catalog.btrim(source_reference)) between 1 and 500),
    source_date timestamptz,
    created_at timestamptz not null default now()
);

create table if not exists public.memory_extraction_jobs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    source_type text not null
        check (source_type in ('document', 'conversation')),
    source_id uuid not null,
    content_hash text,
    status text not null default 'pending'
        check (status in ('pending', 'processing', 'completed', 'failed')),
    error_message text,
    facts_extracted integer not null default 0 check (facts_extracted >= 0),
    entities_extracted integer not null default 0 check (entities_extracted >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    completed_at timestamptz
);

-- Indexes for bounded, user-scoped queries
create index if not exists knowledge_entities_user_type_norm_idx
    on public.knowledge_entities (user_id, entity_type, normalized_name);
create index if not exists knowledge_entities_user_updated_idx
    on public.knowledge_entities (user_id, updated_at desc);

create index if not exists knowledge_facts_user_status_updated_idx
    on public.knowledge_facts (user_id, verification_status, updated_at desc);
create index if not exists knowledge_facts_user_subject_pred_idx
    on public.knowledge_facts (user_id, subject_entity_id, normalized_predicate);
create index if not exists knowledge_facts_user_category_idx
    on public.knowledge_facts (user_id, fact_category);
create index if not exists knowledge_facts_conflict_group_idx
    on public.knowledge_facts (user_id, conflict_group_id)
    where conflict_group_id is not null;

create index if not exists entity_relationships_user_source_idx
    on public.entity_relationships (user_id, source_entity_id);
create index if not exists entity_relationships_user_target_idx
    on public.entity_relationships (user_id, target_entity_id);
create index if not exists entity_relationships_fact_idx
    on public.entity_relationships (fact_id)
    where fact_id is not null;

create index if not exists memory_sources_user_fact_idx
    on public.memory_sources (user_id, fact_id);
create index if not exists memory_sources_user_document_idx
    on public.memory_sources (user_id, document_id)
    where document_id is not null;
create index if not exists memory_sources_user_conversation_idx
    on public.memory_sources (user_id, conversation_id)
    where conversation_id is not null;

create index if not exists memory_extraction_jobs_user_source_idx
    on public.memory_extraction_jobs (user_id, source_type, source_id, created_at desc);
create index if not exists memory_extraction_jobs_user_status_idx
    on public.memory_extraction_jobs (user_id, status, updated_at desc);

-- Updated-at trigger helper
create or replace function public.set_memory_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at := pg_catalog.now();
    return new;
end;
$$;

revoke all on function public.set_memory_updated_at() from public, anon, authenticated;

drop trigger if exists knowledge_entities_set_updated_at on public.knowledge_entities;
create trigger knowledge_entities_set_updated_at
before update on public.knowledge_entities
for each row
execute function public.set_memory_updated_at();

drop trigger if exists knowledge_facts_set_updated_at on public.knowledge_facts;
create trigger knowledge_facts_set_updated_at
before update on public.knowledge_facts
for each row
execute function public.set_memory_updated_at();

drop trigger if exists entity_relationships_set_updated_at on public.entity_relationships;
create trigger entity_relationships_set_updated_at
before update on public.entity_relationships
for each row
execute function public.set_memory_updated_at();

drop trigger if exists memory_extraction_jobs_set_updated_at on public.memory_extraction_jobs;
create trigger memory_extraction_jobs_set_updated_at
before update on public.memory_extraction_jobs
for each row
execute function public.set_memory_updated_at();

-- Row Level Security
alter table public.knowledge_entities enable row level security;
alter table public.knowledge_facts enable row level security;
alter table public.entity_relationships enable row level security;
alter table public.memory_sources enable row level security;
alter table public.memory_extraction_jobs enable row level security;

revoke all on table
    public.knowledge_entities,
    public.knowledge_facts,
    public.entity_relationships,
    public.memory_sources,
    public.memory_extraction_jobs
from public, anon, authenticated;

grant select, insert, update, delete on table
    public.knowledge_entities,
    public.knowledge_facts,
    public.entity_relationships,
    public.memory_sources,
    public.memory_extraction_jobs
to authenticated;

drop policy if exists "Users can manage their own knowledge entities" on public.knowledge_entities;
create policy "Users can manage their own knowledge entities"
on public.knowledge_entities
for all
to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "Users can manage their own knowledge facts" on public.knowledge_facts;
create policy "Users can manage their own knowledge facts"
on public.knowledge_facts
for all
to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.knowledge_entities as subj
        where subj.id = knowledge_facts.subject_entity_id
          and subj.user_id = (select auth.uid())
    )
    and (
        knowledge_facts.object_entity_id is null
        or exists (
            select 1
            from public.knowledge_entities as obj
            where obj.id = knowledge_facts.object_entity_id
              and obj.user_id = (select auth.uid())
        )
    )
);

drop policy if exists "Users can manage their own entity relationships" on public.entity_relationships;
create policy "Users can manage their own entity relationships"
on public.entity_relationships
for all
to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.knowledge_entities as src
        where src.id = entity_relationships.source_entity_id
          and src.user_id = (select auth.uid())
    )
    and exists (
        select 1
        from public.knowledge_entities as tgt
        where tgt.id = entity_relationships.target_entity_id
          and tgt.user_id = (select auth.uid())
    )
);

drop policy if exists "Users can manage their own memory sources" on public.memory_sources;
create policy "Users can manage their own memory sources"
on public.memory_sources
for all
to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.knowledge_facts as fact
        where fact.id = memory_sources.fact_id
          and fact.user_id = (select auth.uid())
    )
    and (
        memory_sources.document_id is null
        or exists (
            select 1
            from public.documents as doc
            where doc.id = memory_sources.document_id
              and doc.user_id = (select auth.uid())
        )
    )
    and (
        memory_sources.conversation_id is null
        or exists (
            select 1
            from public.conversations as conv
            where conv.id = memory_sources.conversation_id
              and conv.user_id = (select auth.uid())
        )
    )
);

drop policy if exists "Users can manage their own memory extraction jobs" on public.memory_extraction_jobs;
create policy "Users can manage their own memory extraction jobs"
on public.memory_extraction_jobs
for all
to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

commit;
