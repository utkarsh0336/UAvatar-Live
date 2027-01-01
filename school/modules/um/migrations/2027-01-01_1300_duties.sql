-- Roles of a school's own (duties.py), and its stricter rules for the sign-in. A person with such a role belongs to the office (core.role 'school_admin') and may do only what the role names.
-- The service asks first (gate.py). What stands here holds also when a call forgets to ask: a role never gives anybody more rights, and it writes and reads only what it names.
create table um.duty (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, kind text not null default 'own' check (kind in ('own', 'guard')), name text not null check (length(name) <= 60),
  sees text[] not null default '{}', changes text[] not null default '{}', made_at timestamptz not null default clock_timestamp(),
  check (kind = 'guard' or name <> ''), check (sees || changes <@ array['teachers', 'students', 'rooms', 'know', 'plan', 'ai', 'reports', 'privacy', 'audit'])); -- never 'roles'
select core.protect('um.duty');
create unique index on um.duty (school_id, lower(name)) where kind = 'own';
create unique index on um.duty (school_id) where kind = 'guard'; -- the role for data protection

create table um.duty_of (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null unique, duty_id uuid not null, since timestamptz not null default clock_timestamp());
select core.protect('um.duty_of'), core.link('um.duty_of', 'person_id', 'core.person', 'cascade'), core.link('um.duty_of', 'duty_id', 'um.duty', 'restrict');

-- Everybody without such a role: as before, need() and the rights decide. Work without a person (a timer) too.
create function um.may(what text, change boolean default false) returns boolean language sql stable as $$
  select core.this_person() is null or not exists (select from um.duty_of o where o.person_id = core.this_person())
    or exists (select from um.duty_of o join um.duty d on d.id = o.duty_id where o.person_id = core.this_person() and (what = any(d.changes) or (not change and what = any(d.sees)))) $$;
grant execute on function um.may(text, boolean) to school_app, school_platform, school_door, school_visitor;

create function um.wall() returns trigger language plpgsql as $$
declare r record; row_ jsonb; was jsonb; ok boolean; what text := tg_table_schema || '.' || tg_table_name;
begin
  if tg_op = 'DELETE' then r := old; else r := new; end if;
  row_ := to_jsonb(r); was := case when tg_op = 'INSERT' then row_ else to_jsonb(old) end; -- as jsonb, because the tables have different columns
  if core.this_person() is null or not exists (select from um.duty_of o where o.person_id = core.this_person()) then return r; end if;
  ok := case what
    when 'core.role' then case when 'school_admin' in (row_ ->> 'role', was ->> 'role') then false when 'teacher' in (row_ ->> 'role', was ->> 'role') then um.may('teachers', true) else um.may('students', true) end
    when 'core.person' then (row_ ->> 'id')::uuid = core.this_person() or (case when 'staff' in (row_ ->> 'kind', was ->> 'kind') then um.may('teachers', true) else um.may('students', true) end)
    when 'core.teaches' then um.may('teachers', true) or um.may('plan', true)
    when 'core.slot' then um.may('plan', true)
    when 'core.class' then um.may('students', true)
    when 'core.class_student' then um.may('students', true)
    when 'core.guardian_of' then um.may('students', true)
    else false end; -- um.duty, um.duty_of, um.sign_rule: only who has all rights of the office
  if not ok then raise exception 'this role may not change %', what using errcode = '42501'; end if;
  return r;
end $$;
do $$ declare t text; begin
  foreach t in array array['core.role', 'core.person', 'core.teaches', 'core.slot', 'core.class', 'core.class_student', 'core.guardian_of', 'um.duty', 'um.duty_of'] loop
    execute format('create trigger duty_wall before insert or update or delete on %s for each row execute function um.wall()', t);
  end loop;
end $$;

-- What a student answered, asked and did is read with the reports only. Who teaches besides reads about the own classes, and about himself what he did.
create policy duty_reads on core.event as restrictive for select to school_app
  using ((select um.may('reports')) or person_id = core.this_person()
    or exists (select from core.class_student x join core.teaches t on t.class_id = x.class_id where x.person_id = event.person_id and t.person_id = core.this_person()));

-- Stricter than UAvatar's own rules, never weaker: the numbers of module 3 are the ends of these checks.
create table um.sign_rule (id uuid primary key default core.uuid7(), school_id uuid not null unique references core.school, shortest int not null default 12 check (shortest between 12 and 40),
  idle_minutes int not null default 120 check (idle_minutes between 5 and 120), longest_hours int not null default 12 check (longest_hours between 1 and 12));
select core.protect('um.sign_rule');
create trigger duty_wall before insert or update or delete on um.sign_rule for each row execute function um.wall();
grant usage on schema um to school_door;
create policy door on um.sign_rule for select to school_door using (true);
grant select on um.sign_rule to school_door;
