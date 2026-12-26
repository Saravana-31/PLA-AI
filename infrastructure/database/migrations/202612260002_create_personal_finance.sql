-- Task 09.2: Personal Finance schema, RLS, identity mapping security, and rollback safeguards
-- Monetary precision: all authoritative amounts use NUMERIC(14, 2) with explicit ISO-4217 currency (default 'INR').
-- Privileged mapping workflow: authenticated users may only SELECT their own row in
-- finance_identity_mappings; INSERT/UPDATE/DELETE are restricted to service_role / admin tooling.

begin;

create table if not exists public.finance_identity_mappings (
    id uuid primary key default gen_random_uuid(),
    firebase_uid text not null unique
        check (pg_catalog.char_length(pg_catalog.btrim(firebase_uid)) between 1 and 128),
    user_id uuid not null references auth.users (id) on delete cascade,
    verified_by text not null
        check (pg_catalog.char_length(pg_catalog.btrim(verified_by)) between 1 and 120),
    verified_at timestamptz not null default now(),
    notes text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.finance_import_jobs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    source_type text not null
        check (source_type in ('csv', 'firebase_migration')),
    status text not null default 'pending'
        check (status in ('pending', 'dry_run', 'completed', 'failed', 'rolled_back')),
    total_rows integer not null default 0 check (total_rows >= 0),
    imported_rows integer not null default 0 check (imported_rows >= 0),
    skipped_duplicates integer not null default 0 check (skipped_duplicates >= 0),
    error_message text,
    reconciliation_summary jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    completed_at timestamptz,
    rolled_back_at timestamptz
);

