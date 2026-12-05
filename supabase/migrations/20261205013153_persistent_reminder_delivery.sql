alter table public.tasks
    add column reference bigint generated always as identity,
    add column chat_id bigint,
    add column source_chat_id bigint,
    add column source_message_id bigint,
    add column deleted_at timestamptz,
    add column delivery_state text not null default 'none',
    add column attempts integer not null default 0,
    add column next_attempt_at timestamptz,
    add column reservation_token uuid,
    add column reservation_until timestamptz,
    add column sent_at timestamptz,
    add column telegram_message_id bigint,
    add column delivery_error text;

update public.tasks set delivery_state = 'legacy' where data_hora is not null;

alter table public.tasks
    alter column user_id set not null,
    alter column descricao set not null,
    alter column status set not null,
    add constraint tasks_reference_unique unique (reference),
    add constraint tasks_source_unique unique (source_chat_id, source_message_id),
    add constraint tasks_source_check check (
        (source_message_id is null and source_chat_id is null)
        or (source_message_id is not null and source_message_id > 0 and source_chat_id is not null)
    ),
    add constraint tasks_description_check check (
        source_message_id is null or deleted_at is not null
        or char_length(btrim(descricao)) between 1 and 500
    ),
    add constraint tasks_status_check check (status in ('pendente', 'concluida')),
    add constraint tasks_attempts_check check (attempts between 0 and 10),
    add constraint tasks_delivery_check check (
        delivery_state in ('none', 'legacy', 'pending', 'reserved', 'sent',
                           'failed', 'expired', 'cancelled')
        and (delivery_state = 'reserved') = (reservation_token is not null)
        and (delivery_state = 'reserved') = (reservation_until is not null)
        and (delivery_state = 'sent') = (sent_at is not null)
        and (delivery_state = 'sent') = (telegram_message_id is not null)
        and (delivery_state = 'pending') = (next_attempt_at is not null)
        and (delivery_state not in ('pending', 'reserved') or (
            chat_id is not null and data_hora is not null and status = 'pendente'
            and deleted_at is null
        ))
    );

create index tasks_owner_reference_idx on public.tasks (user_id, reference desc)
    where deleted_at is null;
create index tasks_due_idx on public.tasks (next_attempt_at, reference)
    where delivery_state = 'pending';
create index tasks_lease_idx on public.tasks (reservation_until, reference)
    where delivery_state = 'reserved';

grant usage on schema public to service_role;
grant select, insert, update on table public.tasks to service_role;
revoke all on sequence public.tasks_reference_seq from public, anon, authenticated, service_role;
grant usage on sequence public.tasks_reference_seq to service_role;

create function public.complete_task(p_owner text, p_reference bigint)
returns boolean
language sql security invoker set search_path = ''
as $$
    with completed as (
        update public.tasks
        set status = 'concluida',
            delivery_state = case when delivery_state in ('pending', 'reserved', 'legacy')
                then 'cancelled' else delivery_state end,
            next_attempt_at = null, reservation_token = null, reservation_until = null
        where user_id = p_owner and reference = p_reference and deleted_at is null
        returning id
    )
    select exists (select 1 from completed);
$$;

create function public.sweep_reminders(p_grace_seconds integer, p_max_attempts integer)
returns void
language sql security invoker set search_path = ''
as $$
    update public.tasks
    set delivery_state = case
            when data_hora < statement_timestamp() - make_interval(secs => p_grace_seconds)
                then 'expired'
            else 'failed'
        end,
        next_attempt_at = null,
        reservation_token = null,
        reservation_until = null
    where (
        delivery_state = 'pending'
        or (delivery_state = 'reserved' and reservation_until <= statement_timestamp())
    )
    and (
        data_hora < statement_timestamp() - make_interval(secs => p_grace_seconds)
        or attempts >= p_max_attempts
    );
$$;

create function public.claim_reminder(
    p_grace_seconds integer, p_max_attempts integer, p_lease_seconds integer
)
returns setof public.tasks
language sql security invoker set search_path = ''
as $$
    with candidate as (
        select id
        from public.tasks
        where status = 'pendente' and deleted_at is null
          and chat_id is not null and attempts < p_max_attempts
          and data_hora between
            statement_timestamp() - make_interval(secs => p_grace_seconds)
            and statement_timestamp()
          and (
              (delivery_state = 'pending' and next_attempt_at <= statement_timestamp())
              or (delivery_state = 'reserved' and reservation_until <= statement_timestamp())
          )
        order by case when delivery_state = 'pending' then next_attempt_at
                      else reservation_until end, reference
        limit 1
        for update skip locked
    )
    update public.tasks as task
    set delivery_state = 'reserved', attempts = task.attempts + 1,
        next_attempt_at = null, reservation_token = gen_random_uuid(),
        reservation_until = statement_timestamp() + make_interval(secs => p_lease_seconds)
    from candidate
    where task.id = candidate.id
    returning task.*;
$$;

create function public.finish_reminder(
    p_id uuid, p_token uuid, p_message_id bigint, p_error text, p_retry_seconds integer
)
returns boolean
language sql security invoker set search_path = ''
as $$
    with finished as (
        update public.tasks
        set delivery_state = case
                when p_message_id is not null then 'sent'
                when p_retry_seconds is not null then 'pending'
                else 'failed'
            end,
            sent_at = case when p_message_id is not null then statement_timestamp() end,
            telegram_message_id = p_message_id,
            reservation_token = null,
            reservation_until = null,
            next_attempt_at = case when p_retry_seconds is not null
                then statement_timestamp() + make_interval(secs => p_retry_seconds) end,
            delivery_error = p_error
        where id = p_id and reservation_token = p_token and delivery_state = 'reserved'
          and reservation_until > statement_timestamp()
        returning id
    )
    select exists (select 1 from finished);
$$;

revoke execute on function public.sweep_reminders(integer, integer) from public, anon, authenticated;
revoke execute on function public.complete_task(text, bigint) from public, anon, authenticated;
revoke execute on function public.claim_reminder(integer, integer, integer)
    from public, anon, authenticated;
revoke execute on function public.finish_reminder(uuid, uuid, bigint, text, integer)
    from public, anon, authenticated;
grant execute on function public.sweep_reminders(integer, integer) to service_role;
grant execute on function public.complete_task(text, bigint) to service_role;
grant execute on function public.claim_reminder(integer, integer, integer) to service_role;
grant execute on function public.finish_reminder(uuid, uuid, bigint, text, integer) to service_role;
