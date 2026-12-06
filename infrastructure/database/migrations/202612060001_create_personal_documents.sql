create schema if not exists extensions;
create extension if not exists vector with schema extensions;

create table if not exists public.documents (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    filename text not null,
    storage_path text not null unique,
    mime_type text not null check (mime_type in ('application/pdf', 'text/plain')),
    file_size bigint not null check (file_size > 0),
    file_hash text not null check (file_hash ~ '^[0-9a-f]{64}$'),
    status text not null default 'uploaded'
        check (status in ('uploaded', 'processing', 'completed', 'failed')),
    total_pages integer check (total_pages is null or total_pages > 0),
    total_chunks integer not null default 0 check (total_chunks >= 0),
    error_message text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint documents_user_file_hash_unique unique (user_id, file_hash),
    constraint documents_storage_path_owner check (storage_path like user_id::text || '/%')
);

create table if not exists public.document_chunks (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references public.documents (id) on delete cascade,
    user_id uuid not null references auth.users (id) on delete cascade,
    chunk_index integer not null check (chunk_index >= 0),
    content text not null check (pg_catalog.char_length(content) > 0),
    embedding extensions.vector(384) not null,
    page_number integer check (page_number is null or page_number > 0),
    token_count integer not null check (token_count > 0),
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    constraint document_chunks_index_unique unique (document_id, chunk_index)
);

create table if not exists public.ingestion_jobs (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references public.documents (id) on delete cascade,
    user_id uuid not null references auth.users (id) on delete cascade,
    status text not null default 'uploaded'
        check (status in ('uploaded', 'processing', 'completed', 'failed')),
    error_message text,
    started_at timestamptz,
    completed_at timestamptz,
    created_at timestamptz not null default now()
);

create index if not exists documents_user_id_idx on public.documents (user_id);
create index if not exists documents_status_idx on public.documents (status);
create index if not exists documents_file_hash_idx on public.documents (user_id, file_hash);
create index if not exists document_chunks_user_id_idx on public.document_chunks (user_id);
create index if not exists document_chunks_document_id_idx on public.document_chunks (document_id);
create index if not exists document_chunks_embedding_hnsw_idx
    on public.document_chunks using hnsw (embedding extensions.vector_cosine_ops);
create index if not exists ingestion_jobs_user_id_idx on public.ingestion_jobs (user_id);
create index if not exists ingestion_jobs_document_id_idx on public.ingestion_jobs (document_id);
create index if not exists ingestion_jobs_status_idx on public.ingestion_jobs (status);

create or replace function public.set_document_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at := pg_catalog.now();
    return new;
end;
$$;

revoke all on function public.set_document_updated_at() from public, anon, authenticated;

drop trigger if exists documents_set_updated_at on public.documents;
create trigger documents_set_updated_at
before update on public.documents
for each row
execute function public.set_document_updated_at();

alter table public.documents enable row level security;
alter table public.document_chunks enable row level security;
alter table public.ingestion_jobs enable row level security;

revoke all on table public.documents, public.document_chunks, public.ingestion_jobs
    from public, anon, authenticated;
grant select, insert, update, delete on public.documents to authenticated;
grant select, insert, delete on public.document_chunks to authenticated;
grant select, insert, update, delete on public.ingestion_jobs to authenticated;

drop policy if exists "Users can manage their own documents" on public.documents;
create policy "Users can manage their own documents"
on public.documents
for all
to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "Users can manage their own chunks" on public.document_chunks;
create policy "Users can manage their own chunks"
on public.document_chunks
for all
to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.documents
        where documents.id = document_chunks.document_id
          and documents.user_id = (select auth.uid())
    )
)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.documents
        where documents.id = document_chunks.document_id
          and documents.user_id = (select auth.uid())
    )
);

drop policy if exists "Users can manage their own ingestion jobs" on public.ingestion_jobs;
create policy "Users can manage their own ingestion jobs"
on public.ingestion_jobs
for all
to authenticated
using (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.documents
        where documents.id = ingestion_jobs.document_id
          and documents.user_id = (select auth.uid())
    )
)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.documents
        where documents.id = ingestion_jobs.document_id
          and documents.user_id = (select auth.uid())
    )
);

insert into storage.buckets (
    id,
    name,
    public,
    file_size_limit,
    allowed_mime_types
)
values (
    'personal-documents',
    'personal-documents',
    false,
    15728640,
    array['application/pdf', 'text/plain']
)
on conflict (id) do update
set public = false,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "Users can upload their own documents" on storage.objects;
create policy "Users can upload their own documents"
on storage.objects
for insert
to authenticated
with check (
    bucket_id = 'personal-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "Users can read their own documents" on storage.objects;
create policy "Users can read their own documents"
on storage.objects
for select
to authenticated
using (
    bucket_id = 'personal-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "Users can delete their own documents" on storage.objects;
create policy "Users can delete their own documents"
on storage.objects
for delete
to authenticated
using (
    bucket_id = 'personal-documents'
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

comment on table public.documents is
    'Private user-owned PDF and TXT documents with ingestion status and storage metadata.';
comment on table public.document_chunks is
    'Extracted document chunks and normalized multilingual-e5-small vectors (384 dimensions).';
comment on column public.document_chunks.page_number is
    'Primary citation page; metadata.page_numbers lists all source pages spanned by the chunk.';
comment on table public.ingestion_jobs is
    'In-process document ingestion status; jobs are not durable across backend restarts.';
