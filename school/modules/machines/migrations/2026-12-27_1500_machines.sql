-- Servers, GPUs and alarms (module 15, task 15.1): the state of every service, since when, how often it answered in a day, and the alarms.
-- They belong to UAvatar itself, to no school. Only the role school_machines reads and writes them, and the service takes it only after
-- the guard of the page (UAvatar's admin with the second factor), or for its own watch. A school (school_app) has no right here at all.
-- Never a key, a token, a password or a dollar here: the money counter reads the private ledger of this PC at run time and keeps nothing.
create schema machines;
do $$ begin
  if not exists (select from pg_roles where rolname = 'school_machines') then create role school_machines nologin nobypassrls; end if;
end $$;
grant usage on schema machines to school_machines;
grant usage on schema core to school_machines;
grant select, insert on core.platform_audit to school_machines;
grant select (id, shown_name) on core.platform_person to school_machines; -- who of UAvatar read or acknowledged an alarm

-- One row for each thing that is looked at: its state now and since when. `why` is a fixed word; the page has its text and what to do.
create table machines.state (
  what text primary key check (what ~ '^[a-z][a-z0-9_]{0,39}$'),
  state text not null check (state in ('works', 'slow', 'down', 'not_set_up')),
  why text not null default '' check (why ~ '^[a-z_]{0,40}$'),
  since timestamptz not null default now(), checked_at timestamptz not null default now(),
  numbers jsonb not null default '{}' check (jsonb_typeof(numbers) = 'object'));

-- How often a thing answered on one day: the availability of PDF 13 (99.5 %), counted only while this service runs.
create table machines.day (
  what text not null check (what ~ '^[a-z][a-z0-9_]{0,39}$'), day date not null,
  checks int not null default 0 check (checks >= 0), good int not null default 0 check (good between 0 and checks),
  primary key (what, day));

-- An alarm: shown on the page and kept here until our admin has read and acknowledged it. Never sent anywhere outside this PC in this first version.
-- One open alarm for each thing; when the thing is well again the alarm is `cleared`, and still waits for the admin.
create table machines.alarm (
  id uuid primary key default core.uuid7(), uid text not null unique default core.new_uid('M'),
  kind text not null check (kind in ('down', 'memory', 'disk', 'gpu_long', 'money')),
  about text not null check (about ~ '^[a-z][a-z0-9_]{0,39}$'),
  level text not null check (level in ('warn', 'urgent')),
  why text not null default '' check (why ~ '^[a-z_]{0,40}$'),
  practice boolean not null default false,
  raised_at timestamptz not null default now(), cleared_at timestamptz,
  read_at timestamptz, read_by uuid, acknowledged_at timestamptz, acknowledged_by uuid,
  note text not null default '' check (length(note) <= 500),
  check (acknowledged_at is null or read_at is not null));
create unique index alarm_open on machines.alarm (kind, about) where acknowledged_at is null;
create index on machines.alarm (raised_at desc);

grant select, insert, update on machines.state, machines.day, machines.alarm to school_machines;
grant delete on machines.day to school_machines;
alter table machines.state enable row level security;
alter table machines.state force row level security;
alter table machines.day enable row level security;
alter table machines.day force row level security;
alter table machines.alarm enable row level security;
alter table machines.alarm force row level security;
create policy watch on machines.state for all to school_machines using (true) with check (true);
create policy watch on machines.day for all to school_machines using (true) with check (true);
create policy watch on machines.alarm for all to school_machines using (true) with check (true);
-- An alarm is never deleted, and what was raised stays as it was raised: only reading, acknowledging, clearing and a higher level change it.
create function machines.alarm_kept() returns trigger language plpgsql as $$
begin
  if new.kind <> old.kind or new.about <> old.about or new.raised_at <> old.raised_at or new.practice <> old.practice or new.uid <> old.uid then
    raise exception 'an alarm keeps what it was raised for';
  end if;
  if old.acknowledged_at is not null then
    raise exception 'an acknowledged alarm does not change any more';
  end if;
  return new;
end $$;
create trigger alarm_kept before update on machines.alarm for each row execute function machines.alarm_kept();

-- For the page of all schools (module 12, machines.health): one word, never a row. All schools share the same service, pages, database and doors
-- in this first version, so the word is the same for each school that exists. Unknown when the watch has not looked for ten minutes.
-- bad: a lesson cannot take place (the service, the pages, the database or the knowledge door down, or the memory or the disk of the PC nearly full);
-- warning: something is slow or low, or the avatar's own service does not answer (the class goes on with the practice teacher), or a GPU run is too long.
create function machines.health() returns text language sql stable security definer set search_path = machines, pg_temp as $$
  select case
    when max(checked_at) is null or max(checked_at) < now() - interval '10 minutes' then 'unknown'
    when bool_or(state = 'down' and what in ('school', 'pages', 'database', 'knowledge', 'memory', 'disk')) then 'bad'
    when bool_or(state in ('down', 'slow') and what not in ('acecloud', 'graphics', 'processor')) then 'warning'
    else 'good' end
  from machines.state
$$;
revoke all on function machines.health() from public;
grant usage on schema machines to school_platform;
grant execute on function machines.health() to school_platform, school_machines;
