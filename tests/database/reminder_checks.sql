begin;

do $$
declare
    role_name text;
begin
    foreach role_name in array array['anon', 'authenticated'] loop
        assert not has_table_privilege(role_name, 'public.tasks', 'SELECT');
        assert not has_table_privilege(role_name, 'public.tasks', 'INSERT');
        assert not has_table_privilege(role_name, 'public.tasks', 'UPDATE');
        assert not has_table_privilege(role_name, 'public.tasks', 'DELETE');
        assert not has_sequence_privilege(role_name, 'public.tasks_reference_seq', 'USAGE');
        assert not has_function_privilege(
            role_name, 'public.claim_reminder(integer,integer,integer)', 'EXECUTE'
        );
        assert not has_function_privilege(
            role_name, 'public.finish_reminder(uuid,uuid,bigint,text,integer)', 'EXECUTE'
        );
        assert not has_function_privilege(
            role_name, 'public.sweep_reminders(integer,integer)', 'EXECUTE'
        );
        assert not has_function_privilege(role_name, 'public.complete_task(text,bigint)', 'EXECUTE');
    end loop;
    assert (select relrowsecurity from pg_class where oid = 'public.tasks'::regclass);
    assert not has_table_privilege('service_role', 'public.tasks', 'DELETE');
end;
$$;

set local role service_role;
do $$
declare
    original public.tasks;
    recovered public.tasks;
    claimed public.tasks;
    ref bigint;
    task_id constant uuid := '20000000-0000-4000-8000-000000000000';
    future_id constant uuid := '30000000-0000-4000-8000-000000000000';
    expired_id constant uuid := '40000000-0000-4000-8000-000000000000';
    completed_id constant uuid := '50000000-0000-4000-8000-000000000000';
    exhausted_id constant uuid := '60000000-0000-4000-8000-000000000000';
    now_at constant timestamptz := statement_timestamp();
begin
    insert into public.tasks
        (id, user_id, descricao, chat_id, source_chat_id, source_message_id,
         delivery_state, data_hora, next_attempt_at)
    values
        (task_id, '109', 'vencido recente', 209, 209, 1, 'pending',
         now_at - interval '1 minute', now_at - interval '1 minute'),
        (future_id, '109', 'futuro', 209, 209, 2, 'pending',
         now_at + interval '1 hour', now_at + interval '1 hour'),
        (expired_id, '109', 'vencido antigo', 209, 209, 3, 'pending',
         now_at - interval '25 hours', now_at - interval '25 hours'),
        (completed_id, '110', 'a concluir', 210, 210, 4, 'pending',
         now_at - interval '1 minute', now_at - interval '1 minute');

    insert into public.tasks (id, user_id, descricao, chat_id, source_chat_id, source_message_id)
    values (gen_random_uuid(), '109', 'mesma mensagem', 209, 209, 1)
    on conflict (source_chat_id, source_message_id) do nothing;
    assert (select count(*) from public.tasks where source_chat_id = 209 and source_message_id = 1) = 1;
    select reference into ref from public.tasks where id = completed_id;
    assert not public.complete_task('109', ref), 'another owner cannot complete a task';
    assert public.complete_task('110', ref), 'the owner can complete a task';
    assert (select delivery_state from public.tasks where id = completed_id) = 'cancelled';

    perform public.sweep_reminders(86400, 3);
    assert (select delivery_state from public.tasks where id = expired_id) = 'expired';

    select * into original from public.claim_reminder(86400, 3, 120);
    assert original.id = task_id and original.attempts = 1 and original.chat_id = 209;
    assert original.reservation_token is not null and original.reservation_until > now_at;
    assert not exists (select 1 from public.claim_reminder(86400, 3, 120));

    update public.tasks set reservation_until = now_at - interval '1 second' where id = task_id;
    select * into recovered from public.claim_reminder(86400, 3, 120);
    assert recovered.id = task_id and recovered.attempts = 2;
    assert original.reservation_token <> recovered.reservation_token;
    assert not public.finish_reminder(task_id, original.reservation_token, 10, null, null);
    assert public.finish_reminder(task_id, recovered.reservation_token, null, 'telegram_rate_limit', 42);
    assert not exists (select 1 from public.claim_reminder(86400, 3, 120));
    assert (select next_attempt_at from public.tasks where id = task_id) = now_at + interval '42 seconds';

    update public.tasks set next_attempt_at = now_at where id = task_id;
    select * into claimed from public.claim_reminder(86400, 3, 120);
    assert claimed.attempts = 3;
    assert public.finish_reminder(task_id, claimed.reservation_token, 777, null, null);
    assert (select telegram_message_id from public.tasks where id = task_id) = 777;
    assert (select delivery_state from public.tasks where id = task_id) = 'sent';
    assert not public.finish_reminder(task_id, claimed.reservation_token, 778, null, null);
    assert not exists (select 1 from public.claim_reminder(86400, 3, 120));

    insert into public.tasks
        (id, user_id, descricao, chat_id, data_hora, delivery_state,
         attempts, reservation_token, reservation_until)
    values (exhausted_id, '109', 'limite', 209, now_at, 'reserved',
            3, gen_random_uuid(), now_at - interval '1 second');
    perform public.sweep_reminders(86400, 3);
    assert (select delivery_state from public.tasks where id = exhausted_id) = 'failed';

    begin
        insert into public.tasks (id, user_id, descricao, delivery_state)
        values (gen_random_uuid(), '109', 'sem destino', 'pending');
        raise exception 'invalid active schedule was accepted';
    exception when check_violation then
        null;
    end;
end;
$$;
rollback;
