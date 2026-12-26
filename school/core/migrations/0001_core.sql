-- The tables that more than one module needs. A module adds its own in school/modules/<name>/migrations, in a schema of its own.
create extension if not exists vector;
create schema core;

do $$ begin
  if not exists (select from pg_roles where rolname = 'school_app') then create role school_app nologin nobypassrls; end if;
  if not exists (select from pg_roles where rolname = 'school_platform') then create role school_platform nologin nobypassrls; end if;
  if not exists (select from pg_roles where rolname = 'school_door') then create role school_door nologin nobypassrls; end if; -- only to find out who signs in
end $$;
grant usage on schema core to school_app, school_platform, school_door;

-- Keys that grow with time. A classroom box without internet makes them too, and they never meet.
create function core.uuid7() returns uuid language sql volatile as $$
  select encode(set_bit(set_bit(overlay(uuid_send(gen_random_uuid())
    placing substring(int8send((extract(epoch from clock_timestamp()) * 1000)::bigint) from 3) from 1 for 6), 52, 1), 53, 1), 'hex')::uuid
$$;

-- U Avatar IDs, S-4K7Q-9XRT. school/ids.py reads them; both have to agree.
create function core.new_uid(kind char) returns text language plpgsql volatile as $$
declare signs constant text := '0123456789ABCDEFGHJKMNPQRSTVWXYZ'; bytes bytea := uuid_send(gen_random_uuid()); seven text := ''; total int := ascii(kind); d int;
begin
  for i in 0..6 loop
    d := get_byte(bytes, case when i < 6 then i else 15 end) % 32;
    seven := seven || substr(signs, d + 1, 1); total := total + (i + 2) * d;
  end loop;
  return kind || '-' || left(seven, 4) || '-' || right(seven, 3) || substr(signs, total % 31 + 1, 1);
end $$;

create function core.this_school() returns uuid language sql stable as $$ select nullif(current_setting('app.school', true), '')::uuid $$;
create function core.this_person() returns uuid language sql stable as $$ select nullif(current_setting('app.person', true), '')::uuid $$;

create table core.tombstone (school_id uuid not null, of_table text not null, row_id uuid not null, at timestamptz not null default clock_timestamp());

create function core.mark_change() returns trigger language plpgsql as $$ begin new.changed_at := clock_timestamp(); return new; end $$;
create function core.mark_gone() returns trigger language plpgsql security definer set search_path = core, pg_temp as $$
begin insert into core.tombstone (school_id, of_table, row_id) values (old.school_id, tg_table_schema || '.' || tg_table_name, old.id); return old; end $$;

-- Every table with data of a school goes through this: core.protect('learning.quiz'). It needs the columns id and school_id.
-- It builds the wall between schools, gives the service its rights, and notes every change and deletion for the classroom boxes.
create function core.protect(t regclass) returns void language plpgsql as $$
begin
  if (select count(*) from pg_attribute where attrelid = t and attname in ('id', 'school_id') and attnotnull) < 2 then raise exception '% needs the columns id and school_id, uuid not null', t; end if;
  execute format('alter table %s enable row level security', t);
  execute format('alter table %s force row level security', t);
  execute format('create policy own_school on %s for all to school_app using (school_id = core.this_school()) with check (school_id = core.this_school())', t);
  execute format('alter table %s add column if not exists changed_at timestamptz not null default clock_timestamp()', t);
  execute format('create trigger mark_change before update on %s for each row execute function core.mark_change()', t);
  execute format('create trigger mark_gone after delete on %s for each row execute function core.mark_gone()', t);
  execute format('create index on %s (school_id, changed_at)', t);
  execute format('alter table %s add unique (school_id, id)', t); -- for core.link
  execute format('grant select, insert, update, delete on %s to school_app', t);
end $$;

-- A column that points to a row of another table: core.link('learning.quiz', 'class_id', 'core.class', 'cascade'). Both rows then belong to the same school:
-- a plain `references` would not see to that, because PostgreSQL looks behind the wall when it checks a reference.
-- gone: what happens when the other row is deleted: 'restrict' (it cannot be), 'cascade' (this row goes too) or 'set null'.
create function core.link(t regclass, col text, other regclass, gone text default 'restrict') returns void language plpgsql as $$
begin
  if gone not in ('restrict', 'cascade', 'set null') then raise exception 'restrict, cascade or set null, not %', gone; end if;
  execute format('alter table %s add foreign key (school_id, %I) references %s (school_id, id) on delete %s%s', t, col, other, gone, case when gone = 'set null' then format(' (%I)', col) else '' end);
  execute format('create index on %s (%I)', t, col);
end $$;

-- For what may only grow: events and the audit log.
create function core.append_only(t regclass) returns void language plpgsql as $$
begin
  perform core.protect(t);
  execute format('revoke update, delete on %s from school_app', t);
