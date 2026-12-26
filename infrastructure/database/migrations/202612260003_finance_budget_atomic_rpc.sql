-- Task 09.3: Atomic PostgreSQL RPC for creating a budget and its allocations in a single transaction
begin;

create or replace function public.create_finance_budget_with_allocations(
    p_name text,
    p_total_amount numeric(14, 2),
    p_currency char(3),
    p_period_start date,
    p_period_end date,
    p_is_active boolean,
    p_allocations jsonb
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    v_user_id uuid := (select auth.uid());
    v_budget public.finance_budgets%rowtype;
    v_item jsonb;
    v_allocations jsonb := '[]'::jsonb;
    v_alloc public.finance_budget_allocations%rowtype;
begin
    if v_user_id is null then
        raise exception 'Authentication is required.' using errcode = '42501';
    end if;
    if p_total_amount is null or p_total_amount <= 0 then
        raise exception 'Budget total_amount must be positive.' using errcode = '22023';
    end if;
    if p_period_start is not null and p_period_end is not null and p_period_end < p_period_start then
        raise exception 'Budget period_end cannot precede period_start.' using errcode = '22023';
    end if;

    insert into public.finance_budgets (
        user_id,
        name,
        total_amount,
        currency,
        period_start,
        period_end,
        is_active
    )
    values (
        v_user_id,
        coalesce(nullif(pg_catalog.btrim(p_name), ''), 'Monthly Budget'),
        p_total_amount,
        coalesce(p_currency, 'INR'),
        p_period_start,
        p_period_end,
        coalesce(p_is_active, true)
    )
    returning * into v_budget;

    if p_allocations is not null and pg_catalog.jsonb_typeof(p_allocations) = 'array' then
        for v_item in select * from pg_catalog.jsonb_array_elements(p_allocations)
        loop
            insert into public.finance_budget_allocations (
                user_id,
                budget_id,
                category_name,
                percentage,
                allocated_amount
            )
            values (
                v_user_id,
                v_budget.id,
                v_item ->> 'category_name',
                (v_item ->> 'percentage')::numeric(5, 2),
                (v_item ->> 'allocated_amount')::numeric(14, 2)
            )
            returning * into v_alloc;

            v_allocations := v_allocations || pg_catalog.jsonb_build_array(pg_catalog.to_jsonb(v_alloc));
        end loop;
    end if;

    return pg_catalog.to_jsonb(v_budget) || pg_catalog.jsonb_build_object('allocations', v_allocations);
end;
$$;

revoke all on function public.create_finance_budget_with_allocations(
    text, numeric, char, date, date, boolean, jsonb
) from public, anon;
grant execute on function public.create_finance_budget_with_allocations(
    text, numeric, char, date, date, boolean, jsonb
) to authenticated;

commit;
