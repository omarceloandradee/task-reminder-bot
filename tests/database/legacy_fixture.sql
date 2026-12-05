insert into public.tasks (id, user_id, descricao, data_hora)
values ('10000000-0000-4000-8000-000000000000', '100', 'Legado sintético',
        statement_timestamp() - interval '3 minutes');
