do $$
begin
    assert exists (
        select 1 from public.tasks where id = '10000000-0000-4000-8000-000000000000'
          and descricao = 'Legado sintético' and data_hora is not null
          and delivery_state = 'legacy' and chat_id is null and reference > 0
    ), 'legacy row must be preserved and marked as unknown';
    assert not exists (
        select 1 from public.claim_reminder(86400, 3, 120)
    ), 'the legacy reminder must stay ineligible';
end;
$$;
