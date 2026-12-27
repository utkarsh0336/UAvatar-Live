-- The end of the audit log, noted a second time beside it: number and hash of the newest line. The chain of hashes shows a line that was changed or taken away
-- between two others; that the newest lines are gone shows only here. Nobody of the service can write it: a trigger does, as the owner of the table, so these
-- two are not forced (like core.tombstone).
create table safety.log_end (school_id uuid primary key references core.school, n bigint not null, hash text not null, at timestamptz not null default clock_timestamp());
alter table safety.log_end enable row level security;
create policy own_school on safety.log_end for select to school_app using (school_id = core.this_school());
grant select on safety.log_end to school_app;

create table safety.platform_log_end (one boolean primary key default true check (one), n bigint not null, hash text not null, at timestamptz not null default clock_timestamp());
alter table safety.platform_log_end enable row level security;
create policy platform on safety.platform_log_end for select to school_platform using (true);
grant select on safety.platform_log_end to school_platform;

create function safety.note_end() returns trigger language plpgsql security definer set search_path = safety, pg_temp as $$
begin
  if tg_table_name = 'audit' then
    insert into safety.log_end (school_id, n, hash) values (new.school_id, new.n, new.hash) on conflict (school_id) do update set n = excluded.n, hash = excluded.hash, at = clock_timestamp();
  else
    insert into safety.platform_log_end (n, hash) values (new.n, new.hash) on conflict (one) do update set n = excluded.n, hash = excluded.hash, at = clock_timestamp();
  end if;
  return null;
end $$;
create trigger note_end after insert on core.audit for each row execute function safety.note_end();
create trigger note_end after insert on core.platform_audit for each row execute function safety.note_end();

-- The logs that are there already.
insert into safety.log_end (school_id, n, hash) select distinct on (school_id) school_id, n, hash from core.audit order by school_id, n desc;
insert into safety.platform_log_end (n, hash) select n, hash from core.platform_audit order by n desc limit 1;
