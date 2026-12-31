-- The pages of UMaster (module um): what UAvatar keeps about a school beside core.school, its own staff, who sees which page, and the languages that come later.
create schema um;
grant usage on schema um to school_platform, school_app;

-- stops_at: from then on nobody of this school gets in (gate.py). Empty: the school is at work.
create table um.school (id uuid primary key default core.uuid7(), school_id uuid not null unique references core.school, city text not null default '', languages text[] not null default '{}',
  stops_at timestamptz);
select core.protect('um.school');
revoke insert, update, delete on um.school from school_app; -- a school reads it, only UAvatar writes it
create policy platform on um.school for all to school_platform using (true) with check (true);
grant select, insert, update on um.school to school_platform;

-- UAvatar asks a school for a look at more than totals. Only the school answers, and only for the hours that stand here.
create table um.asked (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, what text[] not null check (cardinality(what) > 0), why text not null, hours int not null check (hours between 1 and 168),
  asked_by uuid references core.platform_person on delete set null, asked_at timestamptz not null default clock_timestamp(), answer boolean, answered_by uuid, answered_at timestamptz);
select core.protect('um.asked'), core.link('um.asked', 'answered_by', 'core.person', 'set null');
revoke insert, update, delete on um.asked from school_app;
grant update (answer, answered_by, answered_at) on um.asked to school_app;
create policy platform on um.asked for all to school_platform using (true) with check (true);
grant select, insert, delete on um.asked to school_platform;

-- The people of UAvatar: what each one sees. Without a row somebody is an administrator, as before. tabs: another choice than that of the role.
create table um.staff (person_id uuid primary key references core.platform_person on delete cascade, role text not null check (role in ('admin', 'licences', 'support', 'lessons', 'security', 'reader')),
  tabs text[], locked_at timestamptz, made_at timestamptz not null default clock_timestamp());
grant select, insert, update on um.staff to school_platform;
-- UMaster invites its own people with a start code. It never reads a hash or a key, and never sets a password.
grant insert (shown_name, email), delete on core.platform_person to school_platform;
create policy staff on people.platform_secret for all to school_platform using (true) with check (true);
grant select (id, password_at, factor_on, start_until, signed_in_at), insert (id, start_code, start_until), update (start_code, start_until) on people.platform_secret to school_platform;

-- Which pages the people of the schools see, beside the menu of their role: for everybody of a role, for one school, or for one person.
create table um.access (id uuid primary key default core.uuid7(), school_id uuid references core.school, module text not null check (module in ('sm', 'te', 'st')), person_id uuid,
  more text[] not null default '{}', less text[] not null default '{}', until date, made_at timestamptz not null default clock_timestamp(),
  unique nulls not distinct (module, school_id, person_id), check (person_id is null or school_id is not null));
select core.link('um.access', 'person_id', 'core.person', 'cascade');
alter table um.access enable row level security;
alter table um.access force row level security;
create policy platform on um.access for all to school_platform using (true) with check (true);
create policy own_school on um.access for select to school_app using (school_id is null or school_id = core.this_school());
grant select, insert, update, delete on um.access to school_platform;
grant select on um.access to school_app;

-- A language that somebody begins: who reads it at the end. The pages know it only when its texts are there.
create table um.language (code text primary key check (code ~ '^[a-z]{2,3}$'), name text not null, reader text not null default '', reader_email text not null default '', asked_at timestamptz not null default clock_timestamp());
grant select, insert, delete on um.language to school_platform;

-- A school that was added by mistake: only as long as nobody has used it. What holds data of people is never deleted here.
create function um.remove_unused(which uuid) returns boolean language plpgsql security definer set search_path = core, pg_temp as $$
declare t record; n int; found_rows int := 1;
begin
  if not exists (select from core.school s where s.id = which) or exists (select from core.person p where p.school_id = which and p.kind <> 'staff') or exists (select from core.class k where k.school_id = which)
     or exists (select from core.session x where x.school_id = which) or exists (select from core.event e where e.school_id = which)
     or exists (select from people.secret s where s.school_id = which and s.password_at is not null) then return false; end if;
  for turn in 1..6 loop -- the order of the tables is not known here: what still hangs on another row goes in the next turn
    exit when found_rows = 0;
    found_rows := 0;
    for t in select c.oid::regclass as name from pg_class c join pg_attribute a on a.attrelid = c.oid where c.relkind = 'r' and a.attname = 'school_id' and not a.attisdropped loop
      begin
        execute format('delete from %s where school_id = $1', t.name) using which;
        get diagnostics n = row_count;
        found_rows := found_rows + n;
      exception when foreign_key_violation then found_rows := found_rows + 1;
      end;
    end loop;
  end loop;
  delete from core.school where id = which;
  return true;
end $$;
revoke all on function um.remove_unused(uuid) from public;
grant execute on function um.remove_unused(uuid) to school_platform;