end $$;

create table core.school (
  id uuid primary key default core.uuid7(), uid text not null unique default core.new_uid('H'),
  name text not null check (name <> ''), country char(2) not null, language text not null default 'en', time_zone text not null default 'UTC',
  state text not null default 'active' check (state in ('active', 'closed')), created_at timestamptz not null default now(), changed_at timestamptz not null default clock_timestamp());
alter table core.school enable row level security;
alter table core.school force row level security;
create policy own_school on core.school for select to school_app using (id = core.this_school());
create policy own_school_change on core.school for update to school_app using (id = core.this_school());
create policy platform on core.school for all to school_platform using (true) with check (true);
create trigger mark_change before update on core.school for each row execute function core.mark_change();
grant select, update (name, language, time_zone) on core.school to school_app;
grant select, insert, update on core.school to school_platform;

-- People of UAvatar itself. They belong to no school and see no student.
create table core.platform_person (id uuid primary key default core.uuid7(), uid text not null unique default core.new_uid('P'), shown_name text not null, email text not null unique);
grant select on core.platform_person to school_platform, school_door;

create table core.person (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  kind text not null check (kind in ('student', 'staff', 'guardian')),
  uid text not null unique, -- filled by the trigger below, by kind
  given_name text not null, family_name text not null default '', shown_name text not null, -- shown_name: what the avatar says
  language text not null default 'en', email text, since date not null default current_date, left_on date);
create function core.person_uid() returns trigger language plpgsql as $$
begin
  if tg_op = 'INSERT' then new.uid := core.new_uid((case new.kind when 'student' then 'S' when 'staff' then 'T' else 'G' end)::char);
  elsif new.uid <> old.uid or new.kind <> old.kind then raise exception 'A U Avatar ID never changes'; end if;
  return new;
end $$;
create trigger person_uid before insert or update on core.person for each row execute function core.person_uid();
create unique index on core.person (school_id, lower(email)) where email is not null and left_on is null;
select core.protect('core.person');
create policy door on core.person for select to school_door using (true);
grant select on core.person to school_door;

-- What a person may do. position is only for reports: who gets which one (module 6).
create table core.role (
  id uuid not null unique default core.uuid7(), person_id uuid not null, school_id uuid not null references core.school,
  role text not null check (role in ('student', 'teacher', 'school_admin', 'guardian')),
  position text not null default '' check (position in ('', 'class_in_charge', 'principal', 'trustee', 'office')), primary key (person_id, role));
select core.protect('core.role'), core.link('core.role', 'person_id', 'core.person', 'cascade');
create policy door on core.role for select to school_door using (true);
grant select on core.role to school_door;

create table core.guardian_of (id uuid not null unique default core.uuid7(), guardian_id uuid not null, student_id uuid not null,
  school_id uuid not null references core.school, primary key (guardian_id, student_id));
select core.protect('core.guardian_of'), core.link('core.guardian_of', 'guardian_id', 'core.person', 'cascade'), core.link('core.guardian_of', 'student_id', 'core.person', 'cascade');

create table core.year (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, name text not null, starts_on date not null, ends_on date not null check (ends_on > starts_on),
  unique (school_id, name));
select core.protect('core.year');

create table core.subject (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, code text not null, name text not null, unique (school_id, code));
select core.protect('core.subject');

create table core.class (id uuid primary key default core.uuid7(), uid text not null unique default core.new_uid('C'), school_id uuid not null references core.school,
  year_id uuid not null, grade int not null check (grade between 0 and 13), name text not null, in_charge uuid, unique (year_id, name));
select core.protect('core.class'), core.link('core.class', 'year_id', 'core.year'), core.link('core.class', 'in_charge', 'core.person', 'set null');

create table core.class_student (id uuid not null unique default core.uuid7(), class_id uuid not null, person_id uuid not null,
  school_id uuid not null references core.school, seat text not null default '', primary key (class_id, person_id));
select core.protect('core.class_student'), core.link('core.class_student', 'class_id', 'core.class', 'cascade'), core.link('core.class_student', 'person_id', 'core.person', 'cascade');

create table core.teaches (id uuid not null unique default core.uuid7(), class_id uuid not null, subject_id uuid not null, person_id uuid not null,
  school_id uuid not null references core.school, primary key (class_id, subject_id, person_id));
select core.protect('core.teaches'), core.link('core.teaches', 'class_id', 'core.class', 'cascade'), core.link('core.teaches', 'subject_id', 'core.subject'), core.link('core.teaches', 'person_id', 'core.person', 'cascade');

-- The timetable. weekday: 1 is Monday, 7 is Sunday.
create table core.slot (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, class_id uuid not null,
  subject_id uuid not null, person_id uuid, weekday int not null check (weekday between 1 and 7), starts time not null, minutes int not null check (minutes between 5 and 240));
