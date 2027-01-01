-- Places on a graphics card for the live face of a class (places.py): the switch and the limits of the operator, and every place that was asked for.
-- Only the role school_machines has them, as everything of this module: the service takes it after the guard of the page, or for the one thread that watches the cards.
-- The prices and limits are what the operator typed on his own server; they are empty until then, and without all of them no card starts.
create table machines.place_rule (
  one boolean primary key default true check (one),
  is_on boolean not null default false,
  provider text not null default '' check (provider ~ '^[a-z0-9_]{0,40}$'),
  places int not null default 1 check (places between 1 and 100),
  idle_seconds int not null default 180 check (idle_seconds between 60 and 3600),
  longest_minutes int not null default 90 check (longest_minutes between 1 and 600),
  hour_price numeric(12, 4) check (hour_price > 0),
  per_hour numeric(12, 2) check (per_hour > 0), per_day numeric(12, 2) check (per_day > 0), per_month numeric(12, 2) check (per_month > 0),
  changed_at timestamptz not null default now(), changed_by uuid,
  -- a card never starts without a limit: the database itself refuses the switch
  check (not is_on or (provider <> '' and hour_price is not null and per_hour is not null and per_day is not null and per_month is not null)),
  check (not is_on or (hour_price <= per_hour and per_hour <= per_day and per_day <= per_month)));
insert into machines.place_rule default values;

-- One row for each time a class asked. waiting: no card yet. starting, ready: a card is paid for. ending: it was told to stop and is still seen. ended: it is gone.
create table machines.place (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school on delete cascade, session_id uuid not null,
  state text not null default 'waiting' check (state in ('waiting', 'starting', 'ready', 'ending', 'ended')),
  why text not null default '' check (why ~ '^[a-z_]{0,40}$'),
  practice boolean not null default false, provider text not null default '', address text not null default '' check (length(address) <= 300),
  hour_price numeric(12, 4) not null default 0 check (hour_price >= 0), -- of the moment of the start: a new price does not change what an old card cost
  asked_at timestamptz not null default now(), wanted_at timestamptz not null default now(), -- wanted_at: when somebody of the class was there last
  started_at timestamptz, ready_at timestamptz, ends_by timestamptz, ending_at timestamptz, ended_at timestamptz,
  check ((state = 'ended') = (ended_at is not null)),
  check (state not in ('starting', 'ready', 'ending') or (started_at is not null and ends_by is not null)));
create unique index place_open on machines.place (session_id) where state <> 'ended';
create index on machines.place (started_at);
create index on machines.place (session_id, ended_at);

grant select, update on machines.place_rule to school_machines;
grant select, insert, update, delete on machines.place to school_machines;
grant select (id, state) on core.session to school_machines; -- is the lesson of this place over
create policy machines on core.session for select to school_machines using (true);
alter table machines.place_rule enable row level security;
alter table machines.place_rule force row level security;
alter table machines.place enable row level security;
alter table machines.place force row level security;
create policy watch on machines.place_rule for all to school_machines using (true) with check (true);
create policy watch on machines.place for all to school_machines using (true) with check (true);