create table if not exists public.finance_categories (
    id uuid primary key default gen_random_uuid(),
    user_id uuid references auth.users (id) on delete cascade,
    name text not null
        check (pg_catalog.char_length(pg_catalog.btrim(name)) between 1 and 80),
    kind text not null check (kind in ('income', 'expense')),
    is_system boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.finance_transactions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    category_id uuid references public.finance_categories (id) on delete set null,
    category_name text not null
        check (pg_catalog.char_length(pg_catalog.btrim(category_name)) between 1 and 80),
    type text not null check (type in ('income', 'expense')),
    amount numeric(14, 2) not null check (amount > 0),
    currency char(3) not null default 'INR'
        check (currency ~ '^[A-Z]{3}$'),
    description text,
    source text not null default 'manual'
        check (source in ('manual', 'csv', 'assistant', 'firebase_migration')),
    occurred_at timestamptz not null,
    source_document_id text,
    source_item_index integer check (source_item_index is null or source_item_index >= 0),
    source_record_key text,
    import_job_id uuid references public.finance_import_jobs (id) on delete set null,
    modified_after_import boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.finance_budgets (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    name text not null default 'Monthly Budget'
        check (pg_catalog.char_length(pg_catalog.btrim(name)) between 1 and 120),
    total_amount numeric(14, 2) not null check (total_amount > 0),
    currency char(3) not null default 'INR'
        check (currency ~ '^[A-Z]{3}$'),
    period_start date,
    period_end date,
    plan_metadata jsonb not null default '{}'::jsonb,
    is_active boolean not null default true,
    source_record_key text,
    import_job_id uuid references public.finance_import_jobs (id) on delete set null,
    modified_after_import boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.finance_budget_allocations (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    budget_id uuid not null references public.finance_budgets (id) on delete cascade,
    category_name text not null
        check (pg_catalog.char_length(pg_catalog.btrim(category_name)) between 1 and 80),
    percentage numeric(5, 2) not null check (percentage >= 0 and percentage <= 100),
    allocated_amount numeric(14, 2) not null check (allocated_amount >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.finance_goals (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    title text not null
        check (pg_catalog.char_length(pg_catalog.btrim(title)) between 1 and 160),
    target_amount numeric(14, 2) not null default 0 check (target_amount >= 0),
    current_amount numeric(14, 2) not null default 0 check (current_amount >= 0),
    currency char(3) not null default 'INR'
        check (currency ~ '^[A-Z]{3}$'),
    target_date date,
    status text not null default 'active'
        check (status in ('active', 'completed', 'archived')),
    source_record_key text,
    import_job_id uuid references public.finance_import_jobs (id) on delete set null,
    modified_after_import boolean not null default false,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Indexes
create index if not exists finance_identity_mappings_user_idx
    on public.finance_identity_mappings (user_id);

create index if not exists finance_import_jobs_user_created_idx
    on public.finance_import_jobs (user_id, created_at desc);

create unique index if not exists finance_categories_user_kind_name_unique
    on public.finance_categories (coalesce(user_id, '00000000-0000-0000-0000-000000000000'::uuid), kind, lower(name));

create index if not exists finance_transactions_user_occurred_idx
    on public.finance_transactions (user_id, occurred_at desc);
create index if not exists finance_transactions_import_job_idx
    on public.finance_transactions (user_id, import_job_id)
    where import_job_id is not null;
create unique index if not exists finance_transactions_user_source_key_unique
    on public.finance_transactions (user_id, source_record_key)
    where source_record_key is not null;

create index if not exists finance_budgets_user_active_idx
    on public.finance_budgets (user_id, is_active, updated_at desc);
create index if not exists finance_budgets_import_job_idx
    on public.finance_budgets (user_id, import_job_id)
    where import_job_id is not null;
create unique index if not exists finance_budgets_user_source_key_unique
    on public.finance_budgets (user_id, source_record_key)
    where source_record_key is not null;

create index if not exists finance_budget_allocations_budget_idx
    on public.finance_budget_allocations (user_id, budget_id);

create index if not exists finance_goals_user_status_idx
    on public.finance_goals (user_id, status, updated_at desc);
create unique index if not exists finance_goals_user_source_key_unique
    on public.finance_goals (user_id, source_record_key)
    where source_record_key is not null;

-- Updated-at & post-migration modification tracking triggers
create or replace function public.set_finance_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at := pg_catalog.now();
    return new;
end;
$$;

create or replace function public.mark_finance_record_modified_after_import()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if old.import_job_id is not null then
        new.modified_after_import := true;
    end if;
    return new;
end;
$$;

revoke all on function public.set_finance_updated_at() from public, anon, authenticated;
revoke all on function public.mark_finance_record_modified_after_import() from public, anon, authenticated;

drop trigger if exists finance_identity_mappings_set_updated_at on public.finance_identity_mappings;
create trigger finance_identity_mappings_set_updated_at
before update on public.finance_identity_mappings
for each row execute function public.set_finance_updated_at();

drop trigger if exists finance_import_jobs_set_updated_at on public.finance_import_jobs;
create trigger finance_import_jobs_set_updated_at
before update on public.finance_import_jobs
for each row execute function public.set_finance_updated_at();

drop trigger if exists finance_categories_set_updated_at on public.finance_categories;
create trigger finance_categories_set_updated_at
before update on public.finance_categories
for each row execute function public.set_finance_updated_at();

drop trigger if exists finance_transactions_set_updated_at on public.finance_transactions;
create trigger finance_transactions_set_updated_at
before update on public.finance_transactions
for each row execute function public.set_finance_updated_at();

drop trigger if exists finance_transactions_mark_modified on public.finance_transactions;
create trigger finance_transactions_mark_modified
before update on public.finance_transactions
for each row execute function public.mark_finance_record_modified_after_import();

drop trigger if exists finance_budgets_set_updated_at on public.finance_budgets;
create trigger finance_budgets_set_updated_at
before update on public.finance_budgets
for each row execute function public.set_finance_updated_at();

drop trigger if exists finance_budgets_mark_modified on public.finance_budgets;
create trigger finance_budgets_mark_modified
before update on public.finance_budgets
for each row execute function public.mark_finance_record_modified_after_import();

drop trigger if exists finance_budget_allocations_set_updated_at on public.finance_budget_allocations;
create trigger finance_budget_allocations_set_updated_at
before update on public.finance_budget_allocations
for each row execute function public.set_finance_updated_at();

drop trigger if exists finance_goals_set_updated_at on public.finance_goals;
create trigger finance_goals_set_updated_at
before update on public.finance_goals
for each row execute function public.set_finance_updated_at();

drop trigger if exists finance_goals_mark_modified on public.finance_goals;
create trigger finance_goals_mark_modified
before update on public.finance_goals
for each row execute function public.mark_finance_record_modified_after_import();

-- Row Level Security
alter table public.finance_identity_mappings enable row level security;
alter table public.finance_import_jobs enable row level security;
alter table public.finance_categories enable row level security;
alter table public.finance_transactions enable row level security;
alter table public.finance_budgets enable row level security;
alter table public.finance_budget_allocations enable row level security;
alter table public.finance_goals enable row level security;

revoke all on table
    public.finance_identity_mappings,
    public.finance_import_jobs,
    public.finance_categories,
    public.finance_transactions,
    public.finance_budgets,
    public.finance_budget_allocations,
    public.finance_goals
from public, anon, authenticated;

-- Identity mappings: read-only for the owning authenticated user; writes restricted to service_role
grant select on table public.finance_identity_mappings to authenticated;
grant select, insert, update, delete on table public.finance_identity_mappings to service_role;

grant select, insert, update, delete on table
    public.finance_import_jobs,
    public.finance_categories,
    public.finance_transactions,
    public.finance_budgets,
    public.finance_budget_allocations,
    public.finance_goals
to authenticated;

drop policy if exists "Users can view their own identity mapping" on public.finance_identity_mappings;
create policy "Users can view their own identity mapping"
on public.finance_identity_mappings
for select
to authenticated
using ((select auth.uid()) = user_id);

drop policy if exists "Users can manage their own import jobs" on public.finance_import_jobs;
create policy "Users can manage their own import jobs"
on public.finance_import_jobs
for all
to authenticated
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

drop policy if exists "Users can read system or own categories" on public.finance_categories;
create policy "Users can read system or own categories"
on public.finance_categories
for select
to authenticated
using (is_system = true or (select auth.uid()) = user_id);

drop policy if exists "Users can manage their own categories" on public.finance_categories;
create policy "Users can manage their own categories"
on public.finance_categories
for all
to authenticated
using ((select auth.uid()) = user_id and is_system = false)
with check ((select auth.uid()) = user_id and is_system = false);

drop policy if exists "Users can manage their own transactions" on public.finance_transactions;
create policy "Users can manage their own transactions"
on public.finance_transactions
for all
to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and (
        finance_transactions.import_job_id is null
        or exists (
            select 1
            from public.finance_import_jobs as job
            where job.id = finance_transactions.import_job_id
              and job.user_id = (select auth.uid())
        )
    )
);

drop policy if exists "Users can manage their own budgets" on public.finance_budgets;
create policy "Users can manage their own budgets"
on public.finance_budgets
for all
to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and (
        finance_budgets.import_job_id is null
        or exists (
            select 1
            from public.finance_import_jobs as job
            where job.id = finance_budgets.import_job_id
              and job.user_id = (select auth.uid())
        )
    )
);

drop policy if exists "Users can manage their own budget allocations" on public.finance_budget_allocations;
create policy "Users can manage their own budget allocations"
on public.finance_budget_allocations
for all
to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and exists (
        select 1
        from public.finance_budgets as b
        where b.id = finance_budget_allocations.budget_id
          and b.user_id = (select auth.uid())
    )
);

drop policy if exists "Users can manage their own financial goals" on public.finance_goals;
create policy "Users can manage their own financial goals"
on public.finance_goals
for all
to authenticated
using ((select auth.uid()) = user_id)
with check (
    (select auth.uid()) = user_id
    and (
        finance_goals.import_job_id is null
        or exists (
            select 1
            from public.finance_import_jobs as job
            where job.id = finance_goals.import_job_id
              and job.user_id = (select auth.uid())
        )
    )
);

commit;
