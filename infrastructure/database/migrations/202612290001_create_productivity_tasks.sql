-- Productivity tasks, bill reminders, document action items, and Today's Briefing support

begin;

create table if not exists public.productivity_tasks (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    title text not null
        check (pg_catalog.char_length(pg_catalog.btrim(title)) between 1 and 200),
    notes text,
    status text not null default 'todo'
        check (status in ('todo', 'in_progress', 'done', 'dismissed')),
    priority text not null default 'medium'
        check (priority in ('low', 'medium', 'high', 'urgent')),
    category text not null default 'general'
        check (category in ('general', 'bill_reminder', 'document_action', 'goal_followup', 'personal')),
    due_date date,
    source_type text not null default 'manual'
        check (source_type in ('manual', 'document', 'finance', 'assistant')),
    source_document_id uuid references public.documents (id) on delete set null,
    source_excerpt text,
    amount numeric(14, 2) check (amount is null or amount >= 0),
    currency text check (currency is null or pg_catalog.char_length(pg_catalog.btrim(currency)) between 3 and 8),
    completed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_productivity_tasks_user_status_due
    on public.productivity_tasks (user_id, status, due_date);

create index if not exists idx_productivity_tasks_user_created
    on public.productivity_tasks (user_id, created_at desc);

alter table public.productivity_tasks enable row level security;

drop policy if exists "Users can view their own productivity tasks" on public.productivity_tasks;
create policy "Users can view their own productivity tasks"
    on public.productivity_tasks for select
    using (auth.uid() = user_id);

drop policy if exists "Users can create their own productivity tasks" on public.productivity_tasks;
create policy "Users can create their own productivity tasks"
    on public.productivity_tasks for insert
    with check (auth.uid() = user_id);

drop policy if exists "Users can update their own productivity tasks" on public.productivity_tasks;
create policy "Users can update their own productivity tasks"
    on public.productivity_tasks for update
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

drop policy if exists "Users can delete their own productivity tasks" on public.productivity_tasks;
create policy "Users can delete their own productivity tasks"
    on public.productivity_tasks for delete
    using (auth.uid() = user_id);

create or replace function public.set_productivity_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists trg_productivity_tasks_updated_at on public.productivity_tasks;
create trigger trg_productivity_tasks_updated_at
    before update on public.productivity_tasks
    for each row
    execute function public.set_productivity_updated_at();

commit;
