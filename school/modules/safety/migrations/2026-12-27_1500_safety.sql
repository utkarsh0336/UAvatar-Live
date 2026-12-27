-- Module 14: how long data stays, and the counting of refused calls (PDF 9.4 to 9.6).
create schema safety;
grant usage on schema safety to school_app, school_platform;

-- How many days a school keeps a kind of data, where it chose another number than the data map proposes (docs/school/security/data.json: days, least, most).
-- No row: the proposal counts. The service checks the borders; each change stands in the audit log with the number before.
create table safety.keep (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  kind text not null check (kind ~ '^[a-z_]{1,40}$'), days int not null check (days between 1 and 3650), unique (school_id, kind));
select core.protect('safety.keep');

-- The same for what belongs to UAvatar itself: the tries to sign in, the sessions, its own refused calls.
create table safety.platform_keep (kind text primary key check (kind ~ '^[a-z_]{1,40}$'), days int not null check (days between 1 and 3650), at timestamptz not null default clock_timestamp());

-- Who asked how often for something without the right to it: one row for each person, hour and call. call: the method and the address as the service writes it,
-- "GET /reports/students/{student_id}", never an id and never what was sent. Many of them stand on top of the page /safety.
create table safety.refused (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null,
  hour timestamptz not null, call text not null check (length(call) <= 200), n int not null default 1 check (n > 0), practice boolean not null default false,
  unique (school_id, person_id, hour, call));
select core.protect('safety.refused'), core.link('safety.refused', 'person_id', 'core.person', 'cascade');

create table safety.platform_refused (id uuid primary key default core.uuid7(), person_id uuid not null references core.platform_person on delete cascade,
  hour timestamptz not null, call text not null check (length(call) <= 200), n int not null default 1 check (n > 0), practice boolean not null default false,
  unique (person_id, hour, call));

alter table safety.platform_keep enable row level security;
alter table safety.platform_keep force row level security;
create policy platform on safety.platform_keep for all to school_platform using (true) with check (true);
grant select, insert, update, delete on safety.platform_keep to school_platform;
alter table safety.platform_refused enable row level security;
alter table safety.platform_refused force row level security;
create policy platform on safety.platform_refused for all to school_platform using (true) with check (true);
grant select, insert, update, delete on safety.platform_refused to school_platform;

-- What may only grow (core.append_only) cannot be deleted by the service of a school, and that stays so. Only the clean-up takes this role, inside its own
-- transaction, and the database itself holds two walls around it: only the own school, and never a row that is younger than the shortest time of the data map.
do $$ begin
  if not exists (select from pg_roles where rolname = 'school_cleaner') then create role school_cleaner nologin nobypassrls; end if;
end $$;

-- For a table made with core.append_only whose rows end after some days: select safety.may_clean('core.event', 'at', 365);
create function safety.may_clean(t regclass, clock text, least_days int) returns void language plpgsql as $$
begin
  if least_days < 1 then raise exception 'at least one day'; end if;
  execute format('grant usage on schema %I to school_cleaner', (select n.nspname from pg_class c join pg_namespace n on n.oid = c.relnamespace where c.oid = t));
  execute format('grant select, delete on %s to school_cleaner', t);
  execute format('create policy clean_up_sees on %s for select to school_cleaner using (school_id = core.this_school())', t);
  execute format('create policy clean_up_takes on %s for delete to school_cleaner using (school_id = core.this_school() and %I < now() - make_interval(days => %s))', t, clock, least_days);
end $$;
revoke all on function safety.may_clean(regclass, text, int) from public;
grant usage on schema core to school_cleaner;
select safety.may_clean('core.event', 'at', 365);