select core.protect('core.slot'), core.link('core.slot', 'class_id', 'core.class', 'cascade'), core.link('core.slot', 'subject_id', 'core.subject'), core.link('core.slot', 'person_id', 'core.person', 'set null');

-- An avatar that this school may use. trainer_id is its name in the Avatar Trainer.
create table core.avatar (id uuid primary key default core.uuid7(), uid text not null unique default core.new_uid('A'), school_id uuid not null references core.school,
  name text not null, trainer_id text not null, languages text[] not null default '{en}', active boolean not null default true);
select core.protect('core.avatar');

-- A classroom computer. It gets a key of its own; only the hash is kept.
create table core.device (id uuid primary key default core.uuid7(), uid text not null unique default core.new_uid('D'), school_id uuid not null references core.school,
  name text not null, kind text not null default 'classroom' check (kind in ('classroom', 'student', 'box')), key_hash text, last_seen timestamptz, blocked boolean not null default false);
select core.protect('core.device');

-- A lesson for the board. body has the form Lesson of the Avatar Trainer (trainer/contract/openapi.json). Only an approved one is taught.
create table core.lesson (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, subject_id uuid not null,
  grade int not null, language text not null, title text not null, body jsonb not null, state text not null default 'draft' check (state in ('draft', 'checked', 'approved', 'withdrawn')),
  approved_by uuid, approved_at timestamptz, check (state <> 'approved' or approved_at is not null));
select core.protect('core.lesson'), core.link('core.lesson', 'subject_id', 'core.subject'), core.link('core.lesson', 'approved_by', 'core.person', 'set null');

-- One class with the avatar.
create table core.session (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, class_id uuid not null,
  subject_id uuid not null, teacher_id uuid, avatar_id uuid, lesson_id uuid, device_id uuid,
  mode text not null default 'online' check (mode in ('online', 'weak', 'offline')), state text not null default 'planned' check (state in ('planned', 'running', 'paused', 'taken_over', 'ended')),
  planned_at timestamptz, started_at timestamptz, ended_at timestamptz);
select core.protect('core.session'), core.link('core.session', 'class_id', 'core.class', 'cascade'), core.link('core.session', 'subject_id', 'core.subject'), core.link('core.session', 'teacher_id', 'core.person', 'set null'),
  core.link('core.session', 'avatar_id', 'core.avatar'), core.link('core.session', 'lesson_id', 'core.lesson'), core.link('core.session', 'device_id', 'core.device', 'set null');

-- What happened. Rows are only added, never changed: that is why a classroom box without internet can bring its own later, without a conflict.
create table core.event (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, at timestamptz not null default clock_timestamp(), kind text not null check (kind ~ '^[a-z]+\.[a-z_]+$'),
  session_id uuid, person_id uuid, device_id uuid, data jsonb not null default '{}', came_at timestamptz not null default clock_timestamp());
create index on core.event (school_id, kind, at);
create index on core.event (session_id, at);
create index on core.event (person_id, at);
select core.append_only('core.event'), core.link('core.event', 'session_id', 'core.session', 'cascade'), core.link('core.event', 'person_id', 'core.person', 'cascade'), core.link('core.event', 'device_id', 'core.device', 'set null');

-- Who did what with rights and data. Each row holds the hash of the one before: a changed or missing row shows (module 3, task 3.6).
create table core.audit (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, n bigint not null, at timestamptz not null default clock_timestamp(),
  person_id uuid, what text not null check (what ~ '^[a-z]+\.[a-z_]+$'), target text not null default '', detail jsonb not null default '{}', before_hash text not null, hash text not null, unique (school_id, n));
create function core.audit_hash(r core.audit) returns text language sql immutable as $$
  select encode(sha256(convert_to(concat_ws('|', r.id, r.school_id, r.n, extract(epoch from r.at), r.person_id, r.what, r.target, r.detail::text, r.before_hash), 'UTF8')), 'hex')
$$;
create function core.audit_chain() returns trigger language plpgsql as $$
declare last record;
begin
  perform pg_advisory_xact_lock(hashtextextended('audit' || new.school_id::text, 0)); -- one after the other within a school
  select n, hash into last from core.audit where school_id = new.school_id order by n desc limit 1;
  new.n := coalesce(last.n, 0) + 1; new.before_hash := coalesce(last.hash, ''); new.at := clock_timestamp(); new.hash := core.audit_hash(new);
  return new;
end $$;
create trigger audit_chain before insert on core.audit for each row execute function core.audit_chain();
select core.append_only('core.audit');

-- (not forced: core.mark_gone writes here as the owner of the table)
alter table core.tombstone enable row level security;
create policy own_school on core.tombstone for select to school_app using (school_id = core.this_school());
create index on core.tombstone (school_id, at);
grant select on core.tombstone to school_app;
