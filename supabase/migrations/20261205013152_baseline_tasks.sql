-- Baseline inferred from the v1 repository. Existing compatible rows are preserved.
create table if not exists public.tasks (
    id uuid primary key,
    user_id text not null,
    descricao text not null,
    data_hora timestamptz,
    status text not null default 'pendente'
);

-- Refuse to reinterpret legacy wall times or silently convert identifier types.
do $$
begin
    if (
        select count(*)
        from information_schema.columns
        where table_schema = 'public' and table_name = 'tasks'
          and (column_name, data_type) in (
              ('id', 'uuid'), ('user_id', 'text'), ('descricao', 'text'),
              ('data_hora', 'timestamp with time zone'), ('status', 'text')
          )
    ) <> 5 then
        raise exception 'Legacy tasks schema differs from the v1 baseline; review it before adoption';
    end if;
    if not exists (
        select 1 from pg_constraint
        where conrelid = 'public.tasks'::regclass and contype in ('p', 'u')
          and conkey = array[
              (select attnum from pg_attribute
               where attrelid = 'public.tasks'::regclass and attname = 'id')
          ]
    ) then
        alter table public.tasks add constraint tasks_id_unique unique (id);
    end if;
end;
$$;

alter table public.tasks alter column id set not null;
alter table public.tasks enable row level security;
revoke all on table public.tasks from public, anon, authenticated, service_role;
